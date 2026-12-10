# Architecture

MuseGraph uses a modular monolith while the research surface is evolving. Production logic lives under `src/musegraph`; command-line workflows provide reproducibility; typed configuration separates behavior from code; and services may later expose stable capabilities through FastAPI.

The intended offline path is data ingestion → validated symbolic events → dimension-specific features/embeddings → versioned indexes and experiments. The intended online path is catalog lookup → precomputed representations → retrieval → reranking → grounded evidence. Expensive encoders do not belong in the normal request path.

Package boundaries are documented in their module docstrings. No distributed services are justified in Phase 0. See `docs/adr/0001-use-a-modular-monolith.md`.

Phase 1 persists normalized MIDI entities in separate Parquet tables. Track metadata, note events, tempo changes, time signatures, warnings, and errors can therefore be queried without decoding nested song blobs. Content-hash identifiers connect those tables and preserve provenance.
