"""Ties an engine to a mic, one utterance at a time."""

import threading
from collections.abc import Callable

from .engines import Engine
from .errors import Mcp2MicError
from .mics import Mic

MAX_CHARACTERS = 2000


class Speaker:
    def __init__(self, engine: Engine, open_mic: Callable[[], Mic], voice: str | None = None):
        self.engine = engine
        self._open_mic = open_mic
        self._voice = voice
        self._mic: Mic | None = None
        self._mic_lock = threading.Lock()
        self._turn = threading.Lock()
        # stop() bumps this. Anything that started under an older number gives up,
        # which cancels the current utterance and every one still waiting its turn.
        self._generation = 0

    def mic(self) -> Mic:
        """Open the mic on first use, so that a missing driver doesn't stop the server."""
        with self._mic_lock:
            if self._mic is None:
                self._mic = self._open_mic()
            return self._mic

    def say(self, text: str, voice: str | None = None) -> bool:
        """Speak and wait. Return False if stop() cut it short."""
        if not text.strip():
            raise Mcp2MicError("There is no text to speak.")
        if len(text) > MAX_CHARACTERS:
            raise Mcp2MicError(
                f"The text has {len(text)} characters and the limit is {MAX_CHARACTERS}."
                " Split it into several calls."
            )
        generation = self._generation

        def stopped() -> bool:
            return generation != self._generation

        with self._turn:
            if stopped():
                return False
            mic = self.mic()
            audio = self.engine.synthesize(text, voice or self._voice)
            return mic.play(audio, stopped)

    def stop(self) -> None:
        self._generation += 1
