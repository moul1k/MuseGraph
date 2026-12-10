"""Regression checks for POP909 metadata and phrase labels."""

from collections import Counter
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

from musegraph.data.pop909 import _metadata, prepare_pop909
from musegraph.evaluation.passage_benchmark import LabeledMatch
from musegraph.evaluation.pop909 import _case, _NamedMelody
from musegraph.midi.models import NoteEvent
from musegraph.retrieval.passages import BeatRange


def test_publisher_metadata_retains_non_latin_identity() -> None:
    workbook = BytesIO()
    with ZipFile(workbook, "w") as archive:
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            """<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
            <sheetData><row/><row>
            <c r="C2"><is><t>周杰倫</t></is></c>
            <c r="A2"><is><t>001</t></is></c>
            <c r="B2"><is><t>晴天</t></is></c>
            </row></sheetData></worksheet>""",
        )
    assert _metadata(workbook.getvalue()) == {"001": ("晴天", "周杰倫")}


def test_wrong_archive_is_rejected_before_writing(tmp_path: Path) -> None:
    archive = tmp_path / "other.zip"
    archive.write_bytes(b"wrong contents")
    destination = tmp_path / "midi"
    with pytest.raises(ValueError, match="SHA-256"):
        prepare_pop909(archive, destination)
    assert not destination.exists()


def test_transposed_reference_spans_are_labeled_in_their_own_coordinates() -> None:
    pitches = [60, 62, 66, 65, 62, 61, 64, 68]

    def melody(track_id: str, shift: int, start: int) -> _NamedMelody:
        notes = tuple(
            NoteEvent(
                pitch=pitch + shift,
                onset=float(beat),
                offset=float(beat + 1),
                duration=1,
                onset_tick=beat * 480,
                offset_tick=(beat + 1) * 480,
                velocity=80,
                instrument=0,
                channel=0,
                is_percussion=False,
                source_track=1,
            )
            for beat, pitch in enumerate(pitches, start=start)
        )
        return _NamedMelody(track_id, notes, 480, tuple(float(b) for b in range(start, start + 8)))

    seed, variant = melody("seed", 0, 1), melody("variant", 7, 32)
    token, span = variant.phrases()[0]
    match = LabeledMatch(track_id="variant", beats=span)
    result = _case(
        seed,
        seed.phrases(),
        {token: [match]},
        0,
        1,
        Counter(),
        set(),
        "early",
    )
    assert result is not None
    assert result.beats == BeatRange(start=1, end=9)
    assert result.matches == (LabeledMatch(track_id="variant", beats=BeatRange(start=32, end=40)),)
