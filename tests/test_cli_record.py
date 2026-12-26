"""What each of these command lines does, held to a record.

cli_record.json has the exit code, the standard output and the prompts of every
row below. A new release of the command line's parser, or another parser, can
change how an option is read, and then these tests name the command line it
changed. If a change is meant, write the record again and read its diff:

    uv run --locked python tests/test_cli_record.py

Error messages and help pages are not in the record, since the parser words
and draws many of them. test_cli.py checks the tool's own messages.
"""

from __future__ import annotations

import contextlib
import errno
import io
import json
import os
import re
import shlex
import sys
import tempfile
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from random import Random
from typing import Any, NamedTuple
from unittest.mock import patch

import pytest
import reference

import interstellar
from interstellar.cli import app
from interstellar.wallet import eth_address

RECORD = Path(__file__).with_name("cli_record.json")

# Answers at the prompt that are no text
END, INTERRUPT = "(end of input)", "(Ctrl-C)"


class Row(NamedTuple):
    """A command line, with {NAME} for one of the values below.

    typed has the answers at the prompt, and closed says that nobody reads the
    standard output any more.
    """

    arguments: str
    typed: tuple[str, ...] = ()
    closed: bool = False

    def __str__(self) -> str:
        """Name the row in the record and in the test's id."""
        parts = ["interstellar", self.arguments]
        if self.typed:
            answers = [text if text.strip() else f"'{text}'" for text in self.typed]
            parts.append(f"< {', '.join(answers)}")
        if self.closed:
            parts.append("| closed")
        return " ".join(filter(None, parts))


@cache
def _values() -> dict[str, str]:
    """Return public phrases, their shares and addresses, from the reference."""
    long, short = bytes(range(32)), bytes(range(100, 116))
    values = {
        f"ZERO{size * 3 // 4}": reference.to_phrase(bytes(size))
        for size in (16, 20, 24, 28, 32)
    }
    values |= {
        "LONG": reference.to_phrase(long),
        "SHORT": reference.to_phrase(short),
        "HALF1": reference.to_phrase(long[:16]),
        "HALF2": reference.to_phrase(long[16:]),
        "CHECKSUM": " ".join(["abandon"] * 12),
        "WORD": " ".join(["abandon"] * 11 + ["notaword"]),
        "MESSY": f" {'ABANDON   ' * 23}Art ",
    }
    for name, secret in (("A", long[:16]), ("B", long[16:]), ("C", short)):
        [shares] = reference.split(secret, [(2, 3)], Random(name))
        values |= {f"{name}{i}": str(share) for i, share in enumerate(shares, 1)}
    for name, words in [
        *((name, reference.BIP39_WORDS) for name in ("HALF1", "HALF2")),
        *((name, reference.SLIP39_WORDS) for name in ("C1", "C2")),
    ]:
        numbers = [words.index(word) + 1 for word in values[name].split()]
        values[f"{name}_DIGITS"] = " ".join(map(str, numbers))
    values["LONG_ADDRESS"] = eth_address(values["LONG"])
    values["SHORT_ADDRESS"] = eth_address(values["SHORT"])
    values["UPPER_ADDRESS"] = values["LONG_ADDRESS"].upper()
    return values


# The files each row finds in its folder
FILES = {
    "one.txt": "{LONG}\n",
    "two.txt": "{HALF1}\n{HALF2}\n",
    "comma.txt": "{HALF1}, {HALF2}\n",
    "windows.txt": "\ufeff\r\n{LONG}\r\n",
    "empty.txt": "",
    "blank.txt": "\n \n",
    "-dash.txt": "{LONG}\n",
    "shares.txt": "{A1},{A2}\n\n{B1},{B2}\n",
}

