"""Generate a frozen POP909 manifest and optionally run its retrieval benchmark."""

import json
from pathlib import Path
from typing import Annotated

import typer

from musegraph.evaluation.cli import report_passage_progress
from musegraph.evaluation.passage_benchmark import evaluate_passages
from musegraph.evaluation.pop909 import build_pop909_benchmark


def main(
    catalog: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    midi_root: Annotated[Path, typer.Argument(exists=True, file_okay=False)],
    output: Annotated[Path, typer.Option()] = Path("data/processed/pop909-benchmark"),
    max_works: Annotated[int, typer.Option(min=1)] = 100,
    top_k: Annotated[int, typer.Option(min=1, max=20)] = 10,
    run: Annotated[bool, typer.Option()] = False,
) -> None:
    """Audit the catalog and freeze passage queries before scoring."""
    output.mkdir(parents=True, exist_ok=False)
    manifest, audit = build_pop909_benchmark(catalog, midi_root, max_works=max_works, k=top_k)
    (output / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    (output / "audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    typer.echo(json.dumps(audit, indent=2))
    if run:
        results = evaluate_passages(catalog, manifest, progress=report_passage_progress)
        (output / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
        summary = {key: value for key, value in results.items() if key != "per_query"}
        typer.echo(json.dumps(summary, indent=2))


if __name__ == "__main__":
    typer.run(main)
