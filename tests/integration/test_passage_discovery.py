"""Passage retrieval and multi-turn behavior on generated MIDI."""

from pathlib import Path

import mido
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from musegraph.agents.discovery import DiscoveryState, DiscoveryTurn
from musegraph.agents.planner import Plan
from musegraph.api.app import create_app
from musegraph.catalog.builder import build_catalog
from musegraph.catalog.passages import PassageQuery, PassageRepository
from musegraph.cli import app
from musegraph.evaluation.cross_song import CrossSongCase, CrossSongManifest, evaluate_cross_song
from musegraph.evaluation.discovery_replay import Scenario, evaluate_discovery
from musegraph.evaluation.passage_benchmark import BenchmarkManifest, evaluate_passages
from musegraph.retrieval.passages import BeatRange

PHRASE = (60, 62, 67, 65, 64, 68, 63, 59)
INTRO = (72, 66, 71, 63, 65, 64, 73, 70) * 4


def _midi(path: Path, pitches: tuple[int, ...], chord: tuple[int, ...]) -> None:
    midi = mido.MidiFile(type=1, ticks_per_beat=480)
    lead = mido.MidiTrack()
    lead.append(mido.Message("program_change", channel=1, program=73, time=0))
    for pitch in pitches:
        lead.append(mido.Message("note_on", channel=1, note=pitch, velocity=70, time=0))
        lead.append(mido.Message("note_off", channel=1, note=pitch, velocity=0, time=480))
    accompaniment = mido.MidiTrack()
    for pitch in chord:
        accompaniment.append(mido.Message("note_on", note=pitch, velocity=110, time=0))
    for index, pitch in enumerate(chord):
        accompaniment.append(
            mido.Message(
                "note_off", note=pitch, velocity=0, time=480 * len(pitches) if index == 0 else 0
            )
        )
    midi.tracks.extend([lead, accompaniment])
    midi.save(path)