ROWS = [
    # Help, the version, and what is no command
    *map(Row, ("", "-h", "--help", "--help deconstruct")),
    *(
        Row(f"{command} {flag}")
        for command in ("deconstruct", "reconstruct", "version")
        for flag in ("-h", "--help")
    ),
    Row("deconstruct -m {LONG} --help"),
    Row("deconstruct --bogus --help"),
    Row("deconstruct -r abc --help"),
    *map(Row, ("version", "-v", "--version", "--version deconstruct", "-v --bogus")),
    Row("version", closed=True),
    *map(Row, ("version extra", "version --bogus", "deconstruct --version", "--vers")),
    *map(Row, ("deconstrct", "abandon abandon about", "--bogus", "-z")),
    Row("--mnemonic {LONG} deconstruct"),
    # The mnemonic and the format
    *(
        Row(f"deconstruct -m {{ZERO{count}}}{options}")
        for count in (12, 15, 18, 21, 24)
        for options in ("", " --digits", " -s BIP39", " -s BIP39 -d")
    ),
    Row("deconstruct --mnemonic {LONG}"),
    Row("deconstruct --mnemonic={LONG}"),
    Row("deconstruct -m{LONG}"),
    Row("deconstruct -m {MESSY}"),
    Row("deconstruct -m {SHORT} -s bip39"),
    Row("deconstruct -m {LONG} -s slip39"),
    Row("deconstruct -m {LONG} --standard=BIP39"),
    Row("deconstruct -s BIP39 -d -m {LONG}"),
    Row("deconstruct -m {LONG} -s BIP39", closed=True),
    Row("deconstruct -m {LONG} -s FOO"),
    Row("deconstruct -m {LONG} -s ''"),
    Row("deconstruct -m '   '"),
    Row("deconstruct -m {CHECKSUM}"),
    Row("deconstruct -m {WORD}"),
    Row("deconstruct -m '{ZERO12} about'"),
    Row("deconstruct -m abandon"),
    # The thresholds
    *(
        Row(f"deconstruct -m {{LONG}} -r {required} -t {total}")
        for required, total in (
            *((1, 1), (2, 2), (2, 3), (3, 5), (16, 16)),
            *((1, 2), (3, 2), (0, 3), (17, 17), (2, 17), (-1, 3)),
            *(("abc", 3), (2.5, 3), ("''", 3), ("' 3'", 3), ("+3", 3), ("3_0", 3)),
            *(("\u0663", 3), (2, "abc")),
        )
    ),
    Row("deconstruct -m {LONG} --required 3 --total 4"),
    Row("deconstruct -m {LONG} --required=2 --total=2"),
    Row("deconstruct -m {LONG} -r2 -t3"),
    Row("deconstruct -m {LONG} -s BIP39 -r 9 -t 1"),
    # Files
    Row("deconstruct -f one.txt"),
    Row("deconstruct --filename one.txt -s BIP39"),
    Row("deconstruct --filename=one.txt"),
    Row("deconstruct -f windows.txt -s BIP39"),
    Row("deconstruct -f -dash.txt -s BIP39"),
    *(
        Row(f"deconstruct -f {name}")
        for name in ("two.txt", "comma.txt", "empty.txt", "blank.txt", "bytes.bin")
    ),
    Row("deconstruct -f missing.txt"),
    Row("deconstruct -f ."),
    Row("deconstruct -f one.txt -m {LONG}"),
    # Options that are unknown, repeated, or have no value
    *(
        Row(f"deconstruct {option}")
        for option in (
            *("--mnemonic", "-m", "--filename", "-f", "--standard", "-s"),
            *("--required", "-r", "--total", "-t", "--bogus", "-z"),
        )
    ),
    Row("deconstruct --mnemonic --standard"),
    Row("deconstruct -m --help"),
    Row("deconstruct --mnem {LONG}"),
    Row("deconstruct -m {LONG} --dig"),
    Row("deconstruct -m {LONG} --bogus"),
    Row("deconstruct -m {LONG} --digits=yes"),
    Row("deconstruct -m {ZERO12} -m {LONG} -s BIP39"),
    Row("deconstruct -m {LONG} -s BIP39 -s SLIP39"),
    Row("deconstruct -m {LONG} -r 3 -r 2 -t 3"),
    Row("deconstruct -m {LONG} -d -d -s BIP39"),
    Row("deconstruct -f missing.txt -f one.txt"),
    Row("deconstruct extra"),
    Row("deconstruct --mnemonic abandon abandon about"),
    Row("deconstruct abandon abandon about"),
    Row("deconstruct -- abandon about"),
    # The prompt for a mnemonic
    Row("deconstruct", ("{LONG}",)),
    Row("deconstruct", ("{LONG}",), closed=True),
    Row("deconstruct", ("{SHORT}",)),
    Row("deconstruct -s BIP39 -d", ("{LONG}",)),
    Row("deconstruct -m ''", ("{LONG}",)),
    Row("deconstruct -f ''", ("{LONG}",)),
    Row("deconstruct", ("", "{LONG}")),
    Row("deconstruct", ("   ",)),
    Row("deconstruct", ("{CHECKSUM}",)),
    Row("deconstruct", (END,)),
    Row("deconstruct", (INTERRUPT,)),
    Row("deconstruct", ("", END)),
    # Parts
    Row("reconstruct --standard BIP39 --shares {HALF1},{HALF2}"),
    Row("reconstruct --standard=BIP39 --shares={HALF1},{HALF2}"),
    *(
        Row(f"reconstruct -s BIP39 -x {shares}")
        for shares in (
            "{HALF1},{HALF2}",
            "{HALF2},{HALF1}",
            "'{HALF1};{HALF2}'",
            "{SHORT}",
            "{CHECKSUM},{HALF2}",
        )
    ),
    Row("reconstruct -s BIP39 -d -x {HALF1_DIGITS},{HALF2_DIGITS}"),
    Row("reconstruct -s BIP39 --digits -x 0{HALF1_DIGITS},{HALF2_DIGITS}"),
    Row("reconstruct -s BIP39 -d -x '1 2 9999'"),
    Row("reconstruct -s BIP39 -x {HALF1},{HALF2} -a {LONG_ADDRESS}"),
    Row("reconstruct -s BIP39 -x {HALF2},{HALF1} --address {LONG_ADDRESS}"),
    # Shares
    Row("reconstruct --shares '{A1},{A2};{B1},{B2}'"),
    Row("reconstruct -x '{A1},{A3};{B2},{B3}'"),
    Row("reconstruct -x '{A1},{A2};{B1},{B2}' --address {LONG_ADDRESS}"),
    Row("reconstruct -x '{A1},{A2};{B1},{B2}' --address={LONG_ADDRESS}"),
    Row("reconstruct -x '{A1},{A2};{B1},{B2}' -a {UPPER_ADDRESS}"),
    Row("reconstruct -x '{B1},{B2};{A1},{A2}'"),
    Row("reconstruct -x '{B1},{B2};{A1},{A2}' -a {LONG_ADDRESS}"),
    *(
        Row(f"reconstruct -x {shares}")
        for shares in ("{C1},{C3}", "{C1}", "{C1},{C1}", "{C1},{C2},{C3}", "{A1},{C2}")
    ),
    Row("reconstruct -x {C1},{C2}", closed=True),
    Row("reconstruct -x '{C1},notaword {C2}'"),
    Row("reconstruct -x {C1_DIGITS},{C2_DIGITS} -d"),
    Row("reconstruct -d -x '1 2 3,1 9999 3'"),
    Row("reconstruct -s FOO -x {C1},{C2}"),
    Row("reconstruct -f shares.txt"),
    Row("reconstruct --filename shares.txt -a {LONG_ADDRESS}"),
    Row("reconstruct -f blank.txt"),
    Row("reconstruct -f missing.txt"),
    Row("reconstruct -f shares.txt -x {C1},{C2}"),
    *(
        Row(f"reconstruct {option}")
        for option in (
            *("--shares", "-x", "--filename", "-f", "--standard", "-s"),
            *("--address", "-a", "--bogus", "extra"),
        )
    ),
    Row("reconstruct -x {A1},{A2} -x {C1},{C2}"),
    Row("reconstruct -x {C1},{C2} -a 0x0 -a {SHORT_ADDRESS}"),
    Row("reconstruct --shares academic acid"),
    Row("reconstruct academic acid"),
    # The prompt for shares
    Row("reconstruct", ("{A1},{A2};{B1},{B2}",)),
    Row("reconstruct -x ''", ("{C1},{C2}",)),
    Row("reconstruct", ("", "{C1},{C2}")),
    Row("reconstruct", (" ; ",)),
    Row("reconstruct", (END,)),
    Row("reconstruct", (INTERRUPT,)),
]


