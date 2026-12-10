# Handcrafted similarity baselines

Phase 5 provides exact, interpretable retrieval before neural embeddings or approximate indexes.

- Melody combines interval n-gram TF-IDF cosine similarity, contour edit similarity, interval edit similarity, interval DTW, and pitch-class histogram cosine similarity.
- Harmony combines functional Roman-numeral bigram TF-IDF, Roman-numeral edit similarity, and chord-transition cosine similarity.
- Rhythm combines rhythmic n-gram TF-IDF, onset-grid cosine similarity, normalized IOI and duration DTW, plus density/meter/syncopation descriptor similarity.

All models implement the same fit/query interface, validate nonempty corpora and positive `top_k`, return component evidence, and use deterministic score/item-ID tie breaking. Exact in-memory search is appropriate for controlled fixtures and the first small demo; no scale claim is made. FAISS remains deferred until learned embeddings and measured catalog size justify it.

The commands `musegraph similar melody`, `musegraph similar harmony`, and `musegraph similar rhythm` accept a query MIDI and candidate directory. Before the canonical catalog exists, results identify candidates by content hash and source path. Invalid candidates are returned in a `skipped` section rather than disappearing silently.

Current weights are validated Pydantic configuration mirrored in `configs/models/handcrafted_similarity.yaml`. They are starting assumptions, not tuned results. Dataset-level retrieval experiments, relevance sets, and metrics have not yet run.

