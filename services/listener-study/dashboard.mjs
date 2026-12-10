import { json, readBallot, summarize, validateBallot } from './ballots.mjs';

function html(markup, status = 200) {
  return new Response(`<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>MuseGraph results</title>
    <style>body{font:16px system-ui;background:#111;color:#f5f2ef;margin:0}main{max-width:790px;margin:auto;padding:32px 20px}a,strong{color:#ff884d}p{line-height:1.5}table{width:100%;border-collapse:collapse;text-align:right}th,td{padding:.6rem;border-bottom:1px solid #383332}caption{text-align:left;margin:1rem 0}th:first-child{text-align:left}.metrics{display:flex;gap:24px;flex-wrap:wrap}.metrics strong{display:block;font-size:1.5rem}section{overflow:auto}</style>
    <main><h1>Listener study results</h1>${markup}</main></html>`, { status, headers: {
    'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'private, no-store',
    'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
    'X-Content-Type-Options': 'nosniff',
  } });
}

async function intake(request, env, key) {
  if (request.method !== 'POST') return json({ error: 'Method not allowed.' }, 405);
  if (!env.INTAKE_SECRET || request.headers.get('X-MuseGraph-Intake') !== env.INTAKE_SECRET) {
    return json({ error: 'Access denied.' }, 403);
  }
  let ballot;
  try {
    ballot = validateBallot(key, await readBallot(request));
  } catch {
    return json({ error: 'Invalid ballot.' }, 400);
  }
  const payload = JSON.stringify(ballot);
  const stored = await env.DB.prepare(`INSERT INTO ballots (session, payload) VALUES (?, ?)
    ON CONFLICT(session) DO NOTHING`).bind(ballot.session, payload).run();
  if (!stored.meta.changes) {
    const previous = await env.DB.prepare('SELECT payload FROM ballots WHERE session = ?')
      .bind(ballot.session).first();
    if (previous?.payload !== payload) return json({ error: 'Conflicting ballot.' }, 409);
  }
  return json({ received: true });
}

export default {
  async fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (path === '/intake') return intake(request, env, JSON.parse(env.STUDY_KEY));
    if (path !== '/' && path !== '/export') return json({ error: 'Not found.' }, 404);
    if (request.method !== 'GET') return json({ error: 'Method not allowed.' }, 405);
    const email = request.headers.get('oai-authenticated-user-email');
    if (!email) return html('<p><a href="/signin-with-chatgpt?returnTo=%2F">Sign in with ChatGPT</a></p>', 401);
    if (!env.ORGANIZER_EMAIL || email.toLowerCase() !== env.ORGANIZER_EMAIL.toLowerCase()) {
      return html('<p>This dashboard is available to the study organizer.</p>', 403);
    }
    const { results } = await env.DB.prepare('SELECT payload FROM ballots ORDER BY session').all();
    const ballots = results.map(({ payload }) => JSON.parse(payload));
    if (path === '/export') {
      return json(ballots, 200, { 'Content-Disposition': 'attachment; filename="musegraph-ballots.json"' });
    }
    const { totals, trials, preference, listeners } = summarize(JSON.parse(env.STUDY_KEY), ballots);
    const columns = (row) => `<td>${row.passage}</td><td>${row.whole_track}</td><td>${row.tie}</td><td>${row.skip}</td>`;
    return html(`<div class="metrics"><p><strong>${ballots.length}</strong>Completed ballots</p>
      <p><strong>${listeners}</strong>Sessions with ratings</p>
      <p><strong>${preference === null ? '—' : `${(preference * 100).toFixed(1)}%`}</strong>Mean agent preference</p></div>
      <p>Passage alignment is the agent ranker. Each session contributes equally to mean preference. Ties count as half and skips are omitted.</p>
      ${preference === null ? '<p>Preference will appear after the first rating arrives.</p>' : ''}
      <section><table><caption>Ratings by comparison</caption><thead><tr><th scope="col">Comparison</th><th scope="col">Agent</th><th scope="col">Baseline</th><th scope="col">Tie</th><th scope="col">Skip</th></tr></thead>
      <tbody>${Object.values(trials).map((row, i) => `<tr><th scope="row">${i + 1}</th>${columns(row)}</tr>`).join('')}</tbody>
      <tfoot><tr><th scope="row">Total</th>${columns(totals)}</tr></tfoot></table></section>
      <p><a href="/export">Download ballots</a></p>`);
  },
};
