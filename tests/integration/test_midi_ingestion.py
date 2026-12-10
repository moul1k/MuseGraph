"""Integration tests for deterministic normalized Parquet output."""

from pathlib import Path

import polars as pl

from musegraph.midi.ingestion import discover_midi_files, process_directory, validate_directory


def test_process_directory_isolates_failures_and_writes_tables(
    tmp_path: Path,
    valid_midi_path: Path,
    corrupt_midi_path: Path,
) -> None:
    output = tmp_path / "processed"

    summary = process_directory(tmp_path, output)

    assert summary.files_discovered == 2
    assert summary.files_parsed == 1
    assert summary.files_failed == 1
    assert summary.notes_emitted == 3
    assert any(issue.severity == "error" for issue in summary.issues)
    assert set(summary.artifacts) == {
        "tracks",
        "notes",
        "tempo_changes",
        "time_signatures",
        "parse_errors",
        "warnings",
    }
    assert pl.read_parquet(summary.artifacts["tracks"]).height == 1
    assert pl.read_parquet(summary.artifacts["notes"]).height == 3
    assert pl.read_parquet(summary.artifacts["parse_errors"]).height == 1
    assert valid_midi_path.exists()
    assert corrupt_midi_path.exists()


def test_discovery_is_case_insensitive_and_validation_writes_nothing(tmp_path: Path) -> None:
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "fixture.MID").write_bytes(b"invalid")
    (nested / "ignore.txt").write_text("not midi", encoding="utf-8")

    assert discover_midi_files(tmp_path) == [(nested / "fixture.MID").resolve()]
    assert discover_midi_files(tmp_path, recursive=False) == []

    summary = validate_directory(tmp_path)
    assert summary.files_discovered == 1
    assert summary.files_failed == 1
    assert summary.artifacts == {}
    assert summary.issues[0].source_path.endswith("fixture.MID")
