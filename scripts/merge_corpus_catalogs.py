"""Combine two immutable catalogs for a distractor-pool experiment."""

from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import Annotated

import duckdb
import typer


def main(
    reference: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    distractors: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    output: Annotated[Path, typer.Argument()],
) -> None:
    """Create an independent combined catalog, preserving reference IDs."""
    if output.exists():
        raise typer.BadParameter(f"Catalog already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp) / "mixed.duckdb"
        copyfile(reference, staging)
        with duckdb.connect(str(staging)) as connection:
            # ATTACH requires a string literal. Escape the trusted local path.
            source_path = str(distractors.resolve()).replace("'", "''")
            connection.execute(f"ATTACH '{source_path}' AS distractors (READ_ONLY)")
            connection.begin()
            connection.execute("""
                CREATE TEMP TABLE new_tracks AS
                SELECT * FROM distractors.tracks
                WHERE track_id NOT IN (SELECT track_id FROM tracks);
                INSERT INTO tracks SELECT * FROM new_tracks;
                INSERT INTO passage_tracks
                    SELECT p.* FROM distractors.passage_tracks p JOIN new_tracks USING (track_id);
                INSERT INTO passage_windows
                    SELECT p.* FROM distractors.passage_windows p JOIN new_tracks USING (track_id);
                INSERT INTO build_errors SELECT * FROM distractors.build_errors;
                """)
            counts = connection.execute("""
                SELECT (SELECT count(*) FROM new_tracks), (SELECT count(*) FROM tracks),
                       (SELECT count(*) FROM passage_windows)
                """).fetchone()
            connection.commit()
        output.hardlink_to(staging)
    typer.echo(f"Added tracks, total tracks, passage windows: {counts}")


if __name__ == "__main__":
    typer.run(main)
