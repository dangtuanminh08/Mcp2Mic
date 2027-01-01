"""Command line entry point. With no command, it runs the MCP server."""

import argparse
import os
import sys

from .engines import create_engine
from .errors import Mcp2MicError
from .mics import open_default_mic, open_mic
from .speaker import Speaker


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="mcp2mic", description="Let AI agents speak into a virtual microphone."
    )
    commands = parser.add_subparsers(dest="command")
    serve = commands.add_parser("serve", help="run the MCP server over stdio (the default)")
    serve.add_argument(
        "--monitor",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="play speech to the default output too (default: on)",
    )
    say = commands.add_parser("say", help="speak some text, without an agent")
    say.add_argument("text")
    say.add_argument("--voice")
    say.add_argument(
        "--monitor",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="play speech to the default output too (default: on)",
    )
    commands.add_parser("voices", help="list the voices")
    commands.add_parser("doctor", help="check that everything is set up")
    args = parser.parse_args()

    try:
        monitor = getattr(args, "monitor", None)
        if monitor is None:
            monitor = _env_monitor()
        speaker = Speaker(
            create_engine(os.environ.get("MCP2MIC_ENGINE", "system")),
            lambda: open_mic(os.environ.get("MCP2MIC_DEVICE")),
            os.environ.get("MCP2MIC_VOICE"),
            monitor=monitor,
            open_monitor=open_default_mic,
        )
        if args.command == "say":
            speaker.say(args.text, args.voice)
        elif args.command == "voices":
            print("\n".join(speaker.engine.voices()))
        elif args.command == "doctor":
            sys.exit(_doctor(speaker))
        else:
            from .server import create_server

            create_server(speaker).run()
    except Mcp2MicError as error:
        sys.exit(f"mcp2mic: {error}")
    except KeyboardInterrupt:
        sys.exit(130)


def _env_monitor() -> bool:
    value = os.environ.get("MCP2MIC_MONITOR")
    if value is None:
        return True
    if value.lower() in {"1", "true", "yes", "on"}:
        return True
    if value.lower() in {"0", "false", "no", "off"}:
        return False
    raise Mcp2MicError("MCP2MIC_MONITOR must be 1/0, true/false, yes/no, or on/off.")


def _doctor(speaker: Speaker) -> int:
    failures = 0
    checks = [
        ("Speech", lambda: f"{speaker.engine.synthesize('Testing.', None).seconds:.1f}s of audio"),
        ("Mic", lambda: f"select {speaker.mic().app_device!r} in your call app"),
    ]
    for name, check in checks:
        try:
            print(f"ok    {name}: {check()}")
        except Mcp2MicError as error:
            failures += 1
            print(f"FAIL  {name}: {error}")
    return 1 if failures else 0
