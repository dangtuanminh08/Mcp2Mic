# Contributing to Mcp2Mic

First pull requests are welcome here, including your first one ever. Pick an
[open issue](https://github.com/zaina1405/Mcp2Mic/issues), leave a comment so that two people
don't build the same thing, and open a pull request. If you have an idea with no issue, open
one first when it's big, and just send the pull request when it's small.

## Get it running

```sh
git clone https://github.com/zaina1405/Mcp2Mic
cd Mcp2Mic
uv sync
uv run mcp2mic doctor
uv run mcp2mic say "hello"
```

Before you push:

```sh
uv run ruff format .
uv run ruff check .
uv run pytest
```

The end-to-end tests record the virtual mic, and are skipped if you have none. CI runs them on
Linux, Windows, and macOS.

## How it fits together

| File | Job |
| --- | --- |
| `engines.py` | Text in, `Audio` out |
| `mics.py` | `Audio` in, sound on a virtual mic |
| `speaker.py` | Joins the two: taking turns, and stopping |
| `server.py` | The MCP tools |
| `cli.py` | The `mcp2mic` command |

Engines and mics don't know about each other. That is the main rule of the codebase, because
it means a new voice works on every system and a new system works with every voice.

### Add a speech engine

Write a class with two methods in `engines.py`, and add it to `ENGINES`:

```python
class MyEngine:
    def synthesize(self, text: str, voice: str | None) -> Audio: ...

    def voices(self) -> list[str]: ...
```

If it needs a new package, make that an optional extra in `pyproject.toml`, so that the basic
install stays small. Check the package's license as well: this project is Apache 2.0, so a GPL
package can't be a required dependency.

## Things that bite

- **Never print to stdout in the server.** MCP uses it for messages, and one stray `print`
  breaks the connection. For the same reason, child processes must not inherit stdin.
- **Don't fall back to the speakers.** If the virtual mic is missing, raise `Mcp2MicError` and
  say how to fix it.
- **Never put the agent's text in a command line.** Pass it through a file or stdin.

## Pull requests

Keep each one to a single change, and say how you tested it. If you tested on real hardware,
name the system and the call app, because CI can't do that part. AI tools are fine to use, but
you should understand and have run what you send.
