"""Deterministic feature hashing for low-latency catalog retrieval."""

import hashlib
import math
from collections.abc import Iterable

from musegraph.catalog.models import HARMONY_VECTOR_SIZE, MELODY_VECTOR_SIZE, RHYTHM_VECTOR_SIZE
from musegraph.features.harmony.models import HarmonyAnalysis
from musegraph.features.melody.models import MelodyRepresentation
from musegraph.features.rhythm.models import RhythmFeatures


def _hashed_vector(tokens: Iterable[str], size: int) -> tuple[float, ...]:
    values = [0.0] * size
    for token in tokens:
        index = (
            int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "big") % size
        )
        values[index] += 1.0
    norm = math.sqrt(sum(value * value for value in values))
    return tuple(value / norm for value in values) if norm else tuple(values)


def melody_vector(melody: MelodyRepresentation) -> tuple[float, ...]:
    """Hash transposition-invariant interval/contour evidence."""
    interval_tokens = [
        "i:" + ":".join(str(value) for value in melody.intervals[index : index + 3])
        for index in range(max(1, len(melody.intervals) - 2))
        if melody.intervals[index : index + 3]
    ]
    contour_tokens = [
        "c:" + ":".join(str(value) for value in melody.contour[index : index + 4])
        for index in range(max(1, len(melody.contour) - 3))
        if melody.contour[index : index + 4]
    ]
    return _hashed_vector([*interval_tokens, *contour_tokens], MELODY_VECTOR_SIZE)


def harmony_vector(harmony: HarmonyAnalysis) -> tuple[float, ...]:
    """Hash functional chord n-grams and transitions."""
    tokens = [*(f"b:{value}" for value in harmony.chord_bigrams)]
    tokens.extend(f"t:{value.source}>{value.target}" for value in harmony.transitions)
    return _hashed_vector(tokens, HARMONY_VECTOR_SIZE)


def rhythm_vector(rhythm: RhythmFeatures) -> tuple[float, ...]:
    """Hash rhythm n-grams plus quantized meter and onset-grid evidence."""
    tokens = [*(f"n:{value}" for value in rhythm.rhythmic_ngrams)]
    tokens.extend(f"p:{index}" for index, active in enumerate(rhythm.onset_pattern) if active)
    tokens.extend(
        (
            f"meter:{rhythm.numerator}/{rhythm.denominator}",
            f"density:{round(rhythm.note_density_per_beat * 4)}",
            f"sync:{round(rhythm.syncopation_proxy * 8)}",
        )
    )
    return _hashed_vector(tokens, RHYTHM_VECTOR_SIZE)
