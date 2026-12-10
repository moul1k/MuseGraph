# Deployment

## GitHub Pages

The Pages workflow exports the Next.js app under `/MuseGraph/` and deploys
the static build on pushes to `main`. In the repository's Pages settings,
select GitHub Actions as the source.

Without a configured API, the site runs a browser-only agent over a committed
snapshot computed by the Python retrievers from eight synthetic MIDI files.
Regenerate that snapshot with `uv run python scripts/export_frontend_demo.py`.
The offline agent runs on precomputed first-phrase matches and supports a
subset of live commands. Whole-track similarity weights work in both modes.

For the live research catalog, deploy FastAPI on an HTTPS-capable service with
the DuckDB catalog available to the process. Set the repository variable
`MUSEGRAPH_API_URL` to the public API origin and add the Pages origin to the
API's `MUSEGRAPH_CORS_ORIGINS`. Redeploy Pages after changing the variable.

For local frontend development, set `NEXT_PUBLIC_MUSEGRAPH_API_URL` in
`frontend/.env.local` (see `frontend/.env.example`), start FastAPI, then run
`pnpm dev` from `frontend/`. Keep credentials on the server.
