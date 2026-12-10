'use client';

import { useState } from 'react';

const source = [60, 62, 65, 64, 67];
const candidate = [65, 67, 70, 69, 72];
const intervals = (notes: number[]) =>
  notes.slice(1).map((note, index) => note - notes[index]);
const signed = (value: number) => `${value >= 0 ? '+' : ''}${value}`;

export function IntervalDemo() {
  const [shift, setShift] = useState(0);
  const shifted = candidate.map((note) => note + shift);
  return (
    <figure className="rounded-lg border bg-card p-4 sm:p-5">
      <figcaption className="font-semibold">
        Why a key change can preserve a match
      </figcaption>
      <p className="mt-2 text-sm text-muted-foreground">
        Move the example candidate up or down. Its notes change and its signed
        intervals stay the same.
      </p>
      <label className="my-4 block max-w-sm text-sm">
        Candidate transposition{' '}
        <span className="font-mono text-primary">
          {signed(shift)} semitones
        </span>
        <input
          type="range"
          min={-12}
          max={12}
          value={shift}
          onChange={(event) => setShift(Number(event.target.value))}
          className="mt-2 block w-full accent-primary"
        />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        {(
          [
            ['Seed', source],
            ['Transposed candidate', shifted],
          ] as const
        ).map(([label, notes]) => (
          <div key={label} className="rounded-md border bg-background p-3">
            <h3 className="text-sm font-medium">{label}</h3>
            <div className="mt-3 flex h-16 items-end gap-2" aria-hidden>
              {notes.map((note, index) => (
                <span
                  key={index}
                  className="relative h-full flex-1 border-b border-secondary"
                >
                  <span
                    className="absolute inset-x-0 h-1.5 rounded bg-primary"
                    style={{ bottom: `${(note - 50) * 2.5}%` }}
                  />
                </span>
              ))}
            </div>
            <p className="mt-2 font-mono text-xs text-muted-foreground">
              Notes {notes.join(' · ')}
            </p>
            <p className="mt-1 font-mono text-xs text-primary">
              Intervals {intervals(notes).map(signed).join(' · ')}
            </p>
          </div>
        ))}
      </div>
    </figure>
  );
}
