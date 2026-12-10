"""Scalable, failure-isolated construction of a DuckDB web catalog."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

import duckdb
import pyarrow as pa

from musegraph.catalog.models import CatalogBuildSummary, CatalogTrack
from musegraph.catalog.passages import create_passage_tables, insert_arrow, insert_passages
from musegraph.catalog.vectorize import harmony_vector, melody_vector, rhythm_vector
from musegraph.features.harmony import HarmonyAnalysisError, analyze_harmony
from musegraph.features.melody import MelodyExtractionError, extract_melody
from musegraph.features.rhythm import RhythmExtractionError, extract_rhythm
from musegraph.midi.ingestion import discover_midi_files
from musegraph.midi.models import ParseStatus
from musegraph.midi.parser import parse_midi
from musegraph.retrieval.passages import PassageTrack


class _Task(NamedTuple):
    path: str
    title: str
    artist: str
    dataset: str


class _TaskResult(NamedTuple):
    track: CatalogTrack | None
    passages: PassageTrack | None
    error_type: str | None
    error_message: str | None


def _identity(path: Path, metadata: dict[str, list[str]]) -> tuple[str, str]:
    candidates = metadata.get(path.stem.lower()) or metadata.get(path.stem) or []
    display = Path(min(candidates, key=len)).stem if candidates else path.stem
    cleaned = display.replace("_", " ").strip()
    if " - " in cleaned:
        artist, title = cleaned.split(" - ", 1)
        return title.strip() or path.stem, artist.strip() or "Unknown artist"
    return cleaned or path.stem, "Unknown artist"


def _analyze(task: _Task) -> _TaskResult:
    parsed = parse_midi(Path(task.path))
    if parsed.parse_status == ParseStatus.ERROR:
        return _TaskResult(None, None, parsed.error_type, parsed.error_message)
    try:
        melody = extract_melody(parsed)
        harmony = analyze_harmony(parsed)
        rhythm = extract_rhythm(parsed, notes=melody.notes)
    except (MelodyExtractionError, HarmonyAnalysisError, RhythmExtractionError) as error:
        return _TaskResult(None, None, type(error).__name__, str(error))
    return _TaskResult(
        CatalogTrack(
            track_id=parsed.file_id,
            title=task.title,
            artist=task.artist,
            source_path=parsed.source_path,
            dataset=task.dataset,
            duration=parsed.duration or 0,
            note_count=parsed.note_count,
            tempo=parsed.estimated_tempo or 120,
            key=parsed.estimated_key,
            mode=parsed.estimated_mode,
            melody_vector=melody_vector(melody),
            harmony_vector=harmony_vector(harmony),
            rhythm_vector=rhythm_vector(rhythm),
        ),
        PassageTrack.from_features(melody, harmony, parsed.ticks_per_beat or 480),
        None,
        None,
    )


def _create_schema(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute(
        """
        CREATE TABLE tracks (
            track_id VARCHAR PRIMARY KEY, title VARCHAR NOT NULL, artist VARCHAR NOT NULL,
            source_path VARCHAR NOT NULL, dataset VARCHAR NOT NULL, duration DOUBLE NOT NULL,
            note_count BIGINT NOT NULL, tempo DOUBLE NOT NULL, key VARCHAR, mode VARCHAR,
            melody_vector FLOAT[256] NOT NULL, harmony_vector FLOAT[128] NOT NULL,
            rhythm_vector FLOAT[128] NOT NULL
        );
        CREATE TABLE build_errors (
            source_path VARCHAR NOT NULL,
            error_type VARCHAR NOT NULL,
            error_message VARCHAR NOT NULL
        );
        CREATE INDEX tracks_title_index ON tracks(title);
        CREATE INDEX tracks_artist_index ON tracks(artist);
        """
    )
    create_passage_tables(connection)


def _insert_batch(
    connection: duckdb.DuckDBPyConnection, batch: list[tuple[CatalogTrack, PassageTrack]]
) -> int:
    if not batch:
        return 0
    fields = list(CatalogTrack.model_fields)
    rows = pa.Table.from_pylist([track.model_dump(mode="json") for track, _ in batch])
    insert_arrow(connection, "INSERT INTO tracks SELECT * FROM catalog_batch", rows.select(fields))
    return insert_passages(connection, [(track.track_id, content) for track, content in batch])


def build_catalog(
    input_directory: Path,
    output_path: Path,
    *,
    dataset: str = "local-midi",
    metadata_path: Path | None = None,
    identities: Mapping[str, tuple[str, str]] | None = None,
    limit: int | None = None,
    workers: int = 1,
    overwrite: bool = False,
) -> CatalogBuildSummary:
    """Build a deterministic DuckDB catalog from every viable MIDI file."""
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    if workers < 1:
        raise ValueError("workers must be positive")
    if output_path.exists() and not overwrite:
        raise FileExistsError(
            f"Catalog already exists: {output_path}; pass overwrite=True to replace it"
        )
    metadata: dict[str, list[str]] = {}
    if metadata_path:
        loaded = json.loads(metadata_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError("Filename metadata must be a JSON object")
        metadata = {str(key): [str(value) for value in values] for key, values in loaded.items()}
    paths = discover_midi_files(input_directory)
    if limit is not None:
        paths = paths[:limit]
    known_identities = identities or {}
    tasks = [
        _Task(
            str(path),
            *(
                known_identities[path.stem]
                if path.stem in known_identities
                else _identity(path, metadata)
            ),
            dataset,
        )
        for path in paths
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    indexed = 0
    failed = 0
    duplicates = 0
    passage_windows = 0
    seen_ids: set[str] = set()
    with TemporaryDirectory(dir=output_path.parent) as staging:
        temporary_path = Path(staging) / "catalog.duckdb"
        with duckdb.connect(str(temporary_path), config={"threads": 2}) as connection:
            _create_schema(connection)
            connection.begin()
            results: Iterable[_TaskResult] = map(_analyze, tasks)
            executor = ProcessPoolExecutor(max_workers=workers) if workers > 1 else None
            try:
                if executor:
                    results = executor.map(_analyze, tasks, chunksize=32)
                batch: list[tuple[CatalogTrack, PassageTrack]] = []
                for task, result in zip(tasks, results, strict=True):
                    if result.track and result.passages:
                        if result.track.track_id in seen_ids:
                            duplicates += 1
                            continue
                        seen_ids.add(result.track.track_id)
                        indexed += 1
                        batch.append((result.track, result.passages))
                        if len(batch) == 32:
                            passage_windows += _insert_batch(connection, batch)
                            batch.clear()
                    else:
                        connection.execute(
                            "INSERT INTO build_errors VALUES (?, ?, ?)",
                            [
                                task.path,
                                result.error_type or "UnknownError",
                                result.error_message or "Unknown error",
                            ],
                        )
                        failed += 1
                passage_windows += _insert_batch(connection, batch)
            finally:
                if executor:
                    executor.shutdown(cancel_futures=True)
            connection.commit()
        if overwrite:
            temporary_path.replace(output_path)
        else:
            output_path.hardlink_to(temporary_path)
    return CatalogBuildSummary(
        input_directory=str(input_directory.resolve()),
        output_path=str(output_path.resolve()),
        dataset=dataset,
        discovered=len(paths),
        indexed=indexed,
        failed=failed,
        duplicates=duplicates,
        passage_windows=passage_windows,
    )
