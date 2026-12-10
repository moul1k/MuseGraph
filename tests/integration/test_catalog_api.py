"""Integration tests for catalog construction, search, retrieval, and HTTP schemas."""

from pathlib import Path

import mido
from fastapi.testclient import TestClient

from musegraph.api.app import create_app
from musegraph.catalog.builder import build_catalog
from musegraph.catalog.repository import CatalogRepository


def _transpose(source: Path, destination: Path, semitones: int) -> None:
    midi = mido.MidiFile(source)
    for track in midi.tracks:
        for message in track:
            if message.type in {"note_on", "note_off"}:
                message.note += semitones
    midi.save(destination)


def test_catalog_and_api_vertical_slice(
    tmp_path: Path,
    valid_midi_path: Path,
    corrupt_midi_path: Path,
) -> None:
    _transpose(valid_midi_path, tmp_path / "Transposed Study - Ada.mid", 5)
    catalog_path = tmp_path / "catalog.duckdb"

    summary = build_catalog(tmp_path, catalog_path, dataset="synthetic-test")

    assert summary.discovered == 3
    assert summary.indexed == 2
    assert summary.failed == 1
    repository = CatalogRepository(catalog_path)
    assert repository.count() == 2
    search = repository.search("Transposed")
    assert len(search) == 1

    client = TestClient(create_app(catalog_path))
    assert client.get("/health").json() == {"status": "ok", "catalog_tracks": 2}
    browse = client.get("/tracks", params={"limit": 1})
    assert browse.status_code == 200
    assert browse.json()["total_catalog_tracks"] == 2
    assert len(browse.json()["tracks"]) == 1
    response = client.get("/tracks", params={"query": "Transposed"})
    assert response.status_code == 200
    seed_id = response.json()["tracks"][0]["track_id"]

    recommendations = client.post(
        "/recommend",
        json={
            "seed_track_ids": [seed_id],
            "weights": {"melody": 0.7, "harmony": 0.2, "rhythm": 0.1},
            "top_k": 10,
        },
    )
    assert recommendations.status_code == 200
    payload = recommendations.json()
    assert len(payload["recommendations"]) == 1
    assert payload["total_catalog_tracks"] == 2
    assert 0 <= payload["recommendations"][0]["score"] <= 1


def test_api_rejects_invalid_weights_and_unknown_seed(tmp_path: Path) -> None:
    missing_client = TestClient(create_app(tmp_path / "missing.duckdb"))
    assert missing_client.get("/health").status_code == 503

    invalid = missing_client.post(
        "/recommend",
        json={"seed_track_ids": ["x"], "weights": {"melody": 0, "harmony": 0, "rhythm": 0}},
    )
    assert invalid.status_code == 422
