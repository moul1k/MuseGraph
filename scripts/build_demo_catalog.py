"""Generate copyright-free synthetic MIDI and a local web-demo catalog."""

from pathlib import Path
from typing import Annotated

import mido
import typer

from musegraph.catalog.builder import build_catalog

ROOT = Path(__file__).resolve().parents[1]
MIDI_DIR = ROOT / "data" / "demo_midi"
CATALOG_PATH = ROOT / "data" / "processed" / "catalog.duckdb"
PIECES = (
    ("MuseGraph Lab", "Ascending Arc", (0, 7, 9, 5), (60, 62, 64, 67, 65, 64, 62, 60), 0),
    ("MuseGraph Lab", "Luminous Steps", (2, 9, 11, 7), (67, 69, 71, 74, 72, 71, 69, 67), 0),
    ("MuseGraph Lab", "Minor Lantern", (9, 5, 0, 7), (69, 71, 72, 76, 74, 72, 71, 69), 0),
    ("MuseGraph Lab", "Quiet Orbit", (0, 5, 7, 0), (60, 64, 67, 64, 62, 65, 69, 67), 120),
    ("MuseGraph Lab", "Broken Compass", (0, 3, 8, 1), (60, 55, 61, 58, 66, 59, 64, 57), 0),
    ("MuseGraph Lab", "Glass Current", (5, 0, 7, 9), (65, 67, 69, 72, 71, 69, 67, 65), 240),
    ("MuseGraph Lab", "Evening Thread", (7, 2, 4, 0), (67, 66, 64, 62, 64, 67, 71, 69), 0),
    ("MuseGraph Lab", "Soft Geometry", (0, 9, 5, 7), (72, 71, 69, 67, 64, 65, 67, 60), 120),
)


def write_piece(path: Path, roots: tuple[int, ...], melody: tuple[int, ...], offset: int) -> None:
    midi = mido.MidiFile(type=1, ticks_per_beat=480)
    conductor = mido.MidiTrack()
    conductor.extend(
        [
            mido.MetaMessage("set_tempo", tempo=500_000, time=0),
            mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0),
        ]
    )
    midi.tracks.append(conductor)
    harmony = mido.MidiTrack()
    harmony.append(mido.Message("program_change", channel=0, program=0, time=0))
    for root in roots:
        pitches = (48 + root, 52 + root, 55 + root)
        for pitch in pitches:
            harmony.append(mido.Message("note_on", channel=0, note=pitch, velocity=55, time=0))
        for index, pitch in enumerate(pitches):
            harmony.append(
                mido.Message(
                    "note_off", channel=0, note=pitch, velocity=0, time=480 if index == 0 else 0
                )
            )
    midi.tracks.append(harmony)
    lead = mido.MidiTrack()
    lead.append(mido.Message("program_change", channel=1, program=73, time=offset))
    for index, pitch in enumerate(melody):
        lead.append(
            mido.Message(
                "note_on", channel=1, note=pitch, velocity=88, time=0 if index == 0 else 240
            )
        )
        lead.append(mido.Message("note_off", channel=1, note=pitch, velocity=0, time=240))
    midi.tracks.append(lead)
    midi.save(path)


def main(
    output: Annotated[Path, typer.Option("--output")] = CATALOG_PATH,
    overwrite: Annotated[bool, typer.Option("--overwrite")] = False,
) -> None:
    """Generate demo MIDI and build the selected catalog."""
    if output.exists() and not overwrite:
        raise typer.BadParameter(
            "Catalog already exists. Choose another output or pass --overwrite."
        )
    MIDI_DIR.mkdir(parents=True, exist_ok=True)
    for artist, title, roots, melody, offset in PIECES:
        write_piece(MIDI_DIR / f"{artist} - {title}.mid", roots, melody, offset)
    summary = build_catalog(
        MIDI_DIR,
        output,
        dataset="synthetic-demo",
        workers=1,
        overwrite=overwrite,
    )
    print(summary.model_dump_json(indent=2))


if __name__ == "__main__":
    typer.run(main)
