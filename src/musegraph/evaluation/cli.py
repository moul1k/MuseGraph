"""Commands for running fixed passage retrieval benchmarks."""

import json
from pathlib import Path
from typing import Annotated

import typer
from pydantic import TypeAdapter

from musegraph.agents.planner import ChatPlanner
from musegraph.config import Settings
from musegraph.evaluation.cross_song import CrossSongManifest, evaluate_cross_song
from musegraph.evaluation.discovery_replay import Scenario, evaluate_discovery
from musegraph.evaluation.listener_study import StudyKey, analyze_ballots, load_ballots
from musegraph.evaluation.passage_benchmark import BenchmarkManifest, evaluate_passages

app = typer.Typer(help="Run reproducible retrieval evaluations.", no_args_is_help=True)


@app.command()
def listeners(
    key: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    ballots: Annotated[Path, typer.Argument(exists=True, file_okay=False)],
) -> None:
    """Unblind exported ballots and report listener-level preference."""
    try:
        study = StudyKey.model_validate_json(key.read_bytes())
        result = analyze_ballots(study, load_ballots(ballots))
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error
    typer.echo(json.dumps(result, indent=2))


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


@app.command()
def cross_song(
    catalog: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    manifest: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    output: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Compare exact passage rankings with whole-track cosine across different songs."""
    cases = CrossSongManifest.model_validate_json(manifest.read_bytes())
    results = evaluate_cross_song(catalog, cases)
    if output is not None:
        with output.open("x", encoding="utf-8") as report:
            json.dump(results, report, indent=2)
        results = {key: value for key, value in results.items() if key != "queries"}
    typer.echo(json.dumps(results, indent=2))


@app.command()
def discovery(
    catalog: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    manifest: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    output: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Replay fixed conversations against the grammar and model-based policies."""
    settings = Settings()
    if not settings.planner_url:
        raise typer.BadParameter("Set MUSEGRAPH_PLANNER_URL to the inference endpoint's /v1 URL.")
    planner = ChatPlanner(
        settings.planner_url,
        settings.planner_model,
        settings.planner_api_key.get_secret_value() if settings.planner_api_key else None,
    )
    scenarios = TypeAdapter(list[Scenario]).validate_json(manifest.read_bytes())
    if not scenarios or len({scenario.id for scenario in scenarios}) != len(scenarios):
        raise typer.BadParameter("Use a nonempty manifest with unique scenario IDs.")
    results = evaluate_discovery(
        catalog, scenarios, planner, progress=lambda line: typer.echo(line, err=True)
    )
    results["planner_model"] = planner.model
    if output:
        with output.open("x", encoding="utf-8") as report:
            json.dump(results, report, indent=2)
        results = {key: value for key, value in results.items() if key != "turns"}
    typer.echo(json.dumps(results, indent=2))
