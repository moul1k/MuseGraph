"""Command-line interface for explicit melody extraction."""

import json
from pathlib import Path
from typing import Annotated

import typer

from musegraph.features.melody.extractor import MelodyExtractionError, extract_melody
from musegraph.midi.parser import parse_midi

app = typer.Typer(help="Extract and inspect primary melodic lines.", no_args_is_help=True)


@app.command()
def extract(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)],
) -> None:
    """Extract a primary melody and print its representations as JSON."""
    try:
        melody = extract_melody(parse_midi(file))
    except MelodyExtractionError as error:
        typer.echo(json.dumps({"error": str(error)}, separators=(",", ":")), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(melody.model_dump_json(indent=2))
