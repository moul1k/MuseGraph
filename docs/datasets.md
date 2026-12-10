# Datasets

MuseGraph's real-corpus evaluation uses the official POP909 MIDI release and a
separate deterministic sample of Lakh Clean. See
[real-corpus evaluation](real-corpus-evaluation.md) for the snapshots, preparation
commands, and benchmark design. Raw downloads and derived catalogs live under
the ignored `data/` directory.

Initial research will investigate the Lakh MIDI Dataset and its Million Song Dataset matches, followed by Taste Profile implicit interactions. POP909 may support controlled symbolic evaluation. Each adopted source requires a license/terms review, versioned acquisition instructions, integrity checks, and an auditable catalog-matching policy before use.

Raw datasets and the full DuckDB indexes stay under `data/`. The public site
ships a [compact catalog](deployment.md) with track metadata, beat ranges,
hashed fingerprints, and quantized similarity features.