@pytest.fixture(scope="module")
def passage_catalog(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp_path = tmp_path_factory.mktemp("passage-catalog")
    seed = tmp_path / "Origin - Seed.mid"
    _midi(seed, PHRASE, (48, 52, 55))
    _midi(tmp_path / "Alpha - Embedded.mid", INTRO + tuple(p + 5 for p in PHRASE), (41, 44, 48))
    _midi(tmp_path / "Beta - Variation.mid", tuple(p + 2 for p in PHRASE), (50, 53, 57))
    _midi(tmp_path / "Gamma - Distractor.mid", INTRO, (48, 52, 55))
    (tmp_path / "Z - Duplicate.mid").write_bytes(seed.read_bytes())
    output = tmp_path / "catalog.duckdb"
    summary = build_catalog(tmp_path, output, dataset="synthetic-passage-test")
    assert (summary.indexed, summary.duplicates, summary.failed) == (4, 1, 0)
    assert summary.passage_windows > 4
    return output


def test_retrieves_and_localizes_a_transposed_phrase(passage_catalog: Path) -> None:
    repository = PassageRepository(passage_catalog)
    seed_id = repository.search("Seed")[0].track_id
    embedded_id = repository.search("Embedded")[0].track_id
    results = repository.retrieve(PassageQuery(track_id=seed_id, beats=BeatRange(start=0, end=8)))
    embedded = next(hit for hit in results if hit.track.track_id == embedded_id)
    assert embedded.score == pytest.approx(1)
    assert embedded.evidence.match == BeatRange(start=32, end=40)
    assert embedded.evidence.transposition_semitones == 5
    assert embedded.evidence.matched_intervals == 7
    assert len({hit.track.track_id for hit in results}) == len(results)


def test_cross_song_scores_both_rankers_inside_the_same_pool(passage_catalog: Path) -> None:
    repo = PassageRepository(passage_catalog)
    seed = repo.search("Seed")[0].track_id
    target = repo.search("Embedded")[0].track_id
    beats = BeatRange(start=0, end=8)
    manifest = CrossSongManifest(
        name="cross-work-fixture",
        works={seed: "001", target: "002"},
        cases=[CrossSongCase(track_id=seed, work="001", beats=beats, relevance={target: 2})],
    )
    assert [
        hit.track.track_id
        for hit in repo.retrieve(PassageQuery(track_id=seed, beats=beats), eligible_ids={target})
    ] == [target]
    report = evaluate_cross_song(passage_catalog, manifest)
    assert report["summary"] == {
        "whole": {"ndcg": 1.0, "recall": 1.0, "hit_rate": 1.0},
        "passage": {"ndcg": 1.0, "recall": 1.0, "hit_rate": 1.0},
    }


def test_benchmark_via_cli(passage_catalog: Path, tmp_path: Path) -> None:
    repository = PassageRepository(passage_catalog)
    seed_id = repository.search("Seed")[0].track_id
    embedded_id = repository.search("Embedded")[0].track_id
    manifest = BenchmarkManifest.model_validate(
        {
            "name": "buried phrase",
            "k": 3,
            "cases": [
                {
                    "track_id": seed_id,
                    "beats": {"start": 0, "end": 8},
                    "matches": [{"track_id": embedded_id, "beats": {"start": 32, "end": 40}}],
                }
            ],
        }
    )
    metrics = evaluate_passages(passage_catalog, manifest)
    passage = metrics["passage"]
    assert isinstance(passage, dict)
    assert passage["recall"] == passage["localized_recall_iou_0_5"] == 1.0
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")
    response = CliRunner().invoke(
        app, ["evaluate", "passages", str(passage_catalog), str(manifest_path)]
    )
    assert response.exit_code == 0, response.output
    assert '"localized_recall_iou_0_5": 1.0' in response.output


def test_session_preserves_constraint_and_resolves_previous_results(passage_catalog: Path) -> None:
    repository = PassageRepository(passage_catalog)
    seed_id = repository.search("Seed")[0].track_id
    client = TestClient(create_app(passage_catalog))
    first = client.post(
        "/discovery/turn",
        json={
            "track_id": seed_id,
            "message": "same melody but different harmony",
        },
    )
    assert first.status_code == 200
    initial = first.json()
    assert initial["status"] == "ok"
    assert len(initial["results"]) >= 2
    assert all(hit["harmony"] <= 0.5 for hit in initial["results"])
    old_first, old_second = initial["results"][:2]
    session = {"session_id": initial["session_id"]}
    second = client.post(
        "/discovery/turn",
        json={
            **session,
            "message": "keep that constraint, exclude the first artist, and explain result 2",
        },
    )
    # A comma followed by a conjunction is common in follow-ups.
    assert second.status_code == 200
    refined = second.json()
    assert refined["status"] == "ok"
    assert refined["query"]["different_harmony"]
    assert old_first["track"]["artist"] in refined["query"]["excluded_artists"]
    assert refined["explained"] == old_second
    assert all(hit["track"]["artist"] != old_first["track"]["artist"] for hit in refined["results"])
    clarification = client.post(
        "/discovery/turn",
        json={
            **session,
            "message": "play whatever is trending",
        },
    ).json()
    assert clarification["status"] == "clarify"
    assert clarification["query"] == refined["query"]


def test_passage_endpoint_rejects_invalid_spans_and_stale_sessions(passage_catalog: Path) -> None:
    seed_id = PassageRepository(passage_catalog).search("Seed")[0].track_id
    client = TestClient(create_app(passage_catalog))
    response = client.post(
        "/passages/search",
        json={
            "track_id": seed_id,
            "beats": {"start": 0, "end": 1},
        },
    )
    assert response.status_code == 422
    assert (
        client.post(
            "/discovery/turn",
            json={"session_id": "0" * 32, "message": "search"},
        ).status_code
        == 404
    )


class FixedPlanner:
    def plan(self, turn: DiscoveryTurn, state: DiscoveryState | None) -> tuple[Plan, int]:
        assert turn.message == "Keep the tune with another performer"
        assert state is None
        return Plan(action="search", focus="melody", different_artist=True), 50


def test_replays_model_route_and_baseline_against_same_catalog(passage_catalog: Path) -> None:
    scenario = Scenario.model_validate(
        {
            "id": "other-performer",
            "category": "retention",
            "seed": "Seed",
            "turns": [
                {
                    "message": "Keep the tune with another performer",
                    "distinct_artist": True,
                    "min_hits": 1,
                },
                {"message": "Why result 1?", "explain": 1, "preserve_state": True},
                {"message": "Same melody", "distinct_artist": True, "min_hits": 1},
            ],
        }
    )
    report = evaluate_discovery(passage_catalog, [scenario], FixedPlanner())
    summary = report["summary"]
    assert isinstance(summary, dict)
    assert summary["grammar"]["scenarios_passed"] == 0
    assert summary["planner"]["scenarios_passed"] == 1
    assert summary["planner"]["retrieval_calls"] == 2
    assert summary["planner_retry"]["scenarios_passed"] == 1
    assert summary["planner_retry"]["retry_turns"] == 2
    assert summary["planner_retry"]["model_tokens"] == 50
