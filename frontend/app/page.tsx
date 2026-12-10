'use client';

import { useEffect, useState, type SubmitEvent } from 'react';
import Link from 'next/link';
import { Activity, AudioLines, Search, Sparkles } from 'lucide-react';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  apiTracks,
  beatLabel,
  catalogTurn,
  facets,
  initialWeights,
  liveRanking,
  liveTurn,
  type Match,
  type Reply,
  type Track,
  type Weights,
} from '@/lib/discovery';
import { loadPublicCatalog, type PublicCatalog } from '@/lib/public-catalog';

const hostedEndpoint = (
  process.env.NEXT_PUBLIC_MUSEGRAPH_API_URL ?? ''
).replace(/\/+$/, '');
const localEndpoint = 'http://127.0.0.1:8000';
const suggestions = [
  'Same melody',
  'Same melody but different harmony',
  'Why result 1?',
];
const percent = (value: number) => Math.round(value * 100);

export default function Home() {
  const [endpoint, setEndpoint] = useState(hostedEndpoint);
  const [mode, setMode] = useState<'agent' | 'similarity'>('agent');
  const [search, setSearch] = useState('');
  const [catalog, setCatalog] = useState<PublicCatalog | null>(null);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [seed, setSeed] = useState<Track | null>(null);
  const [catalogCount, setCatalogCount] = useState<number | null>(null);
  const [reply, setReply] = useState<Reply | null>(null);
  const [prompt, setPrompt] = useState('');
  const [weights, setWeights] = useState<Weights>(initialWeights);
  const [ranking, setRanking] = useState<Match[]>([]);
  const [ranRanking, setRanRanking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [catalogError, setCatalogError] = useState('');
  const [retry, setRetry] = useState(0);
  const searchTerm = search.trim().toLowerCase();
  const publicTracks = catalog?.tracks ?? [];
  const starterTracks = [
    publicTracks.find(
      (track) => track.title === 'I Believe' && track.dataset === 'pop909',
    ),
    publicTracks.find((track) => track.title === "I'm A Believer"),
    ...publicTracks.slice(0, 10),
  ].filter((track): track is NonNullable<typeof track> => !!track);
  const filtered = endpoint
    ? tracks
    : searchTerm
      ? publicTracks
          .filter((track) =>
            `${track.title} ${track.artist}`.toLowerCase().includes(searchTerm),
          )
          .slice(0, 30)
      : starterTracks;
  const results = mode === 'agent' ? (reply?.results ?? []) : ranking;
  const activeSeed =
    [
      ...(endpoint ? tracks : publicTracks),
      ...results.map((match) => match.track),
    ].find((track) => track.track_id === reply?.query?.track_id) ?? seed;

  useEffect(() => {
    let current = true;
    const controller = new AbortController();
    if (endpoint) {
      const signal = AbortSignal.any([
        controller.signal,
        AbortSignal.timeout(endpoint === localEndpoint ? 12_000 : 90_000),
      ]);
      apiTracks(endpoint, 'I Believe', signal)
        .then(async (result) =>
          result.tracks.length ? result : apiTracks(endpoint, '', signal),
        )
        .then((result) => {
          if (!current) return;
          setTracks(result.tracks);
          setCatalogCount(result.total_catalog_tracks);
          setSeed(
            result.tracks.find(
              (track) =>
                track.title === 'I Believe' &&
                track.dataset.startsWith('pop909'),
            ) ??
              result.tracks[0] ??
              null,
          );
        })
        .catch((failure: unknown) => {
          if (!current) return;
          setCatalogError(
            endpoint === localEndpoint &&
              (failure instanceof TypeError || signal.aborted)
              ? 'Could not reach the local API on port 8000. Start MuseGraph and allow loopback access if your browser asks.'
              : errorMessage(failure),
          );
        });
      return () => {
        current = false;
        controller.abort();
      };
    }
    loadPublicCatalog()
      .then((loaded) => {
        if (!current) return;
        setCatalog(loaded);
        setSeed(
          loaded.tracks.find(
            (track) =>
              track.title === 'I Believe' && track.dataset === 'pop909',
          ) ?? loaded.tracks[0],
        );
      })
      .catch((failure: unknown) => {
        if (current) setCatalogError(errorMessage(failure));
      });
    return () => {
      current = false;
    };
  }, [endpoint, retry]);

  function switchCatalog() {
    setEndpoint(endpoint ? '' : hostedEndpoint || localEndpoint);
    setSearch('');
    setTracks([]);
    setSeed(null);
    setCatalogCount(null);
    setReply(null);
    setPrompt('');
    setRanking([]);
    setRanRanking(false);
    setError('');
    setCatalogError('');
  }

  function selectTrack(track: Track) {
    setSeed(track);
    setReply(null);
    setRanking([]);
    setRanRanking(false);
    setError('');
  }

  async function searchTracks(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!endpoint || busy) return;
    setBusy(true);
    setError('');
    try {
      const result = await apiTracks(endpoint, search.trim());
      setTracks(result.tracks);
      setCatalogCount(result.total_catalog_tracks);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  async function runPrompt(message: string) {
    if (!message.trim() || busy || (!endpoint && (!catalog || !seed))) return;
    setBusy(true);
    setError('');
    try {
      if (endpoint) {
        setReply(await liveTurn(endpoint, message, seed?.track_id, reply));
      } else if (catalog && seed) {
        await catalog.preparePassages();
        setReply(
          catalogTurn(message, seed.track_id, reply, (intent) =>
            catalog.retrieve(intent),
          ),
        );
      }
      setPrompt('');
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  async function runRanking() {
    if (!seed || busy || !facets.some((facet) => weights[facet])) return;
    setBusy(true);
    setError('');
    try {
      setRanking(
        endpoint
          ? await liveRanking(endpoint, seed.track_id, weights)
          : ((await catalog?.ranking(seed.track_id, weights)) ?? []),
      );
      setRanRanking(true);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-6xl px-5 sm:px-8">
      <header className="flex min-h-20 flex-wrap items-center justify-between gap-3 border-b py-4">
        <div className="flex items-center gap-2.5">
          <AudioLines aria-hidden className="size-6 text-primary" />
          <span className="text-xl font-semibold tracking-tight">
            MuseGraph
          </span>
        </div>
        <nav
          aria-label="Project links"
          className="flex items-center gap-5 text-sm text-muted-foreground"
        >
          <Link href="/portfolio/" className="hover:text-primary">
            Demo &amp; case study
          </Link>
          <a href="#benchmark" className="hover:text-primary">
            Benchmark
          </a>
          <a
            href="https://github.com/moul1k/MuseGraph"
            className="hover:text-primary"
          >
            GitHub
          </a>
        </nav>
      </header>

      <div className="py-8 sm:py-12">
        <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">
          Music discovery by structure
        </h1>
        <p className="mt-3 max-w-xl text-muted-foreground">
          Find a matching phrase, compare chords, or rank tracks by melody,
          harmony, and rhythm.
        </p>
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-[17.5rem_minmax(0,1fr)]">
        <aside className="rounded-xl border bg-card p-4">
          <div className="mb-4 flex items-center justify-between gap-2">
            <h2 className="font-semibold">Catalog</h2>
            <span className="text-xs text-primary">
              {endpoint ? 'Exact API' : 'POP909 · Lakh Clean'}
            </span>
          </div>
          <Button
            variant="outline"
            className="mb-3 w-full"
            disabled={busy}
            onClick={switchCatalog}
          >
            {endpoint
              ? 'Use browser catalog'
              : hostedEndpoint
                ? 'Connect exact API'
                : 'Connect local API'}
          </Button>
          <form onSubmit={searchTracks} className="flex gap-2">
            <Input
              aria-label="Search by title or artist"
              placeholder="Search title or artist"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              maxLength={200}
              className="h-10"
            />
            {endpoint && (
              <Button
                type="submit"
                size="icon-lg"
                aria-label="Search catalog"
                disabled={busy || catalogCount === null}
              >
                <Search />
              </Button>
            )}
          </form>
          <ul
            className="mt-3 max-h-80 space-y-1 overflow-auto"
            aria-label="Seed tracks"
          >
            {filtered.map((track) => (
              <li key={track.track_id}>
                <button
                  type="button"
                  aria-pressed={track.track_id === seed?.track_id}
                  disabled={busy}
                  onClick={() => selectTrack(track)}
                  className="w-full rounded-md border border-transparent px-3 py-2 text-left hover:bg-secondary aria-pressed:border-primary/35 aria-pressed:bg-primary/10"
                >
                  <span className="block text-sm font-medium">
                    {track.title}
                  </span>
                  <span className="block text-xs text-muted-foreground">
                    {track.artist} · {sourceLabel(track.dataset)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {filtered.length === 0 && (
            <p
              aria-live="polite"
              className="mt-3 text-sm text-muted-foreground"
            >
              {catalogError ||
                ((endpoint ? catalogCount !== null : !!catalog)
                  ? 'No matching tracks.'
                  : 'Loading tracks…')}
            </p>
          )}
          {catalogError && (
            <div className="mt-3 flex items-center gap-3">
              <Button
                variant="outline"
                onClick={() => {
                  setCatalogError('');
                  setRetry(retry + 1);
                }}
              >
                Retry
              </Button>
              {endpoint === localEndpoint && !hostedEndpoint && (
                <a
                  className="text-xs text-primary underline"
                  href="http://127.0.0.1:3000/"
                >
                  Open local preview
                </a>
              )}
            </div>
          )}
          {(endpoint ? catalogCount !== null : !!catalog) && (
            <p className="mt-3 border-t pt-3 text-xs text-muted-foreground">
              {(endpoint
                ? catalogCount
                : catalog?.tracks.length
              )?.toLocaleString()}{' '}
              indexed tracks
              {!endpoint && (
                <a
                  className="ml-2 underline"
                  href="https://github.com/moul1k/MuseGraph/blob/main/docs/deployment.md#github-pages"
                >
                  Sources
                </a>
              )}
            </p>
          )}
        </aside>

        <section
          className="min-w-0 overflow-hidden rounded-xl border bg-card"
          aria-label="Discovery workspace"
        >
          <div className="flex flex-wrap gap-1 border-b p-2">
            <Button
              variant={mode === 'agent' ? 'secondary' : 'ghost'}
              aria-pressed={mode === 'agent'}
              onClick={() => {
                setMode('agent');
                setError('');
              }}
            >
              <Sparkles aria-hidden /> Discovery agent
            </Button>
            <Button
              variant={mode === 'similarity' ? 'secondary' : 'ghost'}
              aria-pressed={mode === 'similarity'}
              onClick={() => {
                setMode('similarity');
                setError('');
              }}
            >
              <Activity aria-hidden /> Track similarity
            </Button>
          </div>
          <div className="space-y-5 p-4 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-xl font-semibold">
                {mode === 'agent' ? 'Passage search' : 'Whole-track ranking'}
              </h2>
              {seed && (
                <p className="text-sm text-muted-foreground">
                  Seed ·{' '}
                  <span className="text-foreground">
                    {(mode === 'agent' ? activeSeed : seed)?.title}
                  </span>
                </p>
              )}
            </div>
            {mode === 'agent' ? (
              <>
                <form
                  className="flex gap-2"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void runPrompt(prompt);
                  }}
                >
                  <Input
                    aria-label="Discovery instruction"
                    className="h-10"
                    placeholder="Same melody but different harmony"
                    value={prompt}
                    onChange={(event) => setPrompt(event.target.value)}
                    maxLength={600}
                  />
                  <Button
                    type="submit"
                    className="h-10 px-4"
                    disabled={busy || (!seed && !endpoint) || !prompt.trim()}
                  >
                    Ask
                  </Button>
                </form>
                <div className="flex flex-wrap gap-2">
                  {suggestions.map((suggestion) => (
                    <Button
                      key={suggestion}
                      variant="outline"
                      disabled={
                        busy ||
                        !seed ||
                        (suggestion === 'Why result 1?' && !results.length)
                      }
                      onClick={() => void runPrompt(suggestion)}
                    >
                      {suggestion}
                    </Button>
                  ))}
                  {reply && (
                    <Button
                      variant="ghost"
                      disabled={busy}
                      onClick={() => setReply(null)}
                    >
                      Reset
                    </Button>
                  )}
                </div>
                <p className="text-xs text-muted-foreground">
                  {endpoint
                    ? 'Searches the full passage index. Try “same melody” or add a range such as “beats 18–22”.'
                    : 'Matches the opening phrase against sampled passages using MIDI fingerprints.'}
                </p>
                {reply && (
                  <div
                    aria-live="polite"
                    className="rounded-lg border border-primary/25 bg-primary/5 p-3 text-sm"
                  >
                    <p>{reply.message}</p>
                    {reply.query && (
                      <p className="mt-1 text-muted-foreground">
                        Focus: {reply.query.focus}
                        {reply.query.beats &&
                          ` · Beats ${beatLabel(reply.query.beats)}`}
                        {reply.query.different_harmony &&
                          ' · Different harmony'}
                        {reply.different_artist && ' · Different artist'}
                        {!!reply.query.excluded_artists.length &&
                          ` · Excluded ${reply.query.excluded_artists.join(', ')}`}
                      </p>
                    )}
                    {reply.explained?.evidence && (
                      <Alignment match={reply.explained} />
                    )}
                    {!!reply.trace?.length && (
                      <details className="mt-3 text-muted-foreground">
                        <summary className="cursor-pointer text-foreground">
                          How it searched
                        </summary>
                        <ol className="ml-4 mt-1 list-decimal space-y-1">
                          {reply.trace.map((step) => (
                            <li key={step}>{step}</li>
                          ))}
                        </ol>
                      </details>
                    )}
                  </div>
                )}
              </>
            ) : (
              <div className="space-y-3">
                <div className="grid gap-4 sm:grid-cols-3">
                  {facets.map((facet) => (
                    <label key={facet} className="block text-sm capitalize">
                      {facet}{' '}
                      <span className="font-mono text-primary">
                        {weights[facet]}
                      </span>
                      <input
                        type="range"
                        min={0}
                        max={100}
                        value={weights[facet]}
                        aria-label={`${facet} weight`}
                        onChange={(event) =>
                          setWeights({
                            ...weights,
                            [facet]: Number(event.target.value),
                          })
                        }
                        className="mt-2 block w-full accent-primary"
                      />
                    </label>
                  ))}
                </div>
                <Button
                  disabled={
                    busy || !seed || !facets.some((facet) => weights[facet])
                  }
                  onClick={() => void runRanking()}
                >
                  Rank tracks
                </Button>
                {ranRanking && (
                  <p className="text-sm text-muted-foreground">
                    Ranked {ranking.length} tracks.
                  </p>
                )}
              </div>
            )}
            {busy && (
              <output className="block text-sm text-muted-foreground">
                Searching…
              </output>
            )}
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            {!!results.length && (
              <ol className="divide-y border-t" aria-label="Ranked matches">
                {results.slice(0, 10).map((match, index) => (
                  <li key={match.track.track_id}>
                    <details className="group py-3">
                      <summary className="grid cursor-pointer grid-cols-[1.5rem_minmax(0,1fr)_auto] items-center gap-2 rounded-md py-1">
                        <span className="font-mono text-xs text-muted-foreground">
                          {index + 1}
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate font-medium">
                            {match.track.title}
                          </span>
                          <span className="block text-xs text-muted-foreground">
                            {match.track.artist} ·{' '}
                            {sourceLabel(match.track.dataset)}
                          </span>
                        </span>
                        <span className="font-mono font-semibold text-primary">
                          {percent(match.score)}%
                        </span>
                      </summary>
                      <div className="mt-2 pl-8">
                        <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
                          {facets.map((facet) => (
                            <span key={facet} className="capitalize">
                              {facet}{' '}
                              {match[facet] === null
                                ? 'unknown'
                                : `${percent(match[facet])}%`}
                            </span>
                          ))}
                        </div>
                        {match.evidence && <Alignment match={match} />}
                      </div>
                    </details>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </section>
      </div>

      <section
        id="benchmark"
        className="my-10 rounded-xl border bg-card p-4 sm:p-6"
      >
        <h2 className="text-xl font-semibold">Real-corpus benchmark</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          199 phrase queries across 100 POP909 works, searched against 3,867
          tracks from POP909 and Lakh Clean.
        </p>
        <dl className="mt-5 grid gap-4 sm:grid-cols-3">
          <Metric value="95.7%" label="Whole-track recall@10" />
          <Metric value="78.6%" label="Passage recall@10" />
          <Metric value="77.3%" label="Localized recall@10" />
        </dl>
        <p className="mt-5 text-sm text-muted-foreground">
          This test measures same-work alternate arrangements.{' '}
          <a
            className="text-primary underline underline-offset-4"
            href="https://github.com/moul1k/MuseGraph/blob/main/docs/real-corpus-evaluation.md"
          >
            Read the methodology and results
          </a>
          .
        </p>
      </section>
    </main>
  );
}

function errorMessage(failure: unknown) {
  return failure instanceof Error ? failure.message : 'The request failed.';
}

function sourceLabel(dataset: string) {
  if (dataset.startsWith('pop909')) return 'POP909';
  if (dataset.startsWith('lakh-clean')) return 'Lakh Clean';
  return dataset;
}

function Metric({ value, label }: { value: string; label: string }) {
  return (
    <div className="border-t pt-3">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="mt-1 font-mono text-2xl text-primary">{value}</dd>
    </div>
  );
}

function Alignment({ match }: { match: Match }) {
  const evidence = match.evidence;
  if (!evidence) return null;
  return (
    <div className="mt-3 space-y-2 text-sm text-muted-foreground">
      <p>
        Query beats {beatLabel(evidence.query)} · Match beats{' '}
        {beatLabel(evidence.match)}
      </p>
      {'matched_intervals' in evidence && (
        <>
          <p>
            {evidence.matched_intervals}/{evidence.query_intervals} intervals
            matched
            {evidence.transposition_semitones !== null &&
              ` · Pitch shift ${evidence.transposition_semitones} semitones`}
          </p>
          <div className="grid gap-2 sm:grid-cols-2">
            <PitchStrip
              label="Query pitches"
              pitches={evidence.query_pitches}
            />
            <PitchStrip
              label="Match pitches"
              pitches={evidence.match_pitches}
            />
          </div>
          {!!evidence.match_chords.length && (
            <p>Estimated chords: {evidence.match_chords.join(' · ')}</p>
          )}
        </>
      )}
    </div>
  );
}

function PitchStrip({ label, pitches }: { label: string; pitches: number[] }) {
  const lo = Math.min(...pitches);
  const range = Math.max(1, Math.max(...pitches) - lo);
  return (
    <div className="rounded-md border bg-background/75 p-2">
      <p>{label}</p>
      <div className="mt-2 flex h-8 gap-1" aria-hidden>
        {pitches.map((pitch, index) => (
          <span key={index} className="relative min-w-0 flex-1">
            <span
              className="absolute inset-x-0 h-1 rounded bg-primary/80"
              style={{ bottom: `${((pitch - lo) / range) * 78}%` }}
            />
          </span>
        ))}
      </div>
      <span className="sr-only">{pitches.join(', ')}</span>
    </div>
  );
}
