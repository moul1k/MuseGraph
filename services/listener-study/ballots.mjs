const choices = new Set(['a', 'b', 'tie', 'skip']);
export const maxBytes = 8192;

export async function readBallot(request) {
  const reader = request.body?.getReader();
  if (!reader) throw new Error('A ballot is required.');
  const decoder = new TextDecoder('utf-8', { fatal: true });
  let size = 0;
  let text = '';
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > maxBytes) {
      await reader.cancel();
      throw new Error('The ballot is too large.');
    }
    text += decoder.decode(value, { stream: true });
  }
  return JSON.parse(text + decoder.decode());
}

function fields(value, names) {
  return value && typeof value === 'object' && Object.keys(value).length === names.length
    && names.every((name) => Object.hasOwn(value, name));
}

export function validateBallot(key, ballot) {
  if (!fields(ballot, ['study', 'session', 'responses']) || ballot.study !== key.study
      || typeof ballot.session !== 'string'
      || !/^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/.test(ballot.session)
      || !Array.isArray(ballot.responses) || ballot.responses.length !== key.trials.length) {
    throw new Error('Expected a complete ballot for the current study.');
  }
  const pending = new Map(key.trials.map((trial) => [trial.id, trial]));
  for (const row of ballot.responses) {
    if (!fields(row, ['id', 'order', 'choice'])) throw new Error('Invalid comparison.');
    const trial = pending.get(row.id);
    if (!trial || !choices.has(row.choice) || !Array.isArray(row.order) || row.order.length !== 2
        || row.order[0] === row.order[1]
        || !row.order.every((clip) => clip === trial.passage || clip === trial.whole_track)) {
      throw new Error('Invalid comparison or clip order.');
    }
    pending.delete(row.id);
  }
  return {
    study: ballot.study,
    session: ballot.session,
    responses: ballot.responses.map(({ id, order, choice }) => ({ id, order, choice })),
  };
}

export function summarize(key, ballots) {
  const trials = Object.fromEntries(key.trials.map(({ id }) => [id, { passage: 0, whole_track: 0, tie: 0, skip: 0 }]));
  const passageClips = new Map(key.trials.map(({ id, passage }) => [id, passage]));
  const totals = { passage: 0, whole_track: 0, tie: 0, skip: 0 };
  const means = [];
  for (const ballot of ballots) {
    let points = 0;
    let rated = 0;
    for (const { id, order, choice } of ballot.responses) {
      const winner = choice === 'tie' || choice === 'skip' ? choice
        : order[choice === 'a' ? 0 : 1] === passageClips.get(id) ? 'passage' : 'whole_track';
      trials[id][winner]++;
      totals[winner]++;
      if (winner !== 'skip') rated++;
      points += winner === 'passage' ? 1 : winner === 'tie' ? 0.5 : 0;
    }
    if (rated) means.push(points / rated);
  }
  return { ballots: ballots.length, listeners: means.length, trials, totals,
    preference: means.length ? means.reduce((sum, value) => sum + value, 0) / means.length : null };
}

export function json(value, status = 200, headers = {}) {
  return Response.json(value, { status, headers: { 'Cache-Control': 'no-store', ...headers } });
}
