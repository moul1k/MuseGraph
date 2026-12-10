# Multi-turn discovery replay

MuseGraph replays fixed conversations against the merged catalog of 3,867
POP909 and Lakh Clean tracks. All policies share the DuckDB catalog, passage
alignment, musical scores, and evidence types.

| Policy | Conversations passed | Turns passed | Constraint-violation turns | Turn p95 | Model tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Command grammar | 11/18 | 21/33 | 0 | 0.964 s | 0 |
| Grammar with model fallback, one retrieval | 18/18 | 33/33 | 0 | 1.927 s | 5,260 |
| Grammar with model fallback and bounded retry | 18/18 | 33/33 | 0 | 2.332 s | 5,260 |

The fallback expanded coverage for paraphrases, explicit constraint retention,
title lookup, and paraphrased beat ranges. An early model-only comparison
passed 8/18 conversations because it also misread supported commands such as
numbered pivots and releasing harmony contrast. Keeping the command grammar
for those turns preserved the behavior of the baseline. Catalog resolution and
checks for explicit harmony instructions recovered additional failures in the
development suite.

The retry did not trigger at the default shortlist size. A separate two-turn
stress replay limited the initial shortlist to 16 windows for every policy.
On a query requiring different chords and a different artist, the hybrid
without retry returned seven qualifying matches. One expansion recovered ten
and preserved both constraints. The two hybrids consumed 446 model tokens
each in this stress test. The grammar did not parse the initial paraphrase.

These are development regression scenarios used to refine the planner. They
measure specified actions, returned constraints, result reference grounding,
and basic consistency of alignment fields. Empty responses can pass the
returned-constraint check and still fail the scenario. The suite has no
independent judgments of cross-work relevance or listener preference. Turn
latency includes parsing, model calls and retrieval on one Windows CPU host,
with each policy replayed sequentially. The p95 difference between hybrids
in the main suite reflects run-to-run timing variation because retry never ran.

## Reproduce

Build the merged catalog using the [corpus instructions](real-corpus-evaluation.md)
and start the local model described in [agent setup](agents.md). The measured
model was Qwen3-0.6B Q8_0, revision `23749fefcc72300e3a2ad315e1317431b06b590a`
with llama.cpp `b12977`, temperature 0, and local CPU inference.

```powershell
$env:MUSEGRAPH_PLANNER_URL = 'http://127.0.0.1:8081/v1'
$env:MUSEGRAPH_PLANNER_MODEL = 'qwen3-0.6b'
uv run musegraph evaluate discovery data/processed/pop909-plus-lakh.duckdb configs/discovery-replay.json --output data/processed/discovery-replay.json
uv run musegraph evaluate discovery data/processed/pop909-plus-lakh.duckdb configs/discovery-replay-stress.json --output data/processed/discovery-replay-stress.json
```

The optional output records each turn's verdict, failed assertions, tool
steps, retrieval count, and latency. Aggregate counts by category use
`[conversations passed, conversations attempted]`. The replay manifests are
versioned and contain no MIDI files.
