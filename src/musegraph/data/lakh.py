"""Reproducible acquisition helpers for the official Lakh MIDI mirrors."""

from __future__ import annotations

import shutil
import tarfile
from pathlib import Path
from urllib.request import urlopen

LMD_FULL_URL = "https://hog.ee.columbia.edu/craffel/lmd/lmd_full.tar.gz"
LMD_MATCHED_URL = "https://hog.ee.columbia.edu/craffel/lmd/lmd_matched.tar.gz"
LMD_FILENAMES_URL = "https://hog.ee.columbia.edu/craffel/lmd/md5_to_paths.json"


def _download(url: str, destination: Path, *, force: bool) -> Path:
    if destination.exists() and not force:
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(f"{destination.suffix}.part")
    with urlopen(url, timeout=60) as response, partial.open("wb") as output:
        shutil.copyfileobj(response, output, length=1024 * 1024)
    partial.replace(destination)
    return destination


def download_lakh(
    destination: Path,
    *,
    variant: str = "full",
    extract: bool = False,
    force: bool = False,
) -> dict[str, str]:
    """Download an official Lakh archive and filename metadata without committing data."""
    urls = {"full": LMD_FULL_URL, "matched": LMD_MATCHED_URL}
    if variant not in urls:
        raise ValueError("variant must be 'full' or 'matched'")
    archive = _download(urls[variant], destination / f"lmd_{variant}.tar.gz", force=force)
    metadata = _download(LMD_FILENAMES_URL, destination / "md5_to_paths.json", force=force)
    result = {"archive": str(archive.resolve()), "metadata": str(metadata.resolve())}
    if extract:
        extracted = destination / f"lmd_{variant}"
        extracted.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive, "r:gz") as bundle:
            bundle.extractall(extracted, filter="data")
        result["midi_directory"] = str(extracted.resolve())
    return result
