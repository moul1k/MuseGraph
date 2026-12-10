# Agent boundaries

The passage discovery API uses the command grammar by default. When a model
endpoint is configured, the API routes supported commands through the grammar
and sends other requests to a schema-constrained language model.
It keeps the active query, artist exclusions and previous ordered results in a
bounded, process-local session. Sessions expire on eviction or API restart.
Run the prototype with a single API worker for consistent session behavior.

Each turn resolves numbered references against the previous list and commits
state after executing a valid plan. The model can request a catalog title lookup,
select a musical facet, propose a beat range, set artist and harmony constraints,
or ask for an explanation. Python resolves identifiers, scores passages, checks
constraints, and formats the evidence. The model-backed path can expand the
shortlist once when fewer than 10 qualified matches are returned. Clarifications
preserve the previous state.

The planner uses a deterministic grammar. Typical prompts include:

- “Same melody but different harmony”
- “Beats 0-8”
- “Keep that constraint, exclude the first artist, and explain result 2”
- “More like result 2”
- “Allow similar harmony”

## Local model and replay

Serve a model with an OpenAI-compatible Chat Completions endpoint that accepts
JSON Schema response formats. The milestone used [llama.cpp b12977](https://github.com/ggml-org/llama.cpp/releases/tag/b12977)
and [Qwen3-0.6B Q8_0](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/tree/23749fefcc72300e3a2ad315e1317431b06b590a).
An example launch with the downloaded model is:

```powershell
llama-server --model Qwen3-0.6B-Q8_0.gguf --alias qwen3-0.6b --host 127.0.0.1 --port 8081 -c 2048 -t 6 -ngl 0 -np 1 --reasoning off
$env:MUSEGRAPH_PLANNER_URL = 'http://127.0.0.1:8081/v1'
$env:MUSEGRAPH_PLANNER_MODEL = 'qwen3-0.6b'
$env:MUSEGRAPH_CATALOG_PATH = 'data/processed/pop909-plus-lakh.duckdb'
uv run musegraph api serve --host 127.0.0.1 --port 8000
```

If the endpoint requires a key, set `MUSEGRAPH_PLANNER_API_KEY` in the API or
replay process. The browser does not receive it. The model receives the current
message, whether a seed is selected, and the count of prior results. Track and
passage resolution happen inside MuseGraph.

In the exact frontend, try “Find a song with that tune, different chords, and a
different artist”, followed by “More like result 2” and “Why result 1?”. Expand
**How it searched** to inspect the operations used for each reply.

See the [discovery replay report](discovery-replay.md) for the experiment and
reproduction commands.

