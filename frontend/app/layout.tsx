import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'MuseGraph — Structure-aware music discovery',
  description:
    'Explore symbolic melodic, harmonic, and rhythmic similarity across a large MIDI catalog.',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="antialiased">{children}</body>
    </html>
  );
}
