# MIDI ingestion

Phase 1 treats every MIDI file as untrusted input. `musegraph midi inspect` returns one typed JSON record; `musegraph midi validate` parses a directory without writing; and `musegraph midi process` parses each file independently and writes normalized Parquet tables. A corrupt file produces a structured error and a nonzero CLI exit code but does not prevent valid neighbors from being processed.

## Timing and notes

Events from all tracks are ordered by absolute tick. Delta ticks are converted to seconds under the tempo active for that interval. Note-on messages with zero velocity are note-offs. Notes are paired by channel and pitch; when same-pitch notes overlap, the oldest open note is closed first. Unmatched note-offs and dangling note-ons become warnings. Percussion is identified by General MIDI channel 10 (zero-based channel 9) and excluded from pitched key/range calculations.

## Artifacts

- `tracks.parquet`: file identity, parse status, duration, tempo, track/instrument summaries, pitch/velocity statistics, pitch-class histogram, and estimated key/mode
- `notes.parquet`: pitch, absolute onset/offset/duration, source ticks, velocity, program, channel, percussion flag, and source track
- `tempo_changes.parquet`: absolute tempo-event positions and BPM
- `time_signatures.parquet`: absolute meter-event positions
- `parse_errors.parquet`: file-level exception type and message
- `warnings.parquet`: nonfatal data-quality findings

File identifiers are SHA-256 hashes of source bytes, making identical input content stable across locations. Output ordering is deterministic. Parquet uses Zstandard compression and includes statistics.

## Current limitations

Key estimation uses pitch-class profile correlation and is a descriptive baseline, not authoritative musicological analysis. Instrument programs follow channel state and do not yet model bank changes. SMPTE time division is rejected because the current normalization assumes ticks per beat. Phase 2 will consume these records for melody extraction without changing the ingestion contract unnecessarily.
