# Harmony and rhythm features

## Harmony baseline

Harmonic analysis aggregates pitch-class evidence in configurable beat windows, scores major, minor, diminished, augmented, suspended, and power-chord templates, and collapses identical adjacent estimates. Each chord retains its absolute root/quality, observed pitch-class set, confidence, timing, and duration in beats.

Roots are normalized relative to a supplied or estimated tonic to produce functional Roman-numeral sequences. Chord bigrams/trigrams, transition counts, harmonic rhythm, plagal/authentic cadence candidates, and conservative non-global dominant-to-tonic candidates are derived from that sequence. Functional normalization is transposition invariant under controlled key changes; chord labels preserve absolute identity.

This remains a template baseline. Non-chord tones, inversions, extended chords, ambiguous key estimates, and rapid modulations can reduce accuracy. Candidates are evidence for later evaluation, not ground-truth annotations.

## Rhythm baseline

Rhythmic extraction operates primarily in ticks and beats so tempo changes do not distort structural comparisons. It emits deduplicated onsets, beat-relative positions, inter-onset intervals, durations, median-normalized sequences, a meter-aware binary onset grid, quantized rhythm tokens/n-grams, distribution summaries, note density, and a bounded off-beat syncopation proxy.

The syncopation proxy measures distance from quarter-note beats; it does not model metrical hierarchy, ties, accents, or established musicological syncopation definitions. It is named and documented as a proxy so later experiments can replace it without overstating the baseline.

