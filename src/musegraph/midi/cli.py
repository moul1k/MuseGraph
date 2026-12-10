"""CLI commands for inspecting, processing, and validating MIDI files."""

from pathlib import Path
from typing import Annotated

import typer

from musegraph.midi.ingestion import process_directory, validate_directory
from musegraph.midi.models import ParseStatus
from musegraph.midi.parser import parse_midi

app = typer.Typer(help="Inspect and normalize symbolic MIDI data.", no_args_is_help=True)


@app.command()
def inspect(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)],
) -> None:
    """Inspect one MIDI file and print its normalized record as JSON."""
    result = parse_midi(file)
    typer.echo(result.model_dump_json(indent=2))
    if result.parse_status == ParseStatus.ERROR:
        raise typer.Exit(code=1)


@app.command()
def process(
    directory: Annotated[Path, typer.Argument(exists=True, file_okay=False, readable=True)],
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Directory for normalized Parquet tables."),
    ] = Path("data/processed/midi"),
    recursive: Annotated[
        bool,
        typer.Option("--recursive/--no-recursive", help="Search nested directories."),
    ] = True,
) -> None:
    """Process a MIDI directory into normalized Parquet tables."""
    summary = process_directory(directory, output, recursive=recursive)
    typer.echo(summary.model_dump_json(indent=2))
    if summary.files_failed:
        raise typer.Exit(code=1)


@app.command()
def validate(
    directory: Annotated[Path, typer.Argument(exists=True, file_okay=False, readable=True)],
    recursive: Annotated[
        bool,
        typer.Option("--recursive/--no-recursive", help="Search nested directories."),
    ] = True,
) -> None:
    """Validate all MIDI files without writing processed data."""
    summary = validate_directory(directory, recursive=recursive)
    typer.echo(summary.model_dump_json(indent=2))
    if summary.files_failed:
        raise typer.Exit(code=1)
