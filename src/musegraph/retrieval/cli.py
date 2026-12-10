"""Exact nearest-neighbor CLI for handcrafted symbolic baselines."""

import json
from pathlib import Path
from typing import Annotated

import typer

from musegraph.features.harmony import HarmonyAnalysisError, analyze_harmony
from musegraph.features.harmony.models import HarmonyAnalysis
from musegraph.features.melody import MelodyExtractionError, extract_melody
from musegraph.features.melody.models import MelodyRepresentation
from musegraph.features.rhythm import RhythmExtractionError, extract_rhythm
from musegraph.features.rhythm.models import RhythmFeatures
from musegraph.midi.ingestion import parse_directory
from musegraph.midi.models import MidiParseResult, ParseStatus
from musegraph.midi.parser import parse_midi
from musegraph.retrieval.similarity import (
    HarmonyNGramSimilarity,
    MelodyNGramSimilarity,
    RhythmFeatureSimilarity,
    SimilarityResult,
)

app = typer.Typer(help="Run exact handcrafted similarity baselines.", no_args_is_help=True)


def _payload(
    results: list[SimilarityResult], paths: dict[str, str], skipped: list[dict[str, str]]
) -> str:
    return json.dumps(
        {
            "results": [
                {**result.model_dump(), "source_path": paths[result.item_id]} for result in results
            ],
            "skipped": skipped,
        },
        indent=2,
    )


def _parse_failure(result: MidiParseResult) -> dict[str, str]:
    return {
        "source_path": result.source_path,
        "error": result.error_message or "MIDI parse failed",
    }


@app.command("melody")
def similar_melody(
    query_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)],
    directory: Annotated[Path, typer.Argument(exists=True, file_okay=False, readable=True)],
    top_k: Annotated[int, typer.Option("--top-k", "-k", min=1)] = 10,
) -> None:
    """Retrieve files with similar interval and contour structure."""
    try:
        query = extract_melody(parse_midi(query_file))
    except MelodyExtractionError as error:
        raise typer.BadParameter(str(error), param_hint="query_file") from error
    corpus: dict[str, MelodyRepresentation] = {}
    paths: dict[str, str] = {}
    skipped: list[dict[str, str]] = []
    for parsed in parse_directory(directory):
        if parsed.parse_status == ParseStatus.ERROR:
            skipped.append(_parse_failure(parsed))
            continue
        try:
            corpus[parsed.file_id] = extract_melody(parsed)
            paths[parsed.file_id] = parsed.source_path
        except MelodyExtractionError as error:
            skipped.append({"source_path": parsed.source_path, "error": str(error)})
    if not corpus:
        raise typer.BadParameter("No viable melody candidates found", param_hint="directory")
    results = (
        MelodyNGramSimilarity().fit(corpus).query(query, top_k=top_k, exclude_id=query.file_id)
    )
    typer.echo(_payload(results, paths, skipped))


@app.command("harmony")
def similar_harmony(
    query_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)],
    directory: Annotated[Path, typer.Argument(exists=True, file_okay=False, readable=True)],
    top_k: Annotated[int, typer.Option("--top-k", "-k", min=1)] = 10,
) -> None:
    """Retrieve files with similar functional chord sequences."""
    try:
        query = analyze_harmony(parse_midi(query_file))
    except HarmonyAnalysisError as error:
        raise typer.BadParameter(str(error), param_hint="query_file") from error
    corpus: dict[str, HarmonyAnalysis] = {}
    paths: dict[str, str] = {}
    skipped: list[dict[str, str]] = []
    for parsed in parse_directory(directory):
        if parsed.parse_status == ParseStatus.ERROR:
            skipped.append(_parse_failure(parsed))
            continue
        try:
            corpus[parsed.file_id] = analyze_harmony(parsed)
            paths[parsed.file_id] = parsed.source_path
        except HarmonyAnalysisError as error:
            skipped.append({"source_path": parsed.source_path, "error": str(error)})
    if not corpus:
        raise typer.BadParameter("No viable harmony candidates found", param_hint="directory")
    results = (
        HarmonyNGramSimilarity().fit(corpus).query(query, top_k=top_k, exclude_id=query.file_id)
    )
    typer.echo(_payload(results, paths, skipped))


@app.command("rhythm")
def similar_rhythm(
    query_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)],
    directory: Annotated[Path, typer.Argument(exists=True, file_okay=False, readable=True)],
    top_k: Annotated[int, typer.Option("--top-k", "-k", min=1)] = 10,
) -> None:
    """Retrieve files with similar beat-domain rhythmic structure."""
    try:
        query = extract_rhythm(parse_midi(query_file))
    except RhythmExtractionError as error:
        raise typer.BadParameter(str(error), param_hint="query_file") from error
    corpus: dict[str, RhythmFeatures] = {}
    paths: dict[str, str] = {}
    skipped: list[dict[str, str]] = []
    for parsed in parse_directory(directory):
        if parsed.parse_status == ParseStatus.ERROR:
            skipped.append(_parse_failure(parsed))
            continue
        try:
            corpus[parsed.file_id] = extract_rhythm(parsed)
            paths[parsed.file_id] = parsed.source_path
        except RhythmExtractionError as error:
            skipped.append({"source_path": parsed.source_path, "error": str(error)})
    if not corpus:
        raise typer.BadParameter("No viable rhythm candidates found", param_hint="directory")
    results = (
        RhythmFeatureSimilarity().fit(corpus).query(query, top_k=top_k, exclude_id=query.file_id)
    )
    typer.echo(_payload(results, paths, skipped))
