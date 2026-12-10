"""Pinned POP909 preparation with source work identities and provenance."""

import re
from dataclasses import dataclass
from hashlib import file_digest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

REVISION = "d83e6edba6872a704f5d3b8b32f5cb540088dae6"
ARCHIVE_URL = f"https://raw.githubusercontent.com/music-x-lab/POP909-Dataset/{REVISION}/POP909.zip"
ARCHIVE_SHA256 = "32cedcc22585eff9c090791941a0c4e5e6372daa2a11f7b04bd038f941ac32c6"
INPUT = re.compile(r"POP909/(\d{3})/(?:versions/)?(\d{3}(?:-v\d+)?)\.mid")
XLSX_NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


@dataclass(frozen=True, slots=True)
class PopRecording:
    """One source MIDI with its publisher-assigned song ID."""

    work: str
    recording: str
    canonical: bool
    title: str
    artist: str

    @property
    def filename(self) -> str:
        return f"{self.recording}.mid"

    @property
    def display_title(self) -> str:
        return self.title if self.canonical else f"{self.title} [{self.recording}]"


def _metadata(workbook: bytes) -> dict[str, tuple[str, str]]:
    # This reader is specific to the pinned index, which uses inline strings.
    with ZipFile(BytesIO(workbook)) as sheet:
        root = ElementTree.fromstring(sheet.read("xl/worksheets/sheet1.xml"))
    result = {}
    for row in root.findall("x:sheetData/x:row", XLSX_NS)[1:]:
        cells = {
            node.attrib["r"].rstrip("0123456789"): "".join(
                span.text or "" for span in node.findall(".//x:t", XLSX_NS)
            ).strip()
            for node in row.findall("x:c", XLSX_NS)
        }
        work = cells["A"]
        if not re.fullmatch(r"\d{3}", work) or work in result:
            raise ValueError("Invalid or repeated POP909 song ID in publisher metadata.")
        result[work] = (cells["B"] or work, cells["C"] or "Unknown artist")
    return result


def _verify_archive(archive: Path) -> None:
    with archive.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise ValueError("POP909 archive SHA-256 differs from the pinned release.")


def _roster(bundle: ZipFile) -> list[tuple[str, PopRecording]]:
    metadata = _metadata(bundle.read("POP909/index.xlsx"))
    recordings = []
    seen: set[str] = set()
    for member in sorted(bundle.namelist()):
        match = INPUT.fullmatch(member)
        if match is None:
            continue
        work, recording = match.groups()
        canonical = "/versions/" not in member
        if recording in seen or recording.split("-")[0] != work or canonical != (recording == work):
            raise ValueError("Inconsistent POP909 recording identity.")
        item = PopRecording(work, recording, canonical, *metadata[work])
        recordings.append((member, item))
        seen.add(recording)
    if (
        len(recordings) != 2898
        or {item.work for _, item in recordings if item.canonical} != metadata.keys()
    ):
        raise ValueError("Unexpected recording counts in the pinned POP909 archive.")
    return recordings


def read_pop909_roster(archive: Path, prepared: Path) -> tuple[PopRecording, ...]:
    """Verify a prepared corpus before rebuilding it."""
    _verify_archive(archive)
    with ZipFile(archive) as bundle:
        recordings = _roster(bundle)
        for member, item in recordings:
            path = prepared / item.filename
            if not path.is_file() or path.read_bytes() != bundle.read(member):
                raise ValueError(f"Prepared recording differs from the release: {item.filename}")
        expected = {item.filename for _, item in recordings}
        if {path.name for path in prepared.iterdir()} != expected:
            raise ValueError("Prepared POP909 directory has unexpected files.")
    return tuple(item for _, item in recordings)


def prepare_pop909(archive: Path, destination: Path) -> tuple[PopRecording, ...]:
    """Verify the source and extract only its canonical and alternate MIDI recordings."""
    _verify_archive(archive)
    if destination.exists():
        raise FileExistsError(f"POP909 destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as staging, ZipFile(archive) as bundle:
        stage = Path(staging) / "midi"
        stage.mkdir()
        recordings = _roster(bundle)
        for member, item in recordings:
            (stage / item.filename).write_bytes(bundle.read(member))
        stage.rename(destination)
    return tuple(item for _, item in recordings)
