# MuseGraph

MuseGraph is a research-oriented, structure-aware music discovery and recommendation platform investigating whether symbolic musical representations of melody, harmony, and rhythm can improve controllable, cold-start, and cross-genre recommendation.

The project studies where symbolic music signals add value beyond conventional metadata and behavioral representations. The longer-term architecture includes symbolic MIDI representation learning, vector retrieval, collaborative recommendation, hybrid ranking, agentic natural-language search, and a web application. Phase 0 deliberately implements only the engineering foundation.

## Research questions

The primary question is whether symbolic representations capture melodic and harmonic relationships missed by collaborative and conventional audio approaches, especially for unseen tracks and cross-genre discovery. Secondary work will compare dimension-specific melody and harmony representations with a single global embedding.

## Planned architecture

```text
MIDI + metadata + interactions
            |
     reproducible pipelines
            |
 melody / harmony / rhythm representations
            |
 symbolic + collaborative retrieval
            |
     hybrid ranker and explanations
            |
        FastAPI + Next.js
            |
  bounded natural-language orchestration (later)
```

The ML system—not an LLM—will retrieve and rank music. Any future language-model layer will translate intent, orchestrate typed tools, or express explanations grounded in computed evidence.

## Development setup

Requirements: Python 3.12, [`uv`](https://docs.astral.sh/uv/), and GNU Make (optional).

```bash
uv sync --all-groups
uv run musegraph --help
uv run musegraph version
uv run musegraph midi inspect path/to/file.mid
uv run musegraph midi validate path/to/directory
uv run musegraph midi process path/to/directory --output data/processed/midi
uv run musegraph melody extract path/to/file.mid
uv run musegraph harmony analyze path/to/file.mid
uv run musegraph rhythm extract path/to/file.mid
uv run musegraph similar melody path/to/query.mid path/to/candidates --top-k 10
uv run musegraph similar harmony path/to/query.mid path/to/candidates --top-k 10
uv run musegraph similar rhythm path/to/query.mid path/to/candidates --top-k 10
uv run pytest
```

With Make:

```bash
make install
make check
```

Copy `.env.example` to `.env` for local overrides. Configuration uses the `MUSEGRAPH_` prefix; secrets and local data must never be committed.

## Repository map

- `src/musegraph/`: production Python packages and CLI
- `configs/`: versioned pipeline and experiment configuration
- `tests/`: deterministic unit, integration, and fixture-based tests
- `docs/`: architecture, research methodology, operations, and ADRs
- `data/`: local-data policy and acquisition guidance (not datasets)
- `notebooks/`: exploration only; reusable logic belongs under `src/`
- `frontend/`: Next.js discovery interface

## Current status

MuseGraph provides symbolic feature extraction, whole-track retrieval and
passage search through a DuckDB catalog and FastAPI. The [public demo](https://moul1k.github.io/MuseGraph/)
supports stateful passage search and weighted track ranking across 3,867
POP909 and Lakh Clean tracks using a compact browser index.
See [passage discovery](docs/passage-discovery.md) for setup and evaluation.
The [discovery replay](docs/discovery-replay.md) compares the command grammar
with a local language model and tests multi-turn constraint retention.
The [portfolio demo](https://moul1k.github.io/MuseGraph/portfolio/) replays a
recorded search and presents the [held-out results](docs/heldout-evaluation.md).
The [blind listening pilot](https://moul1k.github.io/MuseGraph/study/) compares
the two rankers on real piano MIDI with [exportable ballots](docs/listener-study.md).
The [real-corpus benchmark](docs/real-corpus-evaluation.md) documents the
POP909 catalog, the Lakh Clean scale sample, and how to reproduce the comparison.

## Roadmap

The next research milestone is a labeled passage benchmark with work-grouped
splits and a frozen symbolic-encoder comparison.

See [architecture](docs/architecture.md), [MIDI ingestion](docs/midi-ingestion.md), [melody extraction](docs/melody-extraction.md), [harmony and rhythm](docs/harmony-and-rhythm.md), [handcrafted similarity](docs/handcrafted-similarity.md), [methodology](docs/methodology.md), and [dataset policy](docs/datasets.md) for the current design boundaries.
