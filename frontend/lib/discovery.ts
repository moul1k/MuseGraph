import data from './demo-catalog.json';

export type Focus = 'melody' | 'harmony' | 'rhythm';
export type Weights = Record<Focus, number>;
export type Track = (typeof data.tracks)[number];
export type BeatRange = { start: number; end: number };
export type Evidence = {
  query: BeatRange;
  match: BeatRange;
  query_pitches: number[];
  match_pitches: number[];
  matched_intervals: number;
  query_intervals: number;
  transposition_semitones: number | null;
  query_chords: string[];
  match_chords: string[];
};
export type Match = {
  track: Track;
  score: number;
  melody: number;
  harmony: number | null;
  rhythm: number;
  evidence?: Evidence;
};
type Recommendation = {
  track: Track;
  score: number;
  melodic_similarity: number;
  harmonic_similarity: number;
  rhythmic_similarity: number;
};
type Intent = {
  track_id: string;
  focus: Focus;
  different_harmony: boolean;
  excluded_artists: string[];
};
export type Reply = {
  session_id: string;
  status: string;
  message: string;
  query: Intent | null;
  results: Match[];
  explained: Match | null;
};

export const demoTracks = data.tracks;
export const initialWeights: Weights = { melody: 70, harmony: 20, rhythm: 10 };
export const facets: Focus[] = ['melody', 'harmony', 'rhythm'];
const passages: Record<string, Record<Focus, Match[]>> = data.passages;
const similarities: Record<string, Recommendation[]> = data.similarities;
const demoHelp =
  'Try “same melody”, “match rhythm”, “different harmony”, or “why result 1?”.';

function shape(item: Recommendation): Match {
  return {
    track: item.track,
    score: item.score,
    melody: item.melodic_similarity,
    harmony: item.harmonic_similarity,
    rhythm: item.rhythmic_similarity,
  };
}

export function demoRanking(track: string, weights: Weights): Match[] {
  const total = weights.melody + weights.harmony + weights.rhythm;
  if (!total) return [];
  return (similarities[track] ?? [])
    .map((item) => ({
      ...shape(item),
      score:
        (weights.melody * item.melodic_similarity +
          weights.harmony * item.harmonic_similarity +
          weights.rhythm * item.rhythmic_similarity) /
        total,
    }))
    .sort(
      (a, b) =>
        b.score - a.score || a.track.track_id.localeCompare(b.track.track_id),
    );
}

export function demoTurn(
  message: string,
  seed: string,
  previous: Reply | null,
): Reply {
  let query: Intent = previous?.query ?? {
    track_id: seed,
    focus: 'melody',
    different_harmony: false,
    excluded_artists: [],
  };
  const last = previous?.results ?? [];
  let explained: Match | null = null;
  let search = false;
  const respond = (
    status: string,
    text: string,
    results: Match[],
    evidence: Match | null,
  ): Reply => ({
    session_id: 'demo',
    status,
    message: text,
    query: status === 'ok' ? query : (previous?.query ?? null),
    results,
    explained: evidence,
  });
  const command = message
    .trim()
    .toLowerCase()
    .replace(/[.?!]+$/, '');
  for (const clause of command.split(
    /[,;]\s*(?:(?:and|but)\s+)?|\s+(?:but|and)\s+/,
  )) {
    if (
      ['keep that constraint', 'keep the constraints', 'keep that'].includes(
        clause,
      )
    )
      continue;
    const facet = /^(?:same|match|keep the) (melody|harmony|rhythm)$/.exec(
      clause,
    );
    const reference = /^(why|explain|more like) result ([1-9]\d?)$/.exec(
      clause,
    );
    const exclusion = /^exclude (?:the )?(first|second|third) artist$/.exec(
      clause,
    );
    if (facet) {
      query = { ...query, focus: facet[1] as Focus };
    } else if (['different harmony', 'change the harmony'].includes(clause)) {
      query = { ...query, different_harmony: true, focus: 'melody' };
    } else if (clause === 'allow similar harmony') {
      query = { ...query, different_harmony: false };
    } else if (reference) {
      const hit = last[Number(reference[2]) - 1];
      if (!hit)
        return respond(
          'clarify',
          'That result is not in the previous list.',
          last,
          null,
        );
      if (reference[1] === 'more like') {
        query = { ...query, track_id: hit.track.track_id };
      } else {
        explained = hit;
        continue;
      }
    } else if (exclusion) {
      const hit = last[['first', 'second', 'third'].indexOf(exclusion[1])];
      if (!hit)
        return respond(
          'clarify',
          'Search for matches before excluding an artist.',
          last,
          null,
        );
      query = {
        ...query,
        excluded_artists: [
          ...new Set([...query.excluded_artists, hit.track.artist]),
        ],
      };
    } else if (
      !['search', 'find similar passages', 'try again'].includes(clause)
    ) {
      return respond('clarify', demoHelp, last, null);
    }
    search = true;
  }
  if (!search && !explained) return respond('clarify', demoHelp, last, null);
  if (query.focus === 'harmony' && query.different_harmony) {
    return respond(
      'clarify',
      'Choose melody or rhythm focus, or say “allow similar harmony”.',
      last,
      null,
    );
  }
  const results = search
    ? (passages[query.track_id]?.[query.focus] ?? []).filter(
        (hit) =>
          !query.excluded_artists.includes(hit.track.artist) &&
          (!query.different_harmony ||
            (hit.harmony !== null && hit.harmony <= 0.5)),
      )
    : last;
  const evidence = explained?.evidence;
  const response =
    explained && evidence
      ? `${explained.track.title} matches ${evidence.matched_intervals} of ${evidence.query_intervals} intervals at beats ${beatLabel(evidence.match)}.`
      : results.length
        ? `Found ${results.length} matching tracks.`
        : 'No passages meet these controls.';
  return respond('ok', response, results, explained);
}

export function beatLabel(span: BeatRange) {
  return `${Number(span.start.toFixed(2))}–${Number(span.end.toFixed(2))}`;
}

export async function request<T>(
  endpoint: string,
  path: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(`${endpoint}${path}`, init);
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as {
      detail?: unknown;
    } | null;
    throw new Error(
      typeof payload?.detail === 'string'
        ? payload.detail
        : `Request failed (${response.status}).`,
    );
  }
  return (await response.json()) as T;
}

function post(body: object): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  };
}

export async function liveRanking(
  endpoint: string,
  trackId: string,
  weights: Weights,
) {
  const result = await request<{ recommendations: Recommendation[] }>(
    endpoint,
    '/recommend',
    post({
      seed_track_ids: [trackId],
      weights: {
        melody: weights.melody / 100,
        harmony: weights.harmony / 100,
        rhythm: weights.rhythm / 100,
      },
      top_k: 10,
    }),
  );
  return result.recommendations.map(shape);
}

export function liveTurn(
  endpoint: string,
  message: string,
  trackId: string,
  prior: Reply | null,
) {
  return request<Reply>(
    endpoint,
    '/discovery/turn',
    post({
      message,
      ...(prior ? { session_id: prior.session_id } : { track_id: trackId }),
    }),
  );
}
