# AGENTS.md

## Overview

This repo is a Python CLI tool (`interstellar/`) for managing cryptocurrency mnemonics using BIP39 and SLIP39 standards: splitting, reconstruction, and Shamir secret sharing.

## CI Checks

All changes must pass these checks before merging (runs on ubuntu, macOS, and Windows):

```bash
make lint      # ruff check . && ruff format --check .
make type      # ty check src tests
make cov       # pytest with coverage (threshold enforced)
```

The coverage minimum is 90%. Write a test to hold a behavior, never only to raise the number.

Code that a person wrote stays, even when nothing calls it, and so do its tests. Commit `bdec640e8` is the last one before agents wrote code here, so everything in it is a person's. Once a month, remove code that an agent wrote and nothing uses, together with the tests that only hold it. Never prune `tests/test_compat.py` or the recorded shares of earlier releases.

## Sensitive Changes

A fault in how phrases, shares, keys, or addresses are made or read can lose somebody's money without
an error. A change to `tools.py`, `wallet.py`, `keccak.py`, how `cli.py` reads or prints a phrase, or
the packages `mnemonic` and `shamir-mnemonic` needs all of these before it merges:

- **Blind Checklist**: two AI models from different providers, neither the author, each list from the
  standard and the task alone what the change must hold and how it could fail. They do not see the
  change. The pull request answers every point.
- **Independent Implementation**: `tests/reference.py` is a second SLIP39 and BIP39, written from the
  standards' texts. It covers the changed behavior, and the lines for that come from someone who has not
  seen the change. The two must agree in both directions.
  `wallet.py` and `keccak.py` have no second version in the tests: compare a change there with another
  program's keys and addresses.
- **Known Answers**: the recorded phrases, shares, keys, and addresses from other programs and from the
  standards still pass. Damaged, missing, and mixed shares are refused. Each new test is seen to fail
  once with the fault it is for.
- **Earlier Releases**: `tests/test_compat.py` passes with its recorded shares unchanged. Every set that a
  released version printed still joins to the same words and the same address, by option, file, and
  prompt. These records are never regenerated, edited, or removed. A release that prints shares in a new
  form adds its own record beside them. The test joins them without `--address`, so a version that
  asks for `--address` before it joins two halves fails it. One half given twice is refused, and a
  24-word mnemonic whose own halves are the same words, as BIP39's 24-word test vectors are, joins
  with `--address`.
- **Recorded Inputs**: `uv.lock` pins every package by hash. The pull request names every changed test
  value, vector, and pinned package, with the reason. A test value is never changed to make a test pass.
- **Made-Up Phrases Only**: tests, reviews, and reports never hold a phrase, share, or key in use.

A version bump of either package with no change here needs the second, third, and fourth points, which CI
runs.

## Running Checks Locally

```bash
make ci DEV=1          # install deps (frozen lockfile, requires uv)
make lint              # lint + format check
make type              # type check (ty)
make test              # unit tests only
make cov               # unit tests with coverage
make smoke             # smoke tests (tests/smoke.py)
make format            # auto-fix lint + format
```

## Project Structure

- `src/interstellar/`: core CLI module (BIP39, SLIP39, CLI app)
- `tests/`: pytest unit tests and smoke tests
- `scripts/`: utility scripts (build, QR codes, version)
- `pyproject.toml`: project config, dependencies, and tool settings
- `Makefile`: build/test/lint commands

## Key Conventions

- **Package manager**: `uv` (all commands run via `uv run`)
- **Type checker**: `ty` (astral, not mypy)
- **Linter/Formatter**: `ruff`
- **Test runner**: `pytest` with `pytest-xdist` (`-n auto`) and `pytest-cov`
- **Command-line record**: if `test_cli_record.py` fails and the change is meant, run `uv run --locked python tests/test_cli_record.py` and read the diff of `tests/cli_record.json`
- **Python version**: 3.13 or later (CI tests 3.13 and 3.15, the release binaries use the one in `.python-version`)
