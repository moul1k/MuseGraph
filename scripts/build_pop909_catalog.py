"""Prepare the pinned official POP909 corpus and build a separate catalog."""

from pathlib import Path
from typing import Annotated

import typer

from musegraph.catalog.builder import build_catalog
from musegraph.data.pop909 import REVISION, prepare_pop909, read_pop909_roster


def main(
    archive: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    destination: Annotated[Path, typer.Option()] = Path("data/raw/pop909/midi"),
    output: Annotated[Path, typer.Option()] = Path("data/processed/pop909.duckdb"),
    workers: Annotated[int, typer.Option(min=1)] = 4,
) -> None:
    """Index every canonical recording and alternate in the official release."""
    if output.exists():
        raise typer.BadParameter(f"Catalog already exists: {output}")
    if destination.exists():
        items = read_pop909_roster(archive, destination)
    else:
        items = prepare_pop909(archive, destination)
    result = build_catalog(
        destination,
        output,
        dataset=f"pop909:{REVISION[:7]}",
        identities={item.recording: (item.display_title, item.artist) for item in items},
        workers=workers,
    )
    typer.echo(result.model_dump_json(indent=2))


if __name__ == "__main__":
    typer.run(main)
