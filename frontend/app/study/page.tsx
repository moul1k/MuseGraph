import Link from 'next/link';

import { ListeningStudy } from './listening-study';

export const metadata = {
  title: 'Blind listening study · MuseGraph',
  description:
    'Compare two musical matches without seeing which algorithm picked them.',
};

export default function StudyPage() {
  return (
    <main className="mx-auto max-w-2xl px-5 py-8 sm:px-8 sm:py-12">
      <header className="mb-8 flex flex-wrap justify-between gap-3 border-b pb-4 text-sm">
        <Link href="/" className="font-semibold text-primary hover:underline">
          MuseGraph
        </Link>
        <Link
          href="/portfolio/"
          className="text-muted-foreground hover:text-primary"
        >
          Case study
        </Link>
      </header>
      <h1 className="text-4xl font-semibold tracking-tight">
        Blind listening study
      </h1>
      <p className="mb-6 mt-3 text-muted-foreground">
        Listen to a reference and two candidates. Which candidate sounds more
        like the reference melody?
      </p>
      <ListeningStudy />
    </main>
  );
}
