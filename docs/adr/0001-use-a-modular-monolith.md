# 0001: Begin with a modular monolith

- Status: accepted
- Date: 2026-09-01

## Context

MuseGraph spans data processing, ML research, retrieval, and an eventual web application, but its domain boundaries and scaling constraints have not yet been validated. Premature services would increase deployment and observability overhead without improving the initial research workflow.

## Decision

Keep Python production code in one installable `musegraph` package with explicit subpackage boundaries. Expose reproducible workflows through a CLI and add service interfaces only when a stable consumer requires them.

## Consequences

Local development, testing, and refactoring remain simple. Boundaries are conventions rather than network contracts, so they require review discipline. A later split remains possible when measured scaling or ownership needs justify it.

