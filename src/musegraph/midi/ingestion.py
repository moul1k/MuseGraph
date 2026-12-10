"""Batch MIDI discovery, validation, and normalized Parquet persistence."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import polars as pl
from pydantic import BaseModel, ConfigDict, Field

from musegraph.midi.models import MidiParseResult, ParseStatus
from musegraph.midi.parser import parse_midi

MIDI_EXTENSIONS = frozenset({".mid", ".midi"})


class BatchSummary(BaseModel):
    """Deterministic aggregate outcome for a MIDI directory."""

    model_config = ConfigDict(frozen=True)

    input_directory: str
    files_discovered: int = Field(ge=0)
    files_parsed: int = Field(ge=0)
    files_failed: int = Field(ge=0)
    files_with_warnings: int = Field(ge=0)
    notes_emitted: int = Field(ge=0)
    output_directory: str | None = None
    artifacts: dict[str, str] = Field(default_factory=dict)
    issues: tuple[ValidationIssue, ...] = ()


class ValidationIssue(BaseModel):
    """A file-level problem emitted by validation or processing."""

    model_config = ConfigDict(frozen=True)

    file_id: str
    source_path: str
    severity: str
    issue_type: str
    message: str


TRACK_SCHEMA = pl.Schema(
    {  # type: ignore[arg-type]  # Polars stubs widen mixed scalar/list dtypes.
        "file_id": pl.String,
        "source_path": pl.String,
        "parse_status": pl.String,
        "format_type": pl.Int8,
        "ticks_per_beat": pl.Int32,
        "number_of_tracks": pl.Int32,
        "duration": pl.Float64,
        "estimated_tempo": pl.Float64,
        "note_count": pl.Int64,
        "pitch_min": pl.Int16,
        "pitch_max": pl.Int16,
        "velocity_mean": pl.Float64,
        "velocity_std": pl.Float64,
        "estimated_key": pl.String,
        "estimated_mode": pl.String,
        "instruments": pl.List(pl.Int16),
        "percussion_tracks": pl.List(pl.Int32),
        "pitch_class_histogram": pl.List(pl.Float64),
    }
)
NOTE_SCHEMA = pl.Schema(
    {
        "file_id": pl.String,
        "note_index": pl.Int64,
        "pitch": pl.Int16,
        "onset": pl.Float64,
        "offset": pl.Float64,
        "duration": pl.Float64,
        "onset_tick": pl.Int64,
        "offset_tick": pl.Int64,
        "velocity": pl.Int16,
        "instrument": pl.Int16,
        "channel": pl.Int8,
        "is_percussion": pl.Boolean,
        "source_track": pl.Int32,
    }
)
TEMPO_SCHEMA = pl.Schema(
    {
        "file_id": pl.String,
        "event_index": pl.Int32,
        "time": pl.Float64,
        "tick": pl.Int64,
        "microseconds_per_beat": pl.Int64,
        "bpm": pl.Float64,
    }
)
TIME_SIGNATURE_SCHEMA = pl.Schema(
    {
        "file_id": pl.String,
        "event_index": pl.Int32,
        "time": pl.Float64,
        "tick": pl.Int64,
        "numerator": pl.Int16,
        "denominator": pl.Int16,
    }
)
ERROR_SCHEMA = pl.Schema(
    {
        "file_id": pl.String,
        "source_path": pl.String,
        "error_type": pl.String,
        "error_message": pl.String,
    }
)
WARNING_SCHEMA = pl.Schema(
    {
        "file_id": pl.String,
        "warning_index": pl.Int32,
        "warning": pl.String,
    }
)


def discover_midi_files(directory: Path, *, recursive: bool = True) -> list[Path]:
    """Return MIDI candidates in deterministic path order."""
    if not directory.is_dir():
        msg = f"MIDI input directory does not exist or is not a directory: {directory}"
        raise NotADirectoryError(msg)
    candidates = directory.rglob("*") if recursive else directory.glob("*")
    return sorted(
        (
            path.resolve()
            for path in candidates
            if path.is_file() and path.suffix.lower() in MIDI_EXTENSIONS
        ),
        key=lambda path: path.as_posix().casefold(),
    )


def parse_directory(directory: Path, *, recursive: bool = True) -> list[MidiParseResult]:
    """Parse every discovered file independently so one failure cannot abort the batch."""
    return [parse_midi(path) for path in discover_midi_files(directory, recursive=recursive)]


def _frame(rows: Iterable[dict[str, Any]], schema: pl.Schema) -> pl.DataFrame:
    return pl.DataFrame(list(rows), schema=schema)


def _write_tables(results: list[MidiParseResult], output_directory: Path) -> dict[str, str]:
    output_directory.mkdir(parents=True, exist_ok=True)
    successful = [result for result in results if result.parse_status == ParseStatus.SUCCESS]

    tracks = (
        {
            "file_id": result.file_id,
            "source_path": result.source_path,
            "parse_status": result.parse_status.value,
            "format_type": result.format_type,
            "ticks_per_beat": result.ticks_per_beat,
            "number_of_tracks": result.number_of_tracks,
            "duration": result.duration,
            "estimated_tempo": result.estimated_tempo,
            "note_count": result.note_count,
            "pitch_min": result.pitch_min,
            "pitch_max": result.pitch_max,
            "velocity_mean": result.velocity_mean,
            "velocity_std": result.velocity_std,
            "estimated_key": result.estimated_key,
            "estimated_mode": result.estimated_mode,
            "instruments": list(result.instruments),
            "percussion_tracks": list(result.percussion_tracks),
            "pitch_class_histogram": list(result.pitch_class_histogram),
        }
        for result in successful
    )
    notes = (
        {"file_id": result.file_id, "note_index": index, **note.model_dump()}
        for result in successful
        for index, note in enumerate(result.notes)
    )
    tempos = (
        {"file_id": result.file_id, "event_index": index, **event.model_dump()}
        for result in successful
        for index, event in enumerate(result.tempo_changes)
    )
    signatures = (
        {"file_id": result.file_id, "event_index": index, **event.model_dump()}
        for result in successful
        for index, event in enumerate(result.time_signatures)
    )
    errors = (
        {
            "file_id": result.file_id,
            "source_path": result.source_path,
            "error_type": result.error_type,
            "error_message": result.error_message,
        }
        for result in results
        if result.parse_status == ParseStatus.ERROR
    )
    warnings = (
        {"file_id": result.file_id, "warning_index": index, "warning": warning}
        for result in results
        for index, warning in enumerate(result.warnings)
    )
    frames = {
        "tracks": _frame(tracks, TRACK_SCHEMA),
        "notes": _frame(notes, NOTE_SCHEMA),
        "tempo_changes": _frame(tempos, TEMPO_SCHEMA),
        "time_signatures": _frame(signatures, TIME_SIGNATURE_SCHEMA),
        "parse_errors": _frame(errors, ERROR_SCHEMA),
        "warnings": _frame(warnings, WARNING_SCHEMA),
    }
    artifacts: dict[str, str] = {}
    for name, frame in frames.items():
        path = (output_directory / f"{name}.parquet").resolve()
        frame.write_parquet(path, compression="zstd", statistics=True)
        artifacts[name] = str(path)
    return artifacts


def summarize(
    directory: Path,
    results: list[MidiParseResult],
    *,
    output_directory: Path | None = None,
    artifacts: dict[str, str] | None = None,
) -> BatchSummary:
    """Build a consistent batch summary for processing and validation."""
    successful = [result for result in results if result.parse_status == ParseStatus.SUCCESS]
    issues = [
        ValidationIssue(
            file_id=result.file_id,
            source_path=result.source_path,
            severity="error",
            issue_type=result.error_type or "MidiParseError",
            message=result.error_message or "Unknown MIDI parse error",
        )
        for result in results
        if result.parse_status == ParseStatus.ERROR
    ]
    issues.extend(
        ValidationIssue(
            file_id=result.file_id,
            source_path=result.source_path,
            severity="warning",
            issue_type="MidiValidationWarning",
            message=warning,
        )
        for result in results
        for warning in result.warnings
    )
    return BatchSummary(
        input_directory=str(directory.resolve()),
        files_discovered=len(results),
        files_parsed=len(successful),
        files_failed=len(results) - len(successful),
        files_with_warnings=sum(bool(result.warnings) for result in results),
        notes_emitted=sum(result.note_count for result in successful),
        output_directory=str(output_directory.resolve()) if output_directory else None,
        artifacts=artifacts or {},
        issues=tuple(issues),
    )


def process_directory(
    directory: Path,
    output_directory: Path,
    *,
    recursive: bool = True,
) -> BatchSummary:
    """Parse a directory and write each normalized Parquet table."""
    results = parse_directory(directory, recursive=recursive)
    artifacts = _write_tables(results, output_directory)
    return summarize(directory, results, output_directory=output_directory, artifacts=artifacts)


def validate_directory(directory: Path, *, recursive: bool = True) -> BatchSummary:
    """Parse and report a directory without writing artifacts."""
    results = parse_directory(directory, recursive=recursive)
    return summarize(directory, results)
