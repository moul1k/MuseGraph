"""MuseGraph: structure-aware music discovery research infrastructure."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("musegraph")
except PackageNotFoundError:  # pragma: no cover - source tree without installation
    __version__ = "0.1.0"

__all__ = ["__version__"]
