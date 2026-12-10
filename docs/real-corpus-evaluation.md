# Real-corpus evaluation

## Sources

- POP909 release at commit `d83e6edba6872a704f5d3b8b32f5cb540088dae6`.
  [Official repository](https://github.com/music-x-lab/POP909-Dataset) ·
  [Dataset paper](https://arxiv.org/abs/2008.07142)
- Lakh Clean mirror at commit `d8f63a9e15551e038e09117c0a263214ea6cf8d1`.
  [Lakh source and attribution](https://colinraffel.com/projects/lmd/) ·
  [Mirror](https://github.com/ryohey/lakh-midi/tree/d8f63a9e15551e038e09117c0a263214ea6cf8d1)

Both scripts verify the archive SHA-256. POP909 uses the publisher's song IDs
and title/artist metadata, with the original Unicode names. The Lakh sample
uses stable path-hash ordering and retains the mirror's filename metadata.
Archive files and catalogs stay local. Review composition and arrangement
rights before making the source files or playable excerpts public.

## Reproduce

```powershell
New-Item -ItemType Directory -Force data/raw/pop909, data/raw/lakh-clean
curl.exe --fail --location --output data/raw/pop909/POP909-d83e6ed.zip https://raw.githubusercontent.com/music-x-lab/POP909-Dataset/d83e6edba6872a704f5d3b8b32f5cb540088dae6/POP909.zip
curl.exe --fail --location --output data/raw/lakh-clean/lakh-clean-d8f63a9.zip https://codeload.github.com/ryohey/lakh-midi/zip/d8f63a9e15551e038e09117c0a263214ea6cf8d1
uv run python scripts/build_pop909_catalog.py data/raw/pop909/POP909-d83e6ed.zip --workers 8
uv run python scripts/build_lakh_sample.py data/raw/lakh-clean/lakh-clean-d8f63a9.zip --workers 4
uv run python scripts/benchmark_pop909.py data/processed/pop909.duckdb data/raw/pop909/midi --run
uv run python scripts/merge_corpus_catalogs.py data/processed/pop909.duckdb data/processed/lakh-clean-sample.duckdb data/processed/pop909-plus-lakh.duckdb
uv run musegraph evaluate passages data/processed/pop909-plus-lakh.duckdb data/processed/pop909-benchmark/manifest.json --output data/processed/pop909-benchmark/mixed-results.json
```

To use the real library in the existing API and frontend, set
`MUSEGRAPH_CATALOG_PATH=data/processed/pop909-plus-lakh.duckdb` and start
`uv run musegraph api serve`. The [public demo](https://moul1k.github.io/MuseGraph/)
searches the same tracks with sampled MIDI fingerprints. Its passage scores
are separate from the exact-alignment results below.

## Protocol

The extraction audit compares the heuristic's selected track with the
publisher's `MELODY` track on canonical recordings and alternates separately.
Alternate files without a unique named melody are counted and omitted from
the label-generation step. The indexed features use automatic extraction.

Each query contains eight named-melody notes from a canonical arrangement.
Reference tracks are distinct files with the same publisher song ID and at
least one exact seven-interval occurrence on their named melody. This gives
transposition-invariant reference spans in each recording's own beat units.
The protocol prefers the center of each half of the melody and requires
three distinct intervals to avoid trivially repetitive fragments. It audits
candidate query ranges that cannot be sent to the current API because of
its note-count limits.

The manifest samples up to 100 works in deterministic hash order, with up
to one early and one late query per work. Compare whole-track melodic cosine
and passage retrieval on the identical manifest and pool. Report Recall@10,
MRR@10, p95 query latency, localized recall at beat IoU ≥ 0.5, early/late
slices, and a paired bootstrap interval over query recordings.

## Corpus and label audit

| Pool | Input MIDI | Unique indexed tracks | Duplicates | Unusable | Passage windows |
| --- | ---: | ---: | ---: | ---: | ---: |
| POP909 | 2,898 | 2,873 | 24 | 1 | 1,698,287 |
| Lakh Clean sample | 1,000 | 994 | 0 | 6 | 775,573 |
| Combined | 3,898 | 3,867 | 24 | 7 | 2,473,860 |

All 909 canonical POP909 arrangements indexed. The 24 byte-identical files
were alternates within the same publisher work. One alternate had
insufficient pitched notes. The Lakh sample included malformed key signatures,
invalid or truncated MIDI, and an oversized event. All indexed tracks had
passage features.

The extractor matched the named lead in 868/909 canonical arrangements
(95.5%) and 1,822/1,941 alternates with unique melody names (93.9%).
Twenty-three indexed alternates lacked a unique melody label. For weak-label
generation, 71 canonical recordings and 174 alternates with named melody were
excluded for insufficient notes or simultaneous onsets. Ordinary overlaps
between note tails were allowed. There were 836 works with usable canonical
and alternate reference tracks.

The frozen manifest contains 199 queries from 100 works (99 early and 100
late), 419 distinct query–reference recording pairs and 1,472 labeled
spans. Manifest SHA-256:
`bb60eba4944e0485b7fc1d426e81e97122b8b55feede1026651e77609d47a031`.

The build used 8 POP909 and 4 Lakh analysis workers concurrently on a
Windows host with 16 logical processors. Elapsed preparation-and-indexing
times were 145 and 146 seconds, respectively. These are local run times.

## Results

| Candidate pool | Whole-track recall@10 | Passage recall@10 | Localized recall@10 | Whole-track MRR@10 | Passage MRR@10 | Whole-track / passage p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| POP909 (2,873 tracks) | 95.7% | 81.8% | 80.0% | 0.961 | 0.725 | 1.10 s / 1.12 s |
| POP909 + Lakh Clean (3,867 tracks) | 95.7% | 78.6% | 77.3% | 0.961 | 0.690 | 0.97 s / 1.64 s |

Whole-track cosine recovered more of the labeled same-work alternates.
The paired passage-minus-whole-track recall change was −13.9 percentage
points (95% work-bootstrap interval −19.0 to −9.3) on POP909 and −17.2
points (−22.4 to −12.2) on the mixed pool. The extra distractors reduced
passage recall by 3.2 points and increased measured passage p95 by 0.52 s.
These are timings from one sequential Windows run and include the
repository's connection and query handling.

Passage recall was 80.6% early and 82.9% late on POP909, and 77.7% early
and 79.4% late on the mixed pool. Localized recall requires both recovering
the relevant track and overlapping a labeled span at beat IoU ≥ 0.5.
The small gap between passage recall and localized recall suggests that
getting candidates into the returned list is a larger issue on this
protocol than finding the correct span once the track appears.

## Interpretation

These are weak same-work labels filtered for exact interval agreement.
They support a controlled alternate-arrangement comparison. Cross-work
discovery and relevance under harmony or rhythm constraints require separate
judgments. The mixed catalog increases candidate count using Lakh Clean;
unlabeled versions of benchmark works may exist among the distractors.
Future training experiments should split by composition or deduplication
group before fitting and reserve the final evaluation groups from tuning.
