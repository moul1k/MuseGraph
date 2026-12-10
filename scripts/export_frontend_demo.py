"""Precompute static demo scores from synthetic MIDI using the production retrievers."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from build_demo_catalog import PIECES, write_piece

from musegraph.catalog.builder import build_catalog
from musegraph.catalog.passages import PassageQuery, PassageRepository

OUTPUT = Path(__file__).resolve().parents[1] / "frontend" / "lib" / "demo-catalog.json"
ARTISTS = ("MuseGraph Lab", "Copper Ensemble", "Signal Quartet")


def main() -> None:
    """Export public-safe, reproducible data for the browser-only demo."""
    with TemporaryDirectory(dir=OUTPUT.parent) as directory:
        root = Path(directory)
        for index, (_, title, roots, melody, offset) in enumerate(PIECES):
            artist = ARTISTS[index % len(ARTISTS)]
            write_piece(root / f"{artist} - {title}.mid", roots, melody, offset)
        catalog = root / "catalog.duckdb"
        build_catalog(root, catalog, dataset="synthetic-demo")
        repo = PassageRepository(catalog)
        tracks = repo.search("", 50)
        if len(tracks) != len(PIECES):
            raise RuntimeError("Synthetic demo catalog did not index every fixture.")
        passages = {}
        similarities = {}
        for track in tracks:
            passages[track.track_id] = {
                focus: [
                    hit.model_dump(mode="json")
                    for hit in repo.retrieve(PassageQuery(track_id=track.track_id, focus=focus))
                ]
                for focus in ("melody", "harmony", "rhythm")
            }
            similarities[track.track_id] = [
                item.model_dump(mode="json")
                for item in repo.recommend(
                    [track.track_id],
                    melody_weight=1,
                    harmony_weight=0,
                    rhythm_weight=0,
                    top_k=20,
                )
            ]
    data = {
        "tracks": [track.model_dump(mode="json") for track in tracks],
        "passages": passages,
        "similarities": similarities,
    }
    OUTPUT.write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
