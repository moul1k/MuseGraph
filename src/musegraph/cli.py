"""Command-line entry point for reproducible MuseGraph workflows."""

from typing import Annotated

import typer

from musegraph import __version__
from musegraph.api.cli import app as api_app
from musegraph.catalog.cli import app as catalog_app
from musegraph.config import Settings
from musegraph.data.cli import app as data_app
from musegraph.evaluation.cli import app as evaluation_app
from musegraph.features.harmony.cli import app as harmony_app
from musegraph.features.melody.cli import app as melody_app
from musegraph.features.rhythm.cli import app as rhythm_app
from musegraph.midi.cli import app as midi_app
from musegraph.observability.logging import configure_logging, get_logger
from musegraph.retrieval.cli import app as similarity_app

app = typer.Typer(
    name="musegraph",
    help="Structure-aware music discovery research tools.",
    no_args_is_help=True,
)
app.add_typer(midi_app, name="midi")
app.add_typer(melody_app, name="melody")
app.add_typer(harmony_app, name="harmony")
app.add_typer(rhythm_app, name="rhythm")
app.add_typer(similarity_app, name="similar")
app.add_typer(catalog_app, name="catalog")
app.add_typer(data_app, name="data")
app.add_typer(api_app, name="api")
app.add_typer(evaluation_app, name="evaluate")


@app.callback()
def main() -> None:
    """Run reproducible MuseGraph research and application workflows."""


@app.command()
def version(
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", help="Include runtime configuration context."),
    ] = False,
) -> None:
    """Print the installed MuseGraph version."""
    settings = Settings()
    configure_logging(settings.log_level, json_output=settings.log_json)
    if verbose:
        get_logger(__name__).info(
            "version_requested",
            extra={"musegraph": {"environment": settings.environment}},
        )
    typer.echo(f"musegraph {__version__}")


if __name__ == "__main__":  # pragma: no cover
    app()
