"""Common test configuration, constants, and utilities."""

import sys

import pytest

# Test constants
WORDS_24 = 24
SPLIT_PARTS = 2


@pytest.fixture(autouse=True)
def answers_from_stdin(monkeypatch: pytest.MonkeyPatch) -> None:
    """Take the prompt's answers from CliRunner's input, never from a terminal."""

    def read_line() -> str:
        line = sys.stdin.readline()
        if not line:
            raise EOFError
        return line.rstrip("\n")

    monkeypatch.setattr("interstellar.cli.read_line", read_line)


def assert_eth_addr(address: str) -> None:
    """Assert that address is a valid Ethereum address."""
    assert address.startswith("0x") and len(address) == 42
