"""The MCP server: the tools an agent sees."""

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from .errors import Mcp2MicError
from .speaker import Speaker

INSTRUCTIONS = """\
Speak out loud into a virtual microphone. People in the user's call hear everything you
pass to `speak`, so write it the way a person talks: short sentences, no Markdown, no
code, no URLs. You cannot hear replies."""


def create_server(speaker: Speaker) -> MCPServer:
    server = MCPServer("mcp2mic", instructions=INSTRUCTIONS)

    # These are plain functions, not async ones, on purpose: the SDK runs them in
    # worker threads, so stop_speaking gets through while speak is still talking.

    @server.tool()
    def speak(text: str, voice: str | None = None) -> str:
        """Say text into the virtual microphone. Returns when it has been spoken.

        Calls made while another is speaking wait their turn. Leave voice out to use
        the default, or pass a name from list_voices.
        """
        try:
            finished = speaker.say(text, voice)
        except Mcp2MicError as error:
            raise ToolError(str(error)) from error
        return "Spoken." if finished else "Stopped before the end."

    @server.tool()
    def stop_speaking() -> str:
        """Go quiet now, and drop anything still waiting to be spoken."""
        speaker.stop()
        return "Stopped."

    @server.tool()
    def list_voices() -> list[str]:
        """List the voice names that speak accepts."""
        try:
            return speaker.engine.voices()
        except Mcp2MicError as error:
            raise ToolError(str(error)) from error

    @server.tool()
    def mic_status() -> str:
        """Check the virtual microphone, and say which one to select in the call app."""
        try:
            mic = speaker.mic()
        except Mcp2MicError as error:
            raise ToolError(str(error)) from error
        return f"Ready. In the call app, select this microphone: {mic.app_device}"

    return server
