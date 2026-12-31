"""Tests for the hidden prompt, most of them in a pseudo terminal."""

from __future__ import annotations

import importlib.util
import json
import os
import select
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import pytest

from interstellar import prompt

# The first line is a valid mnemonic by itself, so losing the second would
# split another wallet without an error
FIRST = "legal winner thank year wave sausage worth useful legal winner thank yellow"
SECOND = (
    "letter advice cage absurd amount doctor acoustic avoid letter advice cage bacon"
)
PHRASE = f"{FIRST} {SECOND}"
LONG = " ".join([PHRASE] * 17)

REFUSED = "ValueError: The input has more than one line"

# Reads a line, then reports it with whether the terminal is as it was, and
# what the shell would read next
READER = """
import json, os, sys
terminal, own, report = int(sys.argv[1]), sys.argv[2], sys.argv[3]
if own == "own":
    os.login_tty(terminal)
else:
    os.setsid()
    os.dup2(terminal, 0)
import select, termios
from interstellar.prompt import read_line
before = termios.tcgetattr(0)
try:
    answer = read_line()
except (EOFError, KeyboardInterrupt, ValueError) as error:
    answer = f"{type(error).__name__}: {error}"
same = termios.tcgetattr(0) == before
left = ""
while select.select([0], [], [], 0.7)[0]:
    left += os.read(0, 100).decode()
with open(report, "w") as file:
    json.dump([answer, same, left], file)
"""

COMMAND = """
import os, sys
os.login_tty(int(sys.argv[1]))
from interstellar.cli import app
app(args=["deconstruct"], prog_name="interstellar")
"""


class Result(NamedTuple):
    """What the reader reported, and what its terminal showed."""

    answer: str
    same: bool
    left: str
    shown: str


def pasted(text: str) -> str:
    """Mark a text as a terminal with bracketed paste marks it."""
    return f"{prompt.START}{text}{prompt.END}"


def send(keys: tuple[str | float, ...], script: str, *words: str, **more: str) -> tuple:
    """Run a script in a new terminal, and type on it once it hides the input.

    Args:
        keys: Texts to send, with seconds to wait between them.
        script: Python code, which gets the number of its terminal first.
        words: More arguments for the script.
        more: Environment variables.

    Returns:
        The script's exit code and what the terminal showed.
    """
    if sys.platform == "win32":
        pytest.skip("Windows has no pseudo terminal")
    import termios

    mine, its = os.openpty()
    shown = bytearray()
    closing = threading.Event()

    def watch() -> None:
        # A program that changes its terminal waits until the output is read
        while True:
            if select.select([mine], [], [], 0.05)[0]:
                output = os.read(mine, 4096)
                if not output:
                    return
                shown.extend(output)
            elif closing.is_set():
                return

    watcher = threading.Thread(target=watch)
    watcher.start()
    try:
        program = subprocess.Popen(
            [sys.executable, "-c", script, str(its), *words],
            pass_fds=[its],
            env=os.environ | {"TERM": "xterm-256color", "NO_COLOR": "1"} | more,
        )
        end = time.monotonic() + 20
        while termios.tcgetattr(its)[3] & termios.ECHO:
            assert program.poll() is None and time.monotonic() < end
            time.sleep(0.01)
        for key in keys:
            if isinstance(key, str):
                left = key.encode()
                while left:
                    left = left[os.write(mine, left) :]
            else:
                time.sleep(key)
        code = program.wait(timeout=20)
    finally:
        closing.set()
        watcher.join()
        os.close(mine)
        os.close(its)
    return code, shown.decode()


def read(tmp_path: Path, *keys: str | float, own: str = "own", **more: str) -> Result:
    """Send keys to read_line in a terminal."""
    report = tmp_path / "report.json"
    code, shown = send(keys, READER, own, str(report), **more)
    assert code == 0
    return Result(*json.loads(report.read_text(encoding="utf-8")), shown)


@pytest.mark.parametrize(
    "keys",
    [
        (*PHRASE, "\r"),
        (pasted(PHRASE), "\r"),
        (pasted(f"{PHRASE}\r"), "\r"),
        (pasted(f"\r\n{PHRASE}\r\n"), "\r"),
        (f"{PHRASE}\r",),
        (f"{PHRASE}\n",),
        (f"{PHRASE}\r\n",),
        (pasted(FIRST), " ", pasted(SECOND), "\r"),
        (PHRASE[:40], 0.4, PHRASE[40:], 0.4, "\r"),
        ("wrong é words\x1a\x15", PHRASE, "\r"),
        (f"{FIRST} wrong \x17{SECOND}é\x7fx\b\r",),
    ],
    ids=[
        "typed",
        "pasted",
        "pasted with its line break",
        "pasted with blank lines",
        "unmarked",
        "unmarked line feed",
        "unmarked Windows line break",
        "pasted in two parts",
        "typed with pauses",
        "deleted line with Ctrl-Z",
        "deleted word and letters",
    ],
)
def test_one_line(tmp_path: Path, keys: tuple[str | float, ...]) -> None:
    """Test a line is read whole, unseen, and leaves the terminal as it was."""
    result = read(tmp_path, *keys)

    assert result[:3] == (PHRASE, True, "")
    assert result.shown == "\x1b[?2004h\x1b[?2004l"


