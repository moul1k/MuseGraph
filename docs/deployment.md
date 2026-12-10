# Deployment

## GitHub Pages

The Pages workflow exports the Next.js app under `/MuseGraph/` and deploys
the static build on pushes to `main`. In the repository's Pages settings,
select GitHub Actions as the source.

The public site searches all 3,867 tracks in the merged POP909 and Lakh Clean
research catalog. It downloads title and artist metadata on load and fetches
each similarity index when first used. Passage search matches the seed's opening
phrase against up to 32 sampled passages per track using overlap between hashed
fingerprints. Results show beat ranges and facet scores. Whole-track ranking
uses weighted cosine on quantized features. The public command set includes
melody, harmony, rhythm, harmony contrast, artist exclusions, and result
follow-ups. The static files contain metadata, beat ranges, and derived features.

Regenerate the snapshot after building the mixed catalog described in the
[corpus report](real-corpus-evaluation.md):

```sh
uv run python scripts/export_public_catalog.py data/processed/pop909-plus-lakh.duckdb
```

The public data uses the [POP909 dataset](https://github.com/music-x-lab/POP909-Dataset)
and the [Lakh MIDI Dataset](https://colinraffel.com/projects/lmd/)
by Colin Raffel ([thesis citation](https://colinraffel.com/publications/thesis.pdf)).
The exact-alignment benchmark in the corpus report evaluates the Python API,
whose full passage index and scoring differ from the public snapshot.

## Exact API on the same computer

With the merged catalog built, run this from the repository root in PowerShell:

```powershell
$env:MUSEGRAPH_CATALOG_PATH = 'data/processed/pop909-plus-lakh.duckdb'
$env:MUSEGRAPH_CORS_ORIGINS = 'https://moul1k.github.io,http://127.0.0.1:3000,http://localhost:3000'
uv run musegraph api serve --host 127.0.0.1 --port 8000
```

Open the [public demo](https://moul1k.github.io/MuseGraph/) on that computer and
select **Connect local API**. Allow loopback access if your browser prompts.
The API serves the full DuckDB index and returns aligned note evidence and beat
ranges. Keep the API running while using the connection. If the browser blocks
loopback connections, use the local frontend setup below.

## Hosted exact API

For exact matching from any device, deploy FastAPI on an HTTPS-capable service
with the DuckDB catalog available to the process. Set the repository variable
`MUSEGRAPH_API_URL` to the public API origin and add the Pages origin to the
API's `MUSEGRAPH_CORS_ORIGINS`. Redeploy Pages after changing the variable.

For local frontend development, set `NEXT_PUBLIC_MUSEGRAPH_API_URL` in
`frontend/.env.local` (see `frontend/.env.example`), start FastAPI, then run
`pnpm dev` from `frontend/`. Keep credentials on the server.
