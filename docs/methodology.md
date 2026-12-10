# Methodology

MuseGraph establishes interpretable handcrafted baselines before learned representations. Evaluation tasks for melody, harmony, general symbolic similarity, recommendation, cold start, cross-genre discovery, and segment retrieval remain distinct. Dataset splits must prevent interaction, artist, transformation, and near-duplicate leakage as appropriate to each task.

Every material experiment should record configuration, seed, dataset/split/feature versions, metrics, artifacts, and code revision. Negative results are first-class findings.

The current handcrafted baselines keep melody, harmony, and rhythm as separate retrieval tasks. Unit tests establish deterministic transformations and invariances but are not empirical evidence of recommendation quality. Dataset-level comparisons begin only after a catalog, query/relevance definitions, and leakage-aware splits exist.
