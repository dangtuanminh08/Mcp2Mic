import threading

import numpy as np
import pytest

from mcp2mic.audio import Audio
from mcp2mic.errors import Mcp2MicError
from mcp2mic.speaker import MAX_CHARACTERS, Speaker


class FakeEngine:
    def synthesize(self, text, voice):
        return Audio(np.zeros(100, dtype=np.int16), 1000)

    def voices(self):
        return ["fake"]


class HeldMic:
    """Plays until the test releases it or the speaker is stopped."""

    app_device = "Fake"

    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.plays = 0

    def play(self, audio, stopped):
        self.plays += 1
        self.started.set()
        while not self.release.wait(0.01):
            if stopped():
                return False
        return True


def start(speaker, results):
    thread = threading.Thread(target=lambda: results.append(speaker.say("hi")))
    thread.start()
    return thread


def test_say_reports_that_it_finished():
    mic = HeldMic()
    mic.release.set()
    assert Speaker(FakeEngine(), lambda: mic).say("hi") is True


def test_stop_cancels_current_and_waiting_speech_but_not_later_speech():
    mic, results = HeldMic(), []
    speaker = Speaker(FakeEngine(), lambda: mic)
    threads = [start(speaker, results)]
    assert mic.started.wait(2)
    threads.append(start(speaker, results))
    threads[1].join(0.1)  # Let it reach the queue.

    speaker.stop()
    for thread in threads:
        thread.join(2)
    assert results == [False, False]
    assert mic.plays == 1

    mic.release.set()
    assert speaker.say("again") is True


@pytest.mark.parametrize("text", ["", "  \n", "x" * (MAX_CHARACTERS + 1)])
def test_bad_text_is_refused(text):
    with pytest.raises(Mcp2MicError):
        Speaker(FakeEngine(), HeldMic).say(text)


def test_mic_is_retried_after_a_failure():
    """Installing the driver should fix things without restarting the server."""
    attempts = []

    def open_mic():
        attempts.append(1)
        if len(attempts) == 1:
            raise Mcp2MicError("no driver")
        return HeldMic()

    speaker = Speaker(FakeEngine(), open_mic)
    with pytest.raises(Mcp2MicError):
        speaker.mic()
    assert speaker.mic().app_device == "Fake"
