"""CLI for catalog construction and inspection."""

from pathlib import Path
from typing import Annotated

import typer

from musegraph.catalog.builder import build_catalog

app = typer.Typer(help="Build precomputed searchable track catalogs.", no_args_is_help=True)


@app.command()
def build(
    directory: Annotated[Path, typer.Argument(exists=True, file_okay=False, readable=True)],
    output: Annotated[Path, typer.Option("--output", "-o")] = Path("data/processed/catalog.duckdb"),
    dataset: Annotated[str, typer.Option("--dataset")] = "local-midi",
    metadata: Annotated[
        Path | None, typer.Option("--metadata", exists=True, dir_okay=False)
    ] = None,
    limit: Annotated[int | None, typer.Option("--limit", min=1)] = None,
    workers: Annotated[int, typer.Option("--workers", min=1)] = 1,
    overwrite: Annotated[bool, typer.Option("--overwrite")] = False,
) -> None:
    """Precompute fixed-width features into a DuckDB catalog."""
    summary = build_catalog(
        directory,
        output,
        dataset=dataset,
        metadata_path=metadata,
        limit=limit,
        workers=workers,
        overwrite=overwrite,
    )
    typer.echo(summary.model_dump_json(indent=2))
