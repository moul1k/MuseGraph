"""Freeze structural labels and exclude work IDs used by discovery development."""

import re
from pathlib import Path
from typing import Annotated

import duckdb
import typer
from pydantic import TypeAdapter

from musegraph.evaluation.cross_song import build_cross_song
from musegraph.evaluation.discovery_replay import Scenario


def main(
    catalog: Path,
    midi_root: Path,
    output: Path,
    limit: Annotated[int, typer.Option(min=1)] = 40,
) -> None:
    """Write a benchmark from named POP909 parts, before scoring either system."""
    dev_names = {"I Believe", "El Scorcho", "\u591c\u66f2"}
    for name in ("discovery-replay.json", "discovery-replay-stress.json"):
        scenarios = TypeAdapter(list[Scenario]).validate_json((Path("configs") / name).read_bytes())
        dev_names.update(scenario.seed for scenario in scenarios if scenario.seed)
        dev_names.update(
            turn.seed for scenario in scenarios for turn in scenario.turns if turn.seed
        )
    with duckdb.connect(str(catalog), read_only=True) as connection:
        rows = connection.execute(
            "SELECT title, source_path FROM tracks WHERE dataset LIKE 'pop909:%'"
        ).fetchall()
    excluded = {
        Path(path).stem.split("-v")[0]
        for title, path in rows
        if re.sub(r" \[\d{3}-v\d+\]$", "", title) in dev_names
    }
    manifest = build_cross_song(catalog, midi_root, excluded, limit=limit)
    with output.open("x", encoding="utf-8") as target:
        target.write(manifest.model_dump_json() + "\n")
    typer.echo(f"Froze {len(manifest.cases)} queries, {len(manifest.works)} candidate works.")


if __name__ == "__main__":
    typer.run(main)
