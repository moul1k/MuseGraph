"""Read-only DuckDB catalog access and weighted vector retrieval."""

from pathlib import Path

import duckdb
from pydantic import BaseModel, ConfigDict, Field


class TrackSummary(BaseModel):
    """Public searchable track identity."""

    model_config = ConfigDict(frozen=True)

    track_id: str
    title: str
    artist: str
    dataset: str
    duration: float
    note_count: int
    tempo: float
    key: str | None
    mode: str | None


class Recommendation(BaseModel):
    """Ranked track with dimension-specific computed similarities."""

    model_config = ConfigDict(frozen=True)

    track: TrackSummary
    score: float = Field(ge=0, le=1)
    melodic_similarity: float = Field(ge=0, le=1)
    harmonic_similarity: float = Field(ge=0, le=1)
    rhythmic_similarity: float = Field(ge=0, le=1)


class CatalogRepository:
    """Short-lived read-only connections to a precomputed catalog."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _connect(self) -> duckdb.DuckDBPyConnection:
        if not self.path.is_file():
            raise FileNotFoundError(f"Catalog not found: {self.path}")
        return duckdb.connect(str(self.path), read_only=True)

    def count(self) -> int:
        with self._connect() as connection:
            row = connection.execute("SELECT count(*) FROM tracks").fetchone()
        return int(row[0]) if row else 0

    def search(self, query: str, limit: int = 20) -> list[TrackSummary]:
        pattern = f"%{query.strip()}%"
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT track_id, title, artist, dataset, duration, note_count, tempo, key, mode
                FROM tracks WHERE title ILIKE ? OR artist ILIKE ?
                ORDER BY CASE WHEN title ILIKE ? THEN 0 ELSE 1 END, title, artist, track_id LIMIT ?
                """,
                [pattern, pattern, f"{query.strip()}%", limit],
            ).fetchall()
        return [
            TrackSummary.model_validate(dict(zip(TrackSummary.model_fields, row, strict=True)))
            for row in rows
        ]

    def track(self, track_id: str) -> TrackSummary:
        """Resolve one exact track ID to its catalog identity."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT track_id, title, artist, dataset, duration, note_count, tempo, key, mode
                FROM tracks WHERE track_id = ?
                """,
                [track_id],
            ).fetchone()
        if row is None:
            raise KeyError("That seed track is no longer in the catalog.")
        return TrackSummary.model_validate(dict(zip(TrackSummary.model_fields, row, strict=True)))

    def recommend(
        self,
        seed_track_ids: list[str],
        *,
        melody_weight: float,
        harmony_weight: float,
        rhythm_weight: float,
        top_k: int,
        eligible_ids: set[str] | None = None,
    ) -> list[Recommendation]:
        placeholders = ", ".join("?" for _ in seed_track_ids)
        with self._connect() as connection:
            seed_rows = connection.execute(
                f"""SELECT melody_vector, harmony_vector, rhythm_vector
                    FROM tracks WHERE track_id IN ({placeholders})""",
                seed_track_ids,
            ).fetchall()
            if len(seed_rows) != len(set(seed_track_ids)):
                raise KeyError("One or more seed tracks are missing from the catalog")
            seed_vectors = [
                [
                    sum(float(row[dimension][index]) for row in seed_rows) / len(seed_rows)
                    for index in range(len(seed_rows[0][dimension]))
                ]
                for dimension in range(3)
            ]
            rows = connection.execute(
                f"""
                SELECT track_id, title, artist, dataset, duration, note_count, tempo, key, mode,
                       greatest(0, array_cosine_similarity(melody_vector, ?::FLOAT[256])) AS melody,
                       greatest(
                           0, array_cosine_similarity(harmony_vector, ?::FLOAT[128])
                       ) AS harmony,
                       greatest(0, array_cosine_similarity(rhythm_vector, ?::FLOAT[128])) AS rhythm
                FROM tracks WHERE track_id NOT IN ({placeholders})
                  AND (? OR list_contains(?::VARCHAR[], track_id))
                ORDER BY (melody * ? + harmony * ? + rhythm * ?) DESC, track_id LIMIT ?
                """,
                [
                    *seed_vectors,
                    *seed_track_ids,
                    eligible_ids is None,
                    sorted(eligible_ids or ()),
                    melody_weight,
                    harmony_weight,
                    rhythm_weight,
                    top_k,
                ],
            ).fetchall()
        recommendations: list[Recommendation] = []
        for row in rows:
            track = TrackSummary.model_validate(
                dict(zip(TrackSummary.model_fields, row[:9], strict=True))
            )
            melody, harmony, rhythm = (max(0.0, min(1.0, float(value or 0))) for value in row[9:12])
            score = melody * melody_weight + harmony * harmony_weight + rhythm * rhythm_weight
            recommendations.append(
                Recommendation(
                    track=track,
                    score=score,
                    melodic_similarity=melody,
                    harmonic_similarity=harmony,
                    rhythmic_similarity=rhythm,
                )
            )
        return recommendations
