"""Primary-melody selection, polyphony reduction, and sequence representations."""

from musegraph.features.melody.extractor import MelodyExtractionError, extract_melody
from musegraph.features.melody.models import MelodyExtractionConfig, MelodyRepresentation

__all__ = [
    "MelodyExtractionConfig",
    "MelodyExtractionError",
    "MelodyRepresentation",
    "extract_melody",
]
