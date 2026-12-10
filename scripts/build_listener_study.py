"""Build a blinded set of paired piano excerpts from pinned public-domain MIDI."""

import json
import re
import sys
import wave
from array import array
from hashlib import sha256
from math import exp, pi, sin
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import typer

from musegraph.catalog.builder import build_catalog
from musegraph.catalog.passages import PassageQuery, PassageRepository, decode_passage_track
from musegraph.retrieval.passages import BeatRange, PassageTrack, compare_passages

STUDY = "mutopia-melody-v1"
TRIAL_COUNT = 12
NOTES = 8
RATE = 16000


def _write_audio(path: Path, track: PassageTrack, start: int) -> None:
    """Render each excerpt in 3.5 seconds with the same voice and peak level."""
    end = start + NOTES
    onsets = track.onsets[start:end]
    offsets = track.offsets[start:end]
    pace = 3.1 / max(onsets[-1] - onsets[0], 0.1)
    samples = [0.0] * int(3.5 * RATE)
    for pitch, onset, offset in zip(track.pitches[start:end], onsets, offsets, strict=True):
        first = round((onset - onsets[0]) * pace * RATE)
        length = min(len(samples) - first, round(min(0.37, (offset - onset) * pace) * RATE))
        phase = 2 * pi * 440 * 2 ** ((pitch - 69) / 12) / RATE
        for i in range(length):
            envelope = min(i / 100, (length - i) / 240, 1) * exp(-4 * i / RATE)
            samples[first + i] += envelope * (sin(phase * i) + 0.2 * sin(2 * phase * i))
    peak = max(abs(value) for value in samples)
    if peak == 0:
        raise ValueError("Rendered an empty clip.")
    output = array("h", (round(17000 * value / peak) for value in samples))
    if sys.byteorder != "little":
        output.byteswap()
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        wav.writeframes(output.tobytes())


def _locate(seed: PassageTrack, seed_start: int, candidate: PassageTrack) -> int:
    return max(
        range(len(candidate.pitches) - NOTES + 1),
        key=lambda start: compare_passages(
            seed, candidate, (seed_start, seed_start + NOTES), (start, start + NOTES)
        )[0],
    )


def _export_trials(
    catalog: Path, sources: dict[str, dict[str, str]], audio: Path
) -> list[dict[str, object]]:
    repo = PassageRepository(catalog)
    with duckdb.connect(str(catalog), read_only=True) as connection:
        rows = connection.execute("""
            SELECT track_id, source_path, features FROM tracks JOIN passage_tracks USING (track_id)
            ORDER BY track_id
        """).fetchall()
    tracks = {track_id: decode_passage_track(features) for track_id, _, features in rows}
    source_ids = {track_id: Path(path).stem for track_id, path, _ in rows}
    pool = {track_id for track_id, track in tracks.items() if len(track.pitches) >= NOTES}
    trials: list[dict[str, object]] = []
    for seed_id in sorted(pool, key=lambda key: sha256(f"{STUDY}/{key}".encode()).digest()):
        seed = tracks[seed_id]
        seed_start = len(seed.pitches) // 3
        if seed_start + NOTES >= len(seed.pitches):
            continue
        # End just after the eighth onset so the query has eight notes even if tails overlap.
        first, last = seed.onsets[seed_start], seed.onsets[seed_start + NOTES]
        if first >= last or (seed_start and seed.onsets[seed_start - 1] == first):
            continue
        if last <= seed.onsets[seed_start + NOTES - 1]:
            continue
        query = PassageQuery(track_id=seed_id, beats=BeatRange(start=first, end=last))
        whole = repo.recommend(
            [seed_id],
            melody_weight=1,
            harmony_weight=0,
            rhythm_weight=0,
            top_k=1,
            eligible_ids=pool,
        )
        passage = repo.retrieve(query, eligible_ids=pool)
        if not whole or not passage or whole[0].track.track_id == passage[0].track.track_id:
            continue
        trial_id = f"t{len(trials) + 1:02}"
        record: dict[str, object] = {"id": trial_id}
        for role, track_id in (
            ("reference", seed_id),
            ("passage", passage[0].track.track_id),
            ("whole_track", whole[0].track.track_id),
        ):
            track = tracks[track_id]
            start = seed_start if role == "reference" else _locate(seed, seed_start, track)
            clip = sha256(f"{STUDY}/{trial_id}/{track_id}".encode()).hexdigest()[:16]
            _write_audio(audio / f"{clip}.wav", track, start)
            record[role] = {"clip": clip, "source_id": source_ids[track_id], "first_note": start}
        trials.append(record)
        if len(trials) == TRIAL_COUNT:
            break
    if len(trials) != TRIAL_COUNT:
        raise ValueError("The study requires twelve distinct winner pairs.")
    if not all(source in sources for source in source_ids.values()):
        raise ValueError("Unknown MIDI source in study catalog.")
    return trials


def main(sources: Path, midi_directory: Path, public_directory: Path, key_path: Path) -> None:
    """Verify source hashes, rank all eligible works, and render anonymized clips."""
    inputs: list[dict[str, str]] = json.loads(sources.read_bytes())
    by_id = {row["id"]: row for row in inputs}
    audio = public_directory / "audio"
    audio.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=midi_directory.parent) as temporary:
        stage = Path(temporary)
        unique = stage / "midi"
        unique.mkdir()
        identities = {}
        works = set()
        for row in inputs:
            raw = (midi_directory / f"{row['id']}.mid").read_bytes()
            if sha256(raw).hexdigest() != row["sha256"]:
                raise ValueError(f"Hash mismatch for Mutopia source {row['id']}.")
            work = (row["artist"], re.sub(r"\W", "", row["opus"] or row["title"]).lower())
            if work in works:
                continue
            works.add(work)
            identities[row["id"]] = (row["title"], row["artist"])
            (unique / f"{row['id']}.mid").write_bytes(raw)
        catalog = stage / "catalog.duckdb"
        summary = build_catalog(
            unique, catalog, dataset="mutopia-public-domain", identities=identities
        )
        trials = _export_trials(catalog, by_id, audio)
    public = []
    for trial in trials:
        reference = trial["reference"]
        passage = trial["passage"]
        whole = trial["whole_track"]
        assert isinstance(reference, dict) and isinstance(passage, dict) and isinstance(whole, dict)
        public.append(
            {
                "id": trial["id"],
                "reference": reference["clip"],
                "candidates": sorted([passage["clip"], whole["clip"]]),
            }
        )
    for path, payload in (
        (public_directory / "trials.json", {"study": STUDY, "trials": public}),
        (key_path, {"study": STUDY, "indexed": summary.indexed, "trials": trials}),
    ):
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    typer.echo(f"Rendered {len(trials)} comparisons from {summary.indexed} indexed MIDI works.")


if __name__ == "__main__":
    typer.run(main)
