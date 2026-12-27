"""Runs the real speech engine of whichever system the tests are on."""

import numpy as np
import pytest

from mcp2mic.engines import create_engine
from mcp2mic.errors import Mcp2MicError


def test_system_engine_makes_sound():
    audio = create_engine("system").synthesize("Hello from the test suite.", None)
    assert audio.seconds > 0.5
    assert np.abs(audio.samples).max() > 1000


def test_text_that_looks_like_code_is_only_spoken():
    audio = create_engine("system").synthesize("--help; $(exit 1) \"quoted\" 'text' é", None)
    assert audio.seconds > 0.5


def test_listed_voice_can_be_used():
    engine = create_engine("system")
    voice = engine.voices()[0]
    assert engine.synthesize("Hello.", voice).seconds > 0.1


def test_unknown_engine_lists_the_known_ones():
    with pytest.raises(Mcp2MicError, match="system"):
        create_engine("nope")
