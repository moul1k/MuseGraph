# Held-out cross-song and constraint evaluation

Two comparisons isolate different decisions. Whole-track melodic cosine and
exact passage alignment compete on structural relevance. The command grammar,
hybrid with one retrieval, and hybrid with bounded retry compete on dialogue
behavior. The frozen agent from `65947db` was used for all dialogue runs. These
scenarios were defined before replay and the planner was held fixed afterward.

## Cross-song structural relevance

- One candidate per publisher-assigned POP909 work, using indexed canonical
  recordings with usable publisher-named `MELODY` tracks. Alternates and work IDs
  used as seeds or named targets in the discovery development manifests are
  excluded. This yields 835 works. Each query excludes its own work, leaving 834
  candidates shared by both rankers. Lakh remains in the serving catalog and
  dialogue evaluation. The ranking comparison uses POP909 because publisher
  work identities and melody part labels are available there.
- Use eight consecutive notes with at least three distinct signed intervals.
  A candidate gets grade 2 for an identical interval sequence anywhere in its
  named melody, or grade 1 for a sequence differing in one of seven positions.
  No absolute pitch or model scores are used to assign grades.
- Use deterministic hash order to select up to one phrase per query work, with
  two to twenty eligible positives. The selected 40 queries have 391 graded
  positives, including 15 exact matches. The hashed selection was frozen before
  ranking. Both rankers are evaluated at ten with `2^grade − 1` nDCG gain.
  The paired bootstrap resamples source works 2,000 times with seed 909.

| Ranker | nDCG@10 | Macro recall@10 | Queries with a hit@10 |
| --- | ---: | ---: | ---: |
| Whole-track melodic cosine | 0.072 | 5.6% | 17/40 |
| Exact passage alignment | 0.593 | 47.4% | 39/40 |

The paired mean nDCG improvement was +0.521 with a 95% work-bootstrap interval
of +0.439 to +0.601.

The label construction favors local interval agreement by design. The results
test that property for distinct source works with eligible matches. They cannot
estimate recommendation quality across all user intents or an unfiltered catalog.
The source IDs distinguish publisher works. Underlying composition relationships
or duplicate arrangements under separate IDs were not manually verified.

## Multi-turn constraint retention

Eight new seed works, four with paraphrased openings and four with supported
command openings. Thirty turns cover follow-up retrieval, pivoting, explanations,
harmony release, and clarification. Each numbered artist exclusion is resolved
from that policy's own immediately preceding ranked list. Subsequent checks
reference the original resolved artist and require both preserved state and
absence from returned results. An upstream failure remains a failure on dependent
turns even if no violating track was returned. The standard shortlist is used.

| Policy | Conversations | Turns | Exclusion checks | Returned violations | Turn p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Command grammar | 4/8 | 16/30 | 8/12 | 0 | 0.897 s |
| Hybrid, one retrieval | 8/8 | 30/30 | 12/12 | 0 | 1.877 s |
| Hybrid, bounded retry | 8/8 | 30/30 | 12/12 | 0 | 2.006 s |

Both hybrids used 1,751 model tokens with Qwen3-0.6B Q8_0 through llama.cpp on
one Windows CPU host. Retry triggered zero times. The small p95 difference
between the two hybrid runs reflects run-to-run timing variation. The prompts
are authored cases and some use the same command families from development.

## Replay

Build the [real corpus](real-corpus-evaluation.md) and start the local model
from [agent setup](agents.md). Run the checked-in manifests from the repository
root. Rebuilding the structural labels additionally requires the prepared
POP909 MIDI files.

```powershell
$env:MUSEGRAPH_PLANNER_URL = 'http://127.0.0.1:8081/v1'
uv run musegraph evaluate cross-song data/processed/pop909-plus-lakh.duckdb configs/cross-song-heldout.json --output data/processed/cross-song-results.json
uv run musegraph evaluate discovery data/processed/pop909-plus-lakh.duckdb configs/discovery-retention-heldout.json --output data/processed/retention-results.json
uv run python scripts/build_cross_song_manifest.py data/processed/pop909-plus-lakh.duckdb data/raw/pop909/midi data/processed/cross-song-regenerated.json
```
