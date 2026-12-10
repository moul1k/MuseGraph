import Link from 'next/link';

import { IntervalDemo } from './algorithm';
import { PortfolioReplay } from './replay';

export const metadata = {
  title: 'Discovery case study · MuseGraph',
  description:
    'An evaluated multi-turn music discovery agent on a real MIDI catalog.',
};

export default function PortfolioPage() {
  return (
    <main className="mx-auto max-w-4xl px-5 py-8 sm:px-8 sm:py-12">
      <header className="flex flex-wrap justify-between gap-3 border-b pb-5 text-sm">
        <Link className="font-semibold text-primary hover:underline" href="/">
          MuseGraph
        </Link>
        <nav
          className="flex flex-wrap gap-4 text-muted-foreground"
          aria-label="Portfolio links"
        >
          <Link href="/study/" className="hover:text-primary">
            Listening study
          </Link>
          <a
            className="hover:text-primary"
            href="https://github.com/moul1k/MuseGraph/blob/main/docs/portfolio-case-study.md"
          >
            Case study on GitHub
          </a>
        </nav>
      </header>
      <section className="py-9">
        <h1 className="max-w-2xl text-4xl font-semibold tracking-tight sm:text-5xl">
          Find the phrase, keep the constraint.
        </h1>
        <p className="mt-4 max-w-2xl text-muted-foreground">
          MuseGraph searches musical structure across real MIDI. This replay
          shows a request, a follow-up using a previous result, and the evidence
          behind the next match.
        </p>
      </section>
      <PortfolioReplay />
      <section
        className="my-10 space-y-4 border-t pt-7"
        aria-labelledby="algorithm-title"
      >
        <h2 id="algorithm-title" className="text-2xl font-semibold">
          How a passage is ranked
        </h2>
        <ol className="grid gap-3 sm:grid-cols-3">
          {[
            [
              'Extract structure',
              'Read the melody as signed pitch intervals and estimate chords and rhythm from MIDI.',
            ],
            [
              'Shortlist windows',
              'Compare local signatures across the catalog to find passages worth aligning.',
            ],
            [
              'Align and rank',
              'Use Smith–Waterman on pitch intervals, score the other facets, and keep the best span per track.',
            ],
          ].map(([title, description]) => (
            <li key={title} className="rounded-lg border bg-card p-4">
              <h3 className="font-semibold text-primary">{title}</h3>
              <p className="mt-2 text-sm text-muted-foreground">
                {description}
              </p>
            </li>
          ))}
        </ol>
        <IntervalDemo />
      </section>
      <section className="my-10 space-y-3 border-t pt-7">
        <h2 className="text-2xl font-semibold">Evaluation and trade-offs</h2>
        <p className="max-w-2xl text-muted-foreground">
          The case study compares passage search with whole-track cosine on
          cross-song structure, and compares dialogue policies on held-out
          constraint retention.
        </p>
        <div className="grid gap-4 sm:grid-cols-2">
          <Comparison
            title="Cross-song nDCG@10"
            baselineLabel="Whole-track cosine"
            agentLabel="Passage alignment"
            baseline={0.072}
            agent={0.593}
            baselineText="0.072"
            agentText="0.593"
          />
          <Comparison
            title="Exclusion retention"
            baselineLabel="Command grammar"
            agentLabel="Hybrid agent"
            baseline={8 / 12}
            agent={1}
            baselineText="8/12"
            agentText="12/12"
          />
        </div>
        <a
          className="text-primary underline underline-offset-4"
          href="https://github.com/moul1k/MuseGraph/blob/main/docs/portfolio-case-study.md"
        >
          Read the results and limitations
        </a>
      </section>
    </main>
  );
}

function Comparison({
  title,
  baselineLabel,
  agentLabel,
  baseline,
  agent,
  baselineText,
  agentText,
}: {
  title: string;
  baselineLabel: string;
  agentLabel: string;
  baseline: number;
  agent: number;
  baselineText: string;
  agentText: string;
}) {
  return (
    <figure className="rounded-lg border bg-card p-4">
      <figcaption className="mb-3 font-semibold">{title}</figcaption>
      {(
        [
          [baselineLabel, baseline, baselineText, 'bg-muted-foreground'],
          [agentLabel, agent, agentText, 'bg-primary'],
        ] as const
      ).map(([label, value, display, color]) => (
        <div className="mb-2" key={label}>
          <div className="mb-1 flex justify-between gap-2 text-sm">
            <span>{label}</span>
            <span className="font-mono">{display}</span>
          </div>
          <div className="h-2 overflow-hidden rounded bg-secondary" aria-hidden>
            <div
              className={`h-full rounded ${color}`}
              style={{ width: `${value * 100}%` }}
            />
          </div>
        </div>
      ))}
    </figure>
  );
}
