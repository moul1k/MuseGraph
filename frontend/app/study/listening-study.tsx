'use client';

import { useRef, useState } from 'react';

import { Button } from '@/components/ui/button';

type Choice = 'a' | 'b' | 'tie' | 'skip';
type Trial = { id: string; reference: string; candidates: [string, string] };
type Manifest = { study: string; trials: Trial[] };
type Ballot = {
  study: string;
  session: string;
  responses: { id: string; order: [string, string]; choice: Choice }[];
};

const root = `${process.env.NEXT_PUBLIC_MUSEGRAPH_BASE_PATH ?? ''}/study`;
const ballotEndpoint = process.env.NEXT_PUBLIC_MUSEGRAPH_BALLOT_URL;
const choices = [
  ['a', 'A'],
  ['b', 'B'],
  ['tie', 'No preference'],
  ['skip', 'Skip'],
] as const;

function shuffle<T>(items: T[]): T[] {
  const copy = [...items];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

export function ListeningStudy() {
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [ballot, setBallot] = useState<Ballot | null>(null);
  const [heard, setHeard] = useState<string[]>([]);
  const [choice, setChoice] = useState<Choice | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [submitted, setSubmitted] = useState(false);
  const audio = useRef<HTMLAudioElement[]>([]);
  const trial = manifest?.trials[ballot?.responses.length ?? 0];

  async function start() {
    setBusy(true);
    setError('');
    try {
      const response = await fetch(`${root}/trials.json`);
      if (!response.ok)
        throw new Error('The comparisons could not load. Please try again.');
      const data = (await response.json()) as Manifest;
      const trials = shuffle(data.trials).map(
        (item): Trial => ({
          ...item,
          candidates:
            Math.random() < 0.5
              ? item.candidates
              : [item.candidates[1], item.candidates[0]],
        }),
      );
      setBallot({
        study: data.study,
        session: crypto.randomUUID(),
        responses: [],
      });
      setManifest({ ...data, trials });
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : 'Could not start the study.',
      );
    } finally {
      setBusy(false);
    }
  }

  function next() {
    if (!trial || !ballot || !choice || (choice !== 'skip' && heard.length < 3))
      return;
    for (const player of audio.current) player.pause();
    audio.current = [];
    setBallot({
      ...ballot,
      responses: [
        ...ballot.responses,
        { id: trial.id, order: trial.candidates, choice },
      ],
    });
    setChoice(null);
    setHeard([]);
  }

  function download() {
    if (!ballot || trial) return;
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(ballot, null, 2)], { type: 'application/json' }),
    );
    const link = document.createElement('a');
    link.href = url;
    link.download = `musegraph-${ballot.session}.json`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function submit() {
    if (!ballotEndpoint || !ballot || trial || busy || submitted) return;
    setBusy(true);
    setError('');
    try {
      const response = await fetch(ballotEndpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(ballot),
        signal: AbortSignal.timeout(15000),
      });
      if (!response.ok || (await response.json()).received !== true) {
        throw new Error('No receipt');
      }
      setSubmitted(true);
    } catch {
      setError(
        'We could not confirm your submission. Retry or download your ballot.',
      );
    } finally {
      setBusy(false);
    }
  }

  if (!manifest || !ballot) {
    return (
      <section className="space-y-4 rounded-xl border bg-card p-5">
        <h2 className="text-lg font-semibold">
          12 comparisons · about four minutes
        </h2>
        <p className="text-sm text-muted-foreground">
          Participation is optional. The ballot contains your choices, clip
          order, and a random session ID. Submit it to the study organizer or
          keep a copy. The ballot contains no name or contact information.
        </p>
        <Button disabled={busy} onClick={() => void start()}>
          {busy ? 'Loading…' : 'Start listening'}
        </Button>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
      </section>
    );
  }

  if (!trial) {
    const rated = ballot.responses.filter(
      (response) => response.choice !== 'skip',
    ).length;
    return (
      <section className="space-y-4 rounded-xl border bg-card p-5">
        <h2 className="text-lg font-semibold">Listening complete</h2>
        <p className="text-sm text-muted-foreground">
          You rated {rated} of {manifest.trials.length} comparisons.
          {!ballotEndpoint && ' Download your ballot to return it privately.'}
        </p>
        {submitted && (
          <output className="block">
            Ratings received. Thank you for listening.
          </output>
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          {ballotEndpoint && !submitted && (
            <Button disabled={busy} onClick={() => void submit()}>
              {busy ? 'Submitting…' : 'Submit ratings'}
            </Button>
          )}
          <Button variant="outline" onClick={download}>
            Download ballot
          </Button>
        </div>
      </section>
    );
  }

  return (
    <section
      className="space-y-5 rounded-xl border bg-card p-5"
      aria-label="Current comparison"
    >
      <h2 aria-live="polite" className="text-lg font-semibold">
        Comparison {ballot.responses.length + 1} of {manifest.trials.length}
      </h2>
      {(
        [
          ['Reference', trial.reference],
          ['Candidate A', trial.candidates[0]],
          ['Candidate B', trial.candidates[1]],
        ] as const
      ).map(([label, clip], index) => (
        <div key={clip} className="space-y-1">
          <p className="text-sm font-medium">
            {label}{' '}
            {heard.includes(clip) && (
              <span className="font-normal text-muted-foreground">
                · played
              </span>
            )}
          </p>
          {/* oxlint-disable-next-line jsx-a11y/media-has-caption -- Instrumental stimuli have no dialogue or captions that preserve the blind task. */}
          <audio
            ref={(player) => {
              if (player) audio.current[index] = player;
            }}
            aria-label={label}
            className="w-full"
            controls
            preload="metadata"
            src={`${root}/audio/${clip}.wav`}
            onPlay={(event) => {
              for (const player of audio.current)
                if (player && player !== event.currentTarget) player.pause();
            }}
            onEnded={() =>
              setHeard((clips) =>
                clips.includes(clip) ? clips : [...clips, clip],
              )
            }
          />
        </div>
      ))}
      <fieldset className="space-y-2">
        <legend className="mb-2 text-sm font-medium">
          Which melody is closer to the reference?
        </legend>
        <div className="flex flex-wrap gap-3">
          {choices.map(([value, label]) => (
            <label
              key={value}
              className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm has-checked:border-primary"
            >
              <input
                type="radio"
                name="choice"
                className="accent-primary"
                checked={choice === value}
                onChange={() => setChoice(value)}
                disabled={value !== 'skip' && heard.length < 3}
              />
              {label}
            </label>
          ))}
        </div>
        {heard.length < 3 && (
          <p className="text-xs text-muted-foreground">
            Play all three clips through to unlock ratings. You can skip any
            comparison.
          </p>
        )}
      </fieldset>
      <Button disabled={!choice} onClick={next}>
        {ballot.responses.length + 1 === manifest.trials.length
          ? 'Finish'
          : 'Next comparison'}
      </Button>
    </section>
  );
}
