"""Catalog storage, shortlisting and exact reranking for passage discovery."""

import json
from bisect import bisect_left
from dataclasses import asdict
from pathlib import Path

import duckdb
import pyarrow as pa
from pydantic import BaseModel, ConfigDict, Field

from musegraph.catalog.repository import CatalogRepository, TrackSummary
from musegraph.retrieval.passages import (
    MAX_NOTES,
    MIN_NOTES,
    BeatRange,
    PassageHit,
    PassageTrack,
    compare_passages,
    passage_tokens,
)


class PassageIndexUnavailable(ValueError):
    """The catalog predates the passage index."""


class PassageQuery(BaseModel):
    """Public controls for a single seed passage."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    track_id: str = Field(min_length=1, max_length=128)
    beats: BeatRange | None = None
    focus: str = Field(default="melody", pattern="^(melody|harmony|rhythm)$")
    different_harmony: bool = False
    excluded_artists: tuple[str, ...] = Field(default=(), max_length=50)
    top_k: int = Field(default=10, ge=1, le=20)


def create_passage_tables(connection: duckdb.DuckDBPyConnection) -> None:
    """Initialize the passage schema in a newly built catalog."""
    connection.execute("""
        CREATE TABLE passage_tracks (track_id VARCHAR PRIMARY KEY, features JSON NOT NULL);
        CREATE TABLE passage_windows (
            track_id VARCHAR NOT NULL, first_note INTEGER NOT NULL, end_note INTEGER NOT NULL,
            melody VARCHAR[] NOT NULL, harmony VARCHAR[] NOT NULL, rhythm VARCHAR[] NOT NULL,
            PRIMARY KEY (track_id, first_note, end_note)
        );
        """)


def insert_passages(
    connection: duckdb.DuckDBPyConnection, batch: list[tuple[str, PassageTrack]]
) -> int:
    """Persist track analyses and window rows using two Arrow batches."""
    batch = [(track_id, track) for track_id, track in batch if len(track.pitches) >= MIN_NOTES]
    if not batch:
        return 0
    insert_arrow(
        connection,
        "INSERT INTO passage_tracks SELECT * FROM catalog_batch",
        pa.table(
            {
                "track_id": [track_id for track_id, _ in batch],
                "features": [json.dumps(asdict(track)) for _, track in batch],
            }
        ),
    )
    windows = [
        (track_id, start, end, *passage_tokens(track, start, end))
        for track_id, track in batch
        for start, end in track.windows()
    ]
    track_ids, starts, ends, melody, harmony, rhythm = zip(*windows, strict=True)
    text_list = pa.list_(pa.string())
    rows = pa.table(
        {
            "track_id": pa.array(track_ids, type=pa.string()),
            "first_note": pa.array(starts, type=pa.int32()),
            "end_note": pa.array(ends, type=pa.int32()),
            "melody": pa.array(melody, type=text_list),
            "harmony": pa.array(harmony, type=text_list),
            "rhythm": pa.array(rhythm, type=text_list),
        }
    )
    insert_arrow(connection, "INSERT INTO passage_windows SELECT * FROM catalog_batch", rows)
    return len(windows)


def insert_arrow(connection: duckdb.DuckDBPyConnection, sql: str, rows: pa.Table) -> None:
    """Expose one in-memory batch for the duration of an insert."""
    connection.register("catalog_batch", rows)
    try:
        connection.execute(sql)
    finally:
        connection.unregister("catalog_batch")


def decode_passage_track(features: str) -> PassageTrack:
    """Decode a passage track stored in the catalog."""
    item = json.loads(features)
    return PassageTrack(
        tuple(item["pitches"]),
        tuple(item["onsets"]),
        tuple(item["offsets"]),
        tuple(tuple(chord) for chord in item["chords"]),
    )


class PassageRepository(CatalogRepository):
    """Retrieve the strongest matching passage per track from a prebuilt catalog."""

    def __init__(self, path: Path, *, shortlist_size: int = 240) -> None:
        super().__init__(path)
        self.shortlist_size = shortlist_size

    def retrieve(
        self,
        query: PassageQuery,
        *,
        shortlist_size: int | None = None,
        eligible_ids: set[str] | None = None,
    ) -> list[PassageHit]:
        with self._connect() as connection:
            if not connection.execute(
                "SELECT 1 FROM information_schema.tables WHERE table_name = 'passage_tracks'"
            ).fetchone():
                raise PassageIndexUnavailable("Rebuild the catalog to add the passage index.")
            row = connection.execute(
                "SELECT features FROM passage_tracks WHERE track_id = ?", [query.track_id]
            ).fetchone()
            if row is None:
                raise KeyError("Seed track has no indexed melody of at least four notes.")
            seed = decode_passage_track(row[0])
            start, end = 0, min(8, len(seed.pitches))
            if query.beats is not None:
                start = bisect_left(seed.onsets, query.beats.start)
                end = bisect_left(seed.onsets, query.beats.end)
            if not MIN_NOTES <= end - start <= MAX_NOTES:
                raise ValueError("Choose a range containing 4 to 32 melody notes.")
            if query.focus == "harmony" and query.different_harmony:
                raise ValueError('Choose melody or rhythm focus, or say "allow similar harmony".')
            if (query.focus == "harmony" or query.different_harmony) and not seed.chord_labels(
                seed.span(start, end)
            ):
                raise ValueError("The seed passage has insufficient estimated harmony.")
            feature = {"melody": 0, "harmony": 1, "rhythm": 2}[query.focus]
            tokens = passage_tokens(seed, start, end)[feature]
            # The interpolated column comes exclusively from the fixed mapping.
            column = ("melody", "harmony", "rhythm")[feature]
            rows = connection.execute(
                f"""
                WITH scored AS (
                    SELECT w.track_id, first_note, end_note,
                           len(list_intersect(w.{column}, ?::VARCHAR[])) AS overlap,
                           abs(end_note - first_note - ?) AS length_delta
                    FROM passage_windows w JOIN tracks t USING (track_id)
                    WHERE w.track_id != ? AND NOT list_contains(?::VARCHAR[], lower(t.artist))
                      AND (? OR list_contains(?::VARCHAR[], w.track_id))
                ), shortlist AS (
                    SELECT * FROM scored
                    QUALIFY row_number() OVER (
                        PARTITION BY track_id ORDER BY overlap DESC, length_delta, first_note,
                                                        end_note
                    ) <= 8
                    ORDER BY overlap DESC, length_delta, track_id, first_note, end_note LIMIT ?
                )
                SELECT t.track_id, t.title, t.artist, t.dataset, t.duration, t.note_count,
                       t.tempo, t.key, t.mode, s.first_note, s.end_note, p.features
                FROM shortlist s JOIN tracks t USING (track_id)
                JOIN passage_tracks p USING (track_id)
                """,
                [
                    tokens,
                    end - start,
                    query.track_id,
                    [artist.strip().lower() for artist in query.excluded_artists],
                    eligible_ids is None,
                    sorted(eligible_ids or ()),
                    shortlist_size if shortlist_size is not None else self.shortlist_size,
                ],
            ).fetchall()

        features: dict[str, PassageTrack] = {}
        best: dict[str, PassageHit] = {}
        for row in rows:
            track_id = str(row[0])
            if track_id not in features:
                features[track_id] = decode_passage_track(row[11])
            melody, harmony, rhythm, evidence = compare_passages(
                seed,
                features[track_id],
                (start, end),
                (row[9], row[10]),
                localize_by_melody=query.focus == "melody",
            )
            if query.different_harmony and (harmony is None or harmony > 0.5):
                continue
            score = (melody, harmony, rhythm)[feature]
            if score is None or score <= 0:
                continue
            result = PassageHit(
                track=TrackSummary.model_validate(
                    dict(zip(TrackSummary.model_fields, row[:9], strict=True))
                ),
                score=score,
                melody=melody,
                harmony=harmony,
                rhythm=rhythm,
                evidence=evidence,
            )
            previous = best.get(track_id)
            if previous is None or _rank_key(result) < _rank_key(previous):
                best[track_id] = result
        return sorted(best.values(), key=_rank_key)[: query.top_k]


def _rank_key(hit: PassageHit) -> tuple[float, str, float, float]:
    return (-hit.score, hit.track.track_id, hit.evidence.match.start, hit.evidence.match.end)
