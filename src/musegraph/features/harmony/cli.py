"""CLI for inspecting functional harmonic analysis."""

import json
from pathlib import Path
from typing import Annotated

import typer

from musegraph.features.harmony.extractor import HarmonyAnalysisError, analyze_harmony
from musegraph.midi.parser import parse_midi

app = typer.Typer(help="Estimate and normalize symbolic harmony.", no_args_is_help=True)


@app.command()
def analyze(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)],
    tonic: Annotated[
        int | None,
        typer.Option("--tonic", min=0, max=11, help="Override tonic pitch class (C=0)."),
    ] = None,
) -> None:
    """Analyze one MIDI file and print harmonic evidence as JSON."""
    try:
        analysis = analyze_harmony(parse_midi(file), tonic_pitch_class=tonic)
    except HarmonyAnalysisError as error:
        typer.echo(json.dumps({"error": str(error)}, separators=(",", ":")), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(analysis.model_dump_json(indent=2))
