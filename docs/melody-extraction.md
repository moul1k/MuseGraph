# Melody extraction

Phase 2 implements an interpretable baseline rather than assuming MIDI track 0 contains melody. Non-percussion tracks with enough complete notes are scored using five factors: monophony ratio, pitch register, proximity to a target note density, saturating note count, and a broad General MIDI instrument prior. Scores and their components are retained in every result for audit and evaluation.

The chosen track is reduced to a monophonic highest-pitch skyline. At simultaneous onsets the highest pitch wins. When a higher note begins during a lower selected note, the lower note is truncated; a lower note beginning beneath a sounding higher note is omitted. This is deterministic but intentionally remains a baseline—sustained-voice recovery and learned melody separation require controlled evaluation before adoption.

## Representations

`musegraph melody extract FILE` returns:

- absolute MIDI pitches
- adjacent semitone intervals
- pitch classes
- pitches relative to the first selected note
- up/down/repeat contour
- durations and inter-onset intervals in seconds
- duration and inter-onset sequences normalized by their positive median

Intervals, relative pitches, contour, and rhythmic normalization are transposition invariant. Pitch classes deliberately are not invariant because they retain tonal identity.

## Assumptions and limitations

Track-level scoring works best when sources separate accompaniment and lead parts. A mixed orchestration track requires the skyline heuristic, which may discard inner-voice melodic material. General MIDI program priors are soft and broad; they never hard-code a track as melody. Phase 2 tests controlled transposition equivalence, polyphony reduction, candidate selection, invalid configuration, and insufficient-note failure.
