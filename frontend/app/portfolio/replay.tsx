'use client';

import { useState } from 'react';

import { Button } from '@/components/ui/button';
import replay from '@/lib/portfolio-replay.json';

const labels = ['Search', 'Refine', 'Explain'];
const number = (value: number) => value.toFixed(2);

export function PortfolioReplay() {
  const [index, setIndex] = useState(0);
  const turn = replay[index];
  return (
    <section
      className="rounded-xl border bg-card p-5 sm:p-6"
      aria-labelledby="replay-title"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="replay-title" className="text-xl font-semibold">
          Three-turn demo
        </h2>
        <span className="text-xs text-muted-foreground">
          Recorded from the exact API
        </span>
      </div>
      <div className="mt-4 flex flex-wrap gap-2" aria-label="Replay turns">
        {labels.map((label, step) => (
          <Button
            key={label}
            variant={index === step ? 'secondary' : 'outline'}
            aria-pressed={index === step}
            onClick={() => setIndex(step)}
          >
            {label}
          </Button>
        ))}
      </div>
      <div className="mt-5 border-t pt-4" aria-live="polite">
        <blockquote className="font-medium">{turn.prompt}</blockquote>
        <p className="mt-2 text-sm text-muted-foreground">{turn.message}</p>
        <p className="mt-3 text-sm text-primary">
          {turn.seed} · {turn.differentHarmony && 'Different harmony'}
          {turn.differentArtist && ' · Different artist'}
        </p>
        <ol
          className="my-4 flex flex-wrap gap-2"
          aria-label="Operations recorded for this turn"
        >
          {turn.trace.map((step) => (
            <li
              key={step}
              className="rounded-md border bg-background px-3 py-2 text-xs text-muted-foreground"
            >
              {step}
            </li>
          ))}
        </ol>
        {turn.evidence ? (
          <AlignmentFigure evidence={turn.evidence} />
        ) : (
          <ol className="divide-y border-t" aria-label="Top three results">
            {turn.hits.map((hit) => (
              <li
                key={hit.title + hit.artist}
                className="grid grid-cols-[minmax(0,1fr)_auto] gap-3 py-2 text-sm"
              >
                <span>
                  {hit.title}{' '}
                  <span className="text-muted-foreground">· {hit.artist}</span>
                </span>
                <span className="font-mono text-primary">
                  {Math.round(hit.score * 100)}%
                </span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}

function AlignmentFigure({
  evidence,
}: {
  evidence: NonNullable<(typeof replay)[number]['evidence']>;
}) {
  const duration = Math.max(
    ...[evidence.query, evidence.match].map(([start, end]) => end - start),
  );
  return (
    <figure className="rounded-lg border bg-background p-4">
      <figcaption className="mb-3 text-sm font-semibold">
        Aligned beat spans
      </figcaption>
      {(
        [
          ['Seed', evidence.query],
          ['Match', evidence.match],
        ] as const
      ).map(([label, [start, end]]) => (
        <div
          key={label}
          className="mb-2 grid grid-cols-[3rem_minmax(0,1fr)] items-center gap-3 text-sm"
        >
          <span>{label}</span>
          <div>
            <div className="h-2 rounded bg-secondary" aria-hidden>
              <div
                className="h-full rounded bg-primary"
                style={{ width: `${(100 * (end - start)) / duration}%` }}
              />
            </div>
            <span className="font-mono text-xs text-muted-foreground">
              Beats {number(start)}–{number(end)}
            </span>
          </div>
        </div>
      ))}
      <p className="mt-3 text-sm text-muted-foreground">
        {evidence.matched}/{evidence.intervals} query intervals matched ·{' '}
        {evidence.shift} semitone shift · {Math.round(evidence.harmony * 100)}%
        chord similarity
      </p>
    </figure>
  );
}