class _ClosedPipe(io.StringIO):
    """Standard output whose reader has gone."""

    def write(self, _: str) -> int:
        raise BrokenPipeError(errno.EPIPE, "Broken pipe")


def _hide_what_changes(output: str) -> str:
    """Leave out help pages, the version, and the words of random shares."""
    if "Usage:" in output:
        return "(a help page)"
    if '"standard": "SLIP39"' in output:
        for pattern, name in ((r"[a-z]+", "words"), (r"\d+", "numbers")):
            output = re.sub(
                f'"{pattern}(?: {pattern}){{19,}}"',
                lambda match, name=name: f'"({len(match[0].split())} {name})"',
                output,
            )
    return output.replace(interstellar.__version__, "(the version)")


def run(row: Row, folder: Path) -> dict[str, Any]:
    """Run a command line in a folder of its own.

    Args:
        row: The command line.
        folder: An empty folder, which gets FILES.

    Returns:
        The row's part of the record.
    """
    values = _values()
    for name, content in FILES.items():
        (folder / name).write_bytes(content.format_map(values).encode())
    (folder / "bytes.bin").write_bytes(b"\xff\xfe\0")
    answers: Iterator[str] = iter(row.typed)
    stdout = _ClosedPipe() if row.closed else io.StringIO()
    stderr = io.StringIO()
    prompts: list[str] = []

    def answer(prompt: str = "") -> str:
        prompts.append(stderr.getvalue().rpartition("\n")[2] + prompt)
        stderr.write("\n")
        typed = next(answers)
        if typed == END:
            raise EOFError
        if typed == INTERRUPT:
            raise KeyboardInterrupt
        return typed.format_map(values)

    # The output must not depend on the width of the terminal
    environment = {"COLUMNS": "40", "NO_COLOR": "1", "TERM": "dumb"}
    arguments = [part.format_map(values) for part in shlex.split(row.arguments)]
    with (
        contextlib.chdir(folder),
        contextlib.redirect_stdout(stdout),
        contextlib.redirect_stderr(stderr),
        patch.dict(os.environ, environment),
        patch.object(sys, "excepthook"),
        patch("getpass.getpass", answer),
        pytest.raises(SystemExit) as stop,
    ):
        app(args=arguments, prog_name="interstellar")
    return {
        "exit": stop.value.code,
        "stdout": _hide_what_changes(stdout.getvalue()),
        "prompts": prompts,
    }


def _read_record() -> dict[str, Any]:
    return json.loads(RECORD.read_text(encoding="utf-8"))


def test_every_row_is_in_the_record_once() -> None:
    """Test the record and the rows name the same command lines."""
    assert [str(row) for row in ROWS] == list(_read_record())


@pytest.mark.parametrize("row", ROWS, ids=str)
def test_a_command_line_does_what_it_did(row: Row, tmp_path: Path) -> None:
    """Test one command line against its record."""
    assert run(row, tmp_path) == _read_record()[str(row)]


def _write_record() -> None:
    lines = []
    for row in ROWS:
        with tempfile.TemporaryDirectory() as folder:
            result = run(row, Path(folder))
        lines.append(f"{json.dumps(str(row))}: {json.dumps(result)}")
    text = "{\n" + ",\n".join(lines) + "\n}\n"
    RECORD.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    _write_record()
