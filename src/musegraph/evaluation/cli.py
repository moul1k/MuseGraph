"""Commands for running fixed passage retrieval benchmarks."""

import json
from pathlib import Path
from typing import Annotated

import typer

from musegraph.evaluation.passage_benchmark import BenchmarkManifest, evaluate_passages

app = typer.Typer(help="Run reproducible retrieval evaluations.", no_args_is_help=True)


def report_passage_progress(done: int, total: int) -> None:
    """Report progress on stderr while preserving JSON stdout."""
    if done % 25 == 0 or done == total:
        typer.echo(f"Evaluated {done}/{total} passage queries", err=True)


@app.command()
def passages(
    catalog: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    manifest: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    output: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Compare passage search with whole-track cosine on labeled queries."""
    queries = BenchmarkManifest.model_validate_json(manifest.read_text(encoding="utf-8"))
    results = evaluate_passages(catalog, queries, progress=report_passage_progress)
    if output is not None:
        with output.open("x", encoding="utf-8") as report:
            json.dump(results, report, indent=2)
        results = {key: value for key, value in results.items() if key != "per_query"}
    typer.echo(json.dumps(results, indent=2))
