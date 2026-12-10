# Passage discovery

Build a separate catalog for the demo to preserve any existing catalog:

```powershell
# Generate synthetic MIDI under data/demo_midi if needed
uv run python scripts/build_demo_catalog.py --output data/processed/passage-demo.duckdb
$env:MUSEGRAPH_CATALOG_PATH = "data/processed/passage-demo.duckdb"
uv run musegraph api serve
```

With the frontend running on localhost, search for **Ascending Arc** and use
**Find a matching passage**. Try “same melody” and then “why result 1?”.
The synthetic demo tracks share an artist, so artist exclusions can remove all
candidates in that catalog. For a catalog built with an earlier version, rebuild
from the same source directory to get its passage index.

## Retrieval

`POST /passages/search` accepts a track ID, an optional half-open range
`{"start": 0, "end": 8}` under `beats`, a focus, a different-harmony flag,
excluded artists, and a result count. Beat coordinates are quarter-note units
from the beginning of the MIDI. The default seed uses up to the first eight
melody notes. Explicit ranges support 4 to 32 melody notes.

The catalog indexes overlapping windows of 4, 8, 16 and 32 notes. The
shortlist ranks their interval, chord or quantized onset n-gram overlap,
depending on the requested focus. Reranking returns the strongest window per
track. Melody focus uses local interval alignment and shows the localized
span. Harmony uses estimated Roman-numeral sequence agreement. Rhythm
compares inter-onset distances in beat units. Different harmony requires
estimated chord evidence and a sequence similarity of at most 0.5.

This baseline uses a single extracted lead line and an exact scan of the
window tokens before reranking a bounded shortlist. Measure scan cost and
shortlist recall before indexing a full corpus. Section names and
meter-dependent bar numbers are outside the current coordinate system.

## Benchmark

Run `uv run musegraph evaluate passages CATALOG MANIFEST.json` with frozen
track IDs and annotated beat ranges:

```json
{
  "name": "phrase-localization",
  "k": 10,
  "cases": [{
    "track_id": "query-track-id",
    "beats": {"start": 0, "end": 8},
    "matches": [
      {"track_id": "relevant-track-id", "beats": {"start": 32, "end": 40}}
    ]
  }]
}
```

The comparison reports macro recall, mean reciprocal rank and p95 latency
for the whole-track hashed-cosine baseline and passage search. Passage search
also reports recall with a minimum beat-span IoU of 0.5. The automated
fixture checks an embedded transposed phrase, a second transposition, an
unrelated candidate, content deduplication and multi-turn constraint retention.
These generated examples are correctness checks. The
[real-corpus protocol](real-corpus-evaluation.md) adds same-work labels from
POP909 and a larger candidate pool sampled from Lakh Clean.
