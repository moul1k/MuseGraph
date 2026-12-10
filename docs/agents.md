# Agent boundaries

The passage discovery planner handles a small set of natural-language commands.
It keeps the active query, artist exclusions and previous ordered results in a
bounded, process-local session. Sessions expire on eviction or API restart.
Run the prototype with a single API worker for consistent session behavior.

Each turn resolves numbered references against the previous list, applies
changes atomically, and runs at most one retrieval. Explanations come from the
matching spans, intervals, estimated chords and transposition returned by search.
Unsupported inputs ask for clarification while preserving the previous state.

The planner uses a deterministic grammar. Typical prompts include:

- “Same melody but different harmony”
- “Beats 0-8”
- “Keep that constraint, exclude the first artist, and explain result 2”
- “More like result 2”
- “Allow similar harmony”

An eventual language model can produce typed commands for this same retrieval
service. Compare those plans and their downstream results with this deterministic
baseline before widening the supported language.

