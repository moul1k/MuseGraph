# MuseGraph | conversational search by musical structure

[Play the three-turn demo](https://moul1k.github.io/MuseGraph/portfolio/)

Listeners can describe a musical relationship such as “keep this tune, change
the chords, and find another artist.” MuseGraph translates that request into
catalog operations and shows the passage behind each match. It works over
3,867 real MIDI tracks from POP909 and Lakh Clean.

## Design

The original command grammar handles familiar requests and numbered references.
A local Qwen3 planner handles free-form requests and returns a typed plan.
The backend resolves catalog entities, uses the previous result list to resolve
follow-ups, applies hard constraints, and returns alignment evidence. An optional
retry widens the candidate shortlist once. Musical scores come from deterministic
retrieval, including Smith–Waterman alignment over signed pitch intervals.

## What the held-out comparisons showed

| Question | Baseline | MuseGraph |
| --- | ---: | ---: |
| Cross-song structural nDCG@10 across 40 queries | 0.072 whole-track cosine | 0.593 passage alignment |
| Cross-song structural recall@10 | 5.6% | 47.4% |
| Dialogues completed on eight new seeds | 4/8 command grammar | 8/8 hybrid agent |
| Follow-ups that kept a requested artist exclusion | 8/12 | 12/12 |
| Dialogue turn p95 on a local CPU | 0.90 s | 2.01 s |

Both dialogue policies passed all four direct-command conversations. The
hybrid also passed all four paraphrase-led conversations. The recurring failure
was getting the initial instruction into state. Once both policies had a valid
direct-command state, the suite showed equal performance on that slice. Retry
never ran in the held-out conversations, so the observed dialogue gain came
from intent handling and stateful execution.

An early model-only prototype had regressed simple numbered pivots and commands
that release a constraint. That finding drove the routing design. The agent
now uses the grammar for supported commands, and replay tests cover both
routes. The trace viewer exposes which route ran and which evidence was read.

## Product decision

Use passage search for requests about a phrase and whole-track scoring for
track-level similarity. The earlier same-work benchmark favored whole-track
retrieval. The cross-work study favors passage alignment on the tested
structural task. Both results inform routing.

The cross-song labels come from independently named melody tracks and measure
shared interval patterns. They are useful as a structural proxy. Perceived
similarity, playlist usefulness, and listener preference require human judgments.
Eight authored dialogues also give limited coverage of natural requests. The
next decision would use blinded listener judgments on pooled recommendations.

### Demo walkthrough

1. **Search** from “I Believe” for the tune with different chords and a different artist.
2. **Refine** using result two as the seed. The two constraints carry forward.
3. **Explain** the next top match. The recorded run shows six matched intervals,
   a one-semitone transposition, and 44% estimated chord-sequence similarity.
4. Move the **Candidate transposition** slider to see why the same interval
   pattern survives a change in key.

[Evaluation protocol and reproduction](heldout-evaluation.md) ·
[Earlier development replay](discovery-replay.md)
