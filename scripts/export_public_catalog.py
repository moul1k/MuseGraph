"""Export searchable metadata and non-playable retrieval features for GitHub Pages."""

import gzip
import json
import struct
from hashlib import blake2b
from pathlib import Path
from typing import Annotated

import duckdb
import typer

from musegraph.catalog.passages import decode_passage_track
from musegraph.retrieval.passages import passage_tokens

WINDOWS_PER_TRACK = 32
FINGERPRINT_BITS = 128


def fingerprint(tokens: list[str]) -> tuple[int, ...]:
    words = [0] * (FINGERPRINT_BITS // 32)
    for token in tokens:
        position = int.from_bytes(blake2b(token.encode(), digest_size=2).digest(), "little")
        word, bit = divmod(position % FINGERPRINT_BITS, 32)
        words[word] |= 1 << bit
    return tuple(words)


def main(
    catalog: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    output: Path = Path("frontend/public/catalog"),
) -> None:
    """Write the full catalog metadata and two compact indexes in track order."""
    output.mkdir(parents=True, exist_ok=True)
    tracks: list[dict[str, str | int]] = []
    vectors = bytearray()
    windows = bytearray()
    window_count = 0
    with duckdb.connect(str(catalog), read_only=True) as connection:
        row_count = connection.execute("SELECT count(*) FROM tracks").fetchone()
        rows = connection.execute("""
            SELECT track_id, title, artist, dataset, melody_vector, harmony_vector,
                   rhythm_vector, features
            FROM tracks JOIN passage_tracks USING (track_id)
            ORDER BY lower(title), lower(artist), track_id
            """)
        while batch := rows.fetchmany(256):
            for track_id, title, artist, dataset, melody, harmony, rhythm, features in batch:
                passage = decode_passage_track(features)
                width = min(8, len(passage.pitches))
                last = len(passage.pitches) - width
                count = min(last + 1, WINDOWS_PER_TRACK)
                starts = [round(index * last / max(1, count - 1)) for index in range(count)]
                tracks.append(
                    dict(
                        track_id=track_id,
                        title=title,
                        artist=artist,
                        dataset=dataset.split(":", 1)[0],
                        window_start=window_count,
                        window_count=count,
                    )
                )
                for vector in (melody, harmony, rhythm):
                    vectors.extend(round(255 * value) for value in vector)
                for start in starts:
                    end = start + width
                    span = passage.span(start, end)
                    tokens = passage_tokens(passage, start, end)
                    words = [word for facet in tokens for word in fingerprint(facet)]
                    windows.extend(struct.pack("<ff12I", span.start, span.end, *words))
                window_count += count
    if not row_count or not tracks or len(tracks) != row_count[0]:
        raise ValueError("The public catalog requires a passage index for every track.")
    (output / "tracks.json").write_text(
        json.dumps(tracks, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    for name, payload in (("vectors", vectors), ("passages", windows)):
        (output / f"{name}.gz").write_bytes(gzip.compress(bytes(payload), mtime=0))
    typer.echo(f"Exported {len(tracks):,} tracks and {window_count:,} sampled passages.")


if __name__ == "__main__":
    typer.run(main)
