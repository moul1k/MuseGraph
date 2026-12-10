# Local data

Datasets and generated artifacts are intentionally excluded from Git. Keep downloaded MIDI, metadata, interactions, Parquet files, DuckDB databases, embeddings, and indexes under this directory or in externally configured storage.

Acquisition scripts added in later phases must document source, license or terms, checksum/version information, and deterministic transformation steps. Never commit credentials, private dataset URLs, copyrighted MIDI, or large raw files. Tests should generate tiny synthetic MIDI fixtures whenever possible.

`musegraph midi process` writes normalized tables under `data/processed/midi` by default: one row per successfully parsed file in `tracks.parquet`, one row per note in `notes.parquet`, separate tempo and time-signature event tables, and auditable parse-error and warning tables. Re-running the command replaces tables with the current deterministic batch result.
