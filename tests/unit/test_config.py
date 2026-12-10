"""Tests for validated runtime configuration."""

import pytest
from pydantic import ValidationError

from musegraph.config import Settings


def test_log_level_is_normalized() -> None:
    assert Settings(log_level="warning").log_level == "WARNING"


def test_invalid_log_level_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Unknown log level"):
        Settings(log_level="loud")