@pytest.mark.parametrize(
    "keys",
    [
        (pasted(f"{FIRST}\r{SECOND}"), "\r"),
        (pasted(f"{FIRST}\n{SECOND}\n"), "\r"),
        (f"{prompt.START}{FIRST}\r", 0.5, f"{SECOND}{prompt.END}", "\r"),
        (f"{FIRST}\r{SECOND}",),
        (f"{FIRST}\r\n{SECOND}\r\n",),
        (f"{FIRST}\r", 0.02, f"{SECOND}\r"),
        (f"{FIRST}\r", 0.05, *(part for key in SECOND[:9] for part in (key, 0.05))),
        (f"{LONG}\r" * 12,),
    ],
    ids=[
        "pasted",
        "pasted with its line break",
        "pasted with a pause",
        "unmarked",
        "unmarked Windows line breaks",
        "unmarked with a pause",
        "unmarked with many pauses",
        "unmarked and long",
    ],
)
def test_more_lines(tmp_path: Path, keys: tuple[str | float, ...]) -> None:
    """Test more than one line is refused, and none of it reaches the shell."""
    result = read(tmp_path, *keys)

    assert result[:3] == (REFUSED, True, "")
    assert result.shown == "\x1b[?2004h\x1b[?2004l"


def test_long_line(tmp_path: Path) -> None:
    """Test a line longer than the terminal's own limit is read whole."""
    assert len(LONG) > 2500
    assert read(tmp_path, f"{LONG}\r").answer == LONG


def test_next_command(tmp_path: Path) -> None:
    """Test a command typed after the line is left for the shell."""
    assert read(tmp_path, f"{PHRASE}\r", 0.5, "ls\r")[:3] == (PHRASE, True, "ls\n")


@pytest.mark.parametrize(
    ("keys", "error"),
    [
        (("\x04",), "EOFError: "),
        (("a", "\x7f", "\x04"), "EOFError: "),
        (("legal", "\x03"), "KeyboardInterrupt: "),
        ((f"{prompt.START}legal\r\x03", 0.05, "ls\r"), "KeyboardInterrupt: "),
    ],
    ids=["Ctrl-D", "Ctrl-D after a correction", "Ctrl-C", "Ctrl-C in a paste"],
)
def test_closed(tmp_path: Path, keys: tuple[str, ...], error: str) -> None:
    """Test a closed prompt leaves the terminal as it was."""
    assert read(tmp_path, *keys)[:3] == (error, True, "")


def test_dumb_terminal(tmp_path: Path) -> None:
    """Test a terminal that would show the sequences does not get them."""
    result = read(tmp_path, f"{FIRST}\r{SECOND}\r", TERM="dumb")

    assert result == (REFUSED, True, "", "")


def test_standard_input_terminal(tmp_path: Path) -> None:
    """Test the input stays hidden when the terminal is only the standard input."""
    result = read(tmp_path, f"{PHRASE}\r", own="other")

    assert result == (PHRASE, True, "", "\x1b[?2004h\x1b[?2004l")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows reads the console")
@pytest.mark.parametrize(
    ("piped", "answer"),
    [
        (f"{PHRASE}\n", PHRASE),
        (PHRASE, PHRASE),
        (f"{FIRST}\n{SECOND}\n", "ValueError"),
        ("", "EOFError"),
    ],
)
def test_pipe(piped: str, answer: str) -> None:
    """Test a pipe is read to its end when there is no terminal."""
    script = (
        "from interstellar.prompt import read_line\n"
        "try:\n    print(read_line())\n"
        "except Exception as error:\n    print(type(error).__name__)"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        input=piped,
        capture_output=True,
        text=True,
        start_new_session=True,
        check=True,
    )

    assert result.stdout == f"{answer}\n"


@pytest.mark.parametrize(
    ("keys", "answer"),
    [
        (f"{PHRASE}\r", PHRASE),
        (f"\xe0K{PHRASE}\0;x\b\r", PHRASE),
        (f"{FIRST}\r{SECOND}\r", ValueError),
        (f"{FIRST}\r\n{SECOND}", ValueError),
        (f"{pasted(PHRASE)}\r", PHRASE),
        (f"{pasted(f'{FIRST}\r{SECOND}')}\r", ValueError),
        (f"legal\x15{PHRASE} x\x17\b\x04\r", PHRASE),
        ("legal\x03 winner\r", KeyboardInterrupt),
        ("\x04", EOFError),
    ],
    ids=[
        "line",
        "other keys",
        "lines",
        "Windows line break",
        "marked",
        "marked lines",
        "corrections",
        "Ctrl-C",
        "Ctrl-D",
    ],
)
def test_windows(
    monkeypatch: pytest.MonkeyPatch, keys: str, answer: str | type[BaseException]
) -> None:
    """Test the Windows reader with a stand-in for its console."""
    left = list(keys)
    console = SimpleNamespace(kbhit=lambda: bool(left), getwch=lambda: left.pop(0))
    monkeypatch.setitem(sys.modules, "msvcrt", console)
    monkeypatch.setattr(sys, "platform", "win32")
    spec = importlib.util.spec_from_file_location("windows_prompt", prompt.__file__)
    assert spec and spec.loader
    windows = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(windows)

    if isinstance(answer, str):
        assert windows.read_line() == answer
    else:
        with pytest.raises(answer):
            windows.read_line()
    assert not left


@pytest.mark.parametrize("keys", [pasted(f"{FIRST}\n{SECOND}\n"), f"{FIRST}\r{SECOND}"])
def test_command_refuses_two_lines(keys: str) -> None:
    """Test deconstruct makes no shares of a mnemonic's first line."""
    code, shown = send((keys, "\r"), COMMAND)

    assert code == 2
    assert "The prompt takes one line" in shown
    assert "shares" not in shown.replace("--shares", "")
    assert not any(word in shown.split() for word in PHRASE.split())


def test_command_reads_one_line() -> None:
    """Test deconstruct reads a pasted mnemonic whole."""
    code, shown = send((pasted(PHRASE), "\r"), COMMAND)

    assert code == 0
    assert "Read 24 words" in shown
    assert '"split": 2' in shown
