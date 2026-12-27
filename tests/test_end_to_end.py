"""Talks to the server over real MCP and records the virtual mic, as Discord would."""

import asyncio
import os
import subprocess
import sys
import time
from contextlib import contextmanager

import numpy as np
import pytest
from mcp import Client, StdioServerParameters

from mcp2mic.errors import Mcp2MicError
from mcp2mic.mics import open_mic

SERVER = StdioServerParameters(command=sys.executable, args=["-m", "mcp2mic"], env=dict(os.environ))


RATE = 48000


def mic_is_ready() -> bool:
    try:
        open_mic()
    except Mcp2MicError:
        return False
    return True


# Skipping suits a contributor's laptop. CI sets this so that a broken setup can't pass.
needs_mic = pytest.mark.skipif(
    "MCP2MIC_TEST_AUDIO" not in os.environ and not mic_is_ready(),
    reason="no virtual mic on this computer",
)


@contextmanager
def recording(device: str):
    """Record from a microphone, as a call app would. Yields a list of sample blocks."""
    blocks = []
    if sys.platform == "linux":
        # PortAudio can't see PulseAudio sources by name, so use Pulse's own recorder.
        command = ["parec", "--device=mcp2mic", "--format=s16le", f"--rate={RATE}", "--channels=1"]
        recorder = subprocess.Popen(command, stdout=subprocess.PIPE)
        try:
            yield blocks
        finally:
            recorder.terminate()
            blocks.append(np.frombuffer(recorder.communicate()[0], dtype="<i2"))
    else:
        import sounddevice as sd

        # Names cut off at 31 characters still match, and any audio API will do.
        index = next(
            i
            for i, d in enumerate(sd.query_devices())
            if d["max_input_channels"] > 0 and d["name"][:31] == device[:31]
        )
        with sd.InputStream(
            device=index,
            samplerate=RATE,
            channels=1,
            dtype="int16",
            callback=lambda data, *_: blocks.append(data[:, 0].copy()),
        ):
            yield blocks


def test_tools_are_listed():
    async def run():
        async with Client(SERVER) as client:
            return {tool.name for tool in (await client.list_tools()).tools}

    assert asyncio.run(run()) == {"speak", "stop_speaking", "list_voices", "mic_status"}


@needs_mic
def test_speech_reaches_the_microphone():
    async def run():
        async with Client(SERVER) as client:
            status = await client.call_tool("mic_status", {})
            device = status.content[0].text.split("microphone: ")[1]
            with recording(device) as blocks:
                await asyncio.sleep(0.5)
                result = await client.call_tool("speak", {"text": "Hello, can everyone hear me?"})
                await asyncio.sleep(0.5)
            return result, np.concatenate(blocks)

    result, heard = asyncio.run(run())
    assert result.content[0].text == "Spoken."
    seconds_of_sound = (np.abs(heard) > 1000).sum() / RATE
    assert seconds_of_sound > 0.1


@needs_mic
def test_stop_interrupts_speech():
    async def run():
        async with Client(SERVER) as client:
            text = "one two three " * 15
            speech = asyncio.create_task(client.call_tool("speak", {"text": text}))
            await asyncio.sleep(5)  # Long enough to be past synthesis and into playback.
            began = time.monotonic()
            await client.call_tool("stop_speaking", {})
            return await speech, time.monotonic() - began

    result, seconds = asyncio.run(run())
    assert result.content[0].text == "Stopped before the end."
    assert seconds < 2
