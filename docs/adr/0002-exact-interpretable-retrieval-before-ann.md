# 0002: Establish exact interpretable retrieval before ANN

- Status: accepted
- Date: 2026-09-01

## Context

MuseGraph needs evidence that symbolic representations are useful before introducing learned embeddings and approximate nearest-neighbor infrastructure. Early controlled corpora are small, and approximate search would confound representation quality with index recall.

## Decision

Implement deterministic exact retrieval with dimension-specific, inspectable similarity components. Defer FAISS until embedding interfaces, evaluation sets, and scale benchmarks exist.

## Consequences

Baseline failures can be diagnosed component by component, and controlled tests have no ANN approximation error. Query cost is linear in corpus size, so this implementation is not the final large-catalog serving path.

