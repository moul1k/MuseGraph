"""Dataset acquisition commands."""

import json
from pathlib import Path
from typing import Annotated, Literal

import typer

from musegraph.data.lakh import download_lakh

app = typer.Typer(help="Acquire documented external research datasets.", no_args_is_help=True)


@app.command("download-lakh")
def download_lakh_command(
    destination: Annotated[Path, typer.Option("--destination", "-d")] = Path("data/raw/lakh"),
    variant: Annotated[Literal["full", "matched"], typer.Option("--variant")] = "full",
    extract: Annotated[bool, typer.Option("--extract")] = False,
    force: Annotated[bool, typer.Option("--force")] = False,
) -> None:
    """Download Lakh MIDI Full or the MSD-matched subset from the official mirror."""
    result = download_lakh(destination, variant=variant, extract=extract, force=force)
    typer.echo(json.dumps(result, indent=2))
