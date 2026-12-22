#!/bin/bash

set -eu

# The project's name, which the binary gets. The package's folder under src/
# has "_" where the name has "-".
NAME=$(uv run --locked python -c \
  "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['name'])")

MODE="${MODE:-standalone}"

SITE_PACKAGES=$(uv run --locked python -c "import sysconfig; print(sysconfig.get_path('purelib'))")
# Nuitka's self-execution guard intercepts a leading -m as Python's module
# flag, which breaks `interstellar deconstruct -m <mnemonic>`, the documented
# short form of --mnemonic. The guard protects against a compiled binary
# re-invoking itself as an interpreter, which this CLI never does.
uv run --locked python -m nuitka \
  --mode="${MODE}" \
  --output-filename="${NAME}" \
  --no-deployment-flag=self-execution \
  --include-data-files="$SITE_PACKAGES/shamir_mnemonic/wordlist.txt=./shamir_mnemonic/wordlist.txt" \
  --include-data-dir="$SITE_PACKAGES/mnemonic/wordlist=./mnemonic/wordlist" \
  --report=nuitka-report.xml \
  --remove-output \
  --assume-yes-for-downloads \
  "src/${NAME//-/_}/cli.py"

# The licenses go into the folder, or beside a portable file
NOTICES=THIRD_PARTY_NOTICES.txt
if [ "${MODE}" = standalone ]; then NOTICES="cli.dist/${NOTICES}"; fi
uv run --locked python scripts/notices.py nuitka-report.xml "${NOTICES}"
