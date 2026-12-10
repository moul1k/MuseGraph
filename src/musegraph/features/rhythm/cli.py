"""CLI for normalized rhythmic feature inspection."""

import json
from pathlib import Path
from typing import Annotated

import typer

from musegraph.features.rhythm.extractor import RhythmExtractionError, extract_rhythm
from musegraph.midi.parser import parse_midi

app = typer.Typer(help="Extract normalized symbolic rhythm features.", no_args_is_help=True)


@app.command()
def extract(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)],
) -> None:
    """Extract rhythmic descriptors and print them as JSON."""
    try:
        rhythm = extract_rhythm(parse_midi(file))
    except RhythmExtractionError as error:
        typer.echo(json.dumps({"error": str(error)}, separators=(",", ":")), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(rhythm.model_dump_json(indent=2))
