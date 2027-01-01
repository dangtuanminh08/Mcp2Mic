"""Ties an engine to a mic, one utterance at a time."""

import threading
from collections.abc import Callable, Iterable
from queue import Queue

import numpy as np

from .audio import Audio
from .engines import Engine
from .errors import Mcp2MicError
from .mics import Mic, open_default_mic

MAX_CHARACTERS = 2000
_END = object()


class Speaker:
    def __init__(
        self,
        engine: Engine,
        open_mic: Callable[[], Mic],
        voice: str | None = None,
        monitor: bool = True,
        open_monitor: Callable[[], Mic] | None = None,
    ):
        self.engine = engine
        self._open_mic = open_mic
        self._voice = voice
        self._monitor = monitor
        self._open_monitor = open_monitor or open_default_mic
        self._mic: Mic | None = None
        self._monitor_mic: Mic | None = None
        self._mic_lock = threading.Lock()
        self._monitor_lock = threading.Lock()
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

    def monitor_mic(self) -> Mic:
        """Open the default-output monitor on first use."""
        with self._monitor_lock:
            if self._monitor_mic is None:
                self._monitor_mic = self._open_monitor()
            return self._monitor_mic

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
            stream_synthesize = getattr(self.engine, "stream_synthesize", None)
            if stream_synthesize is None:
                audio = self.engine.synthesize(text, voice or self._voice)
                if self._monitor:
                    return self._play_with_monitor(mic, iter([audio]), stopped)
                return mic.play(audio, stopped)
            audios = stream_synthesize(text, voice or self._voice)
            if self._monitor:
                return self._play_with_monitor(mic, audios, stopped)
            play_stream = getattr(mic, "play_stream", None)
            if play_stream is not None:
                return play_stream(audios, stopped)
            return mic.play(_join(audios), stopped)

    def stop(self) -> None:
        self._generation += 1

    def _play_with_monitor(
        self, mic: Mic, audios: Iterable[Audio], stopped: Callable[[], bool]
    ) -> bool:
        virtual_queue: Queue[object] = Queue()
        monitor_queue: Queue[object] = Queue()
        fanout_stop = threading.Event()
        monitor = self.monitor_mic()
        errors: Queue[Exception] = Queue()

        def fanout() -> None:
            try:
                for audio in audios:
                    if stopped() or fanout_stop.is_set():
                        break
                    virtual_queue.put(audio)
                    monitor_queue.put(audio)
            except Exception as error:
                virtual_queue.put(error)
                monitor_queue.put(error)
            finally:
                virtual_queue.put(_END)
                monitor_queue.put(_END)

        fanout_thread = threading.Thread(target=fanout, daemon=True)
        fanout_thread.start()

        def play_monitor() -> None:
            try:
                monitor.play_stream(_queue_iter(monitor_queue), stopped)
            except Exception as error:
                errors.put(error)
                fanout_stop.set()
                self.stop()

        thread = threading.Thread(target=play_monitor)
        thread.start()
        try:
            play_stream = getattr(mic, "play_stream", None)
            if play_stream is not None:
                result = play_stream(_queue_iter(virtual_queue), stopped)
            else:
                result = mic.play(_join(_queue_iter(virtual_queue)), stopped)
        except Exception:
            fanout_stop.set()
            self.stop()
            raise
        finally:
            thread.join()
        if not errors.empty():
            raise errors.get()
        return result


def _queue_iter(queue: Queue[object]) -> Iterable[Audio]:
    while True:
        item = queue.get()
        if item is _END:
            return
        if isinstance(item, Exception):
            raise item
        yield item


def _join(audios: Iterable[Audio]) -> Audio:
    iterator = iter(audios)
    try:
        first = next(iterator)
    except StopIteration:
        raise Mcp2MicError("The speech engine produced no audio.") from None
    samples = [first.samples]
    samples.extend(audio.samples for audio in iterator)
    return Audio(np.concatenate(samples), first.rate)
