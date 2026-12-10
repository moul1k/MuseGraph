"""Build a reproducible scale-test catalog from a pinned Lakh Clean mirror."""

from hashlib import file_digest, sha256
from pathlib import Path, PurePosixPath
from typing import Annotated
from zipfile import ZipFile

import typer

from musegraph.catalog.builder import build_catalog

REVISION = "d8f63a9e15551e038e09117c0a263214ea6cf8d1"
ARCHIVE_SHA256 = "7987cdf2d6397334f33b02364aefe2aa49db7f4d7c43fb72b64d641305b81438"


def main(
    archive: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    destination: Annotated[Path, typer.Option()] = Path("data/raw/lakh-clean/sample-midi"),
    output: Annotated[Path, typer.Option()] = Path("data/processed/lakh-clean-sample.duckdb"),
    count: Annotated[int, typer.Option(min=1, max=17256)] = 1000,
    workers: Annotated[int, typer.Option(min=1)] = 2,
) -> None:
    """Select MIDI files by a stable seeded hash of their original paths."""
    if output.exists():
        raise typer.BadParameter(f"Catalog already exists: {output}")
    with archive.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise typer.BadParameter("Lakh Clean archive differs from the pinned snapshot.")
    destination.mkdir(parents=True, exist_ok=True)
    identities: dict[str, tuple[str, str]] = {}
    with ZipFile(archive) as bundle:
        entries = [
            PurePosixPath(entry)
            for entry in bundle.namelist()
            if entry.lower().endswith((".mid", ".midi"))
        ]
        entries.sort(
            key=lambda entry: sha256(
                f"musegraph-lakh-v1/{'/'.join(entry.parts[1:])}".encode()
            ).digest()
        )
        for index, entry in enumerate(entries[:count], start=1):
            if len(entry.parts) != 4 or entry.parts[1] != "clean_midi":
                raise ValueError(f"Unexpected member layout: {entry}")
            stem = f"lakh-{index:05d}"
            path = destination / f"{stem}.mid"
            content = bundle.read(str(entry))
            if path.exists():
                if path.read_bytes() != content:
                    raise ValueError(f"Prepared MIDI conflicts with the selected sample: {path}")
            else:
                with path.open("xb") as handle:
                    handle.write(content)
            identities[stem] = (entry.stem, entry.parent.name)
    if {path.name for path in destination.iterdir()} != {f"{stem}.mid" for stem in identities}:
        raise ValueError("Prepared sample directory has unexpected files.")
    result = build_catalog(
        destination,
        output,
        dataset=f"lakh-clean-mirror:{REVISION[:7]}",
        identities=identities,
        workers=workers,
    )
    typer.echo(result.model_dump_json(indent=2))


if __name__ == "__main__":
    typer.run(main)
