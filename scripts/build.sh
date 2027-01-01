#!/bin/bash

set -eu

# The project's name, which the binary gets. The package's folder under src/
# has "_" where the name has "-".
NAME=$(uv run --locked python -c \
  "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['name'])")

MODE="${MODE:-standalone}"

SITE_PACKAGES=$(uv run --locked python -c "import sysconfig; print(sysconfig.get_path('purelib'))")
# Rich imports Pygments to color code, which this program never prints, and
# Nuitka then compiles all of its lexers and styles, more than 300 modules. Left
# are the lists of both and the lexer for Python, which a traceback uses.
# Nuitka turns link-time optimization on by itself for a program this small,
# and the compiler would then need more memory and time.
# Nuitka's self-execution guard intercepts a leading -m as Python's module
# flag, which breaks `interstellar deconstruct -m <mnemonic>`, the documented
# short form of --mnemonic. The guard protects against a compiled binary
# re-invoking itself as an interpreter, which this CLI never does.
# Nuitka would also fetch two programs without a checksum and run them in the
# build: ccache on macOS and Dependency Walker on Windows. The last two options
# keep it to the programs of uv.lock and of the machine.
uv run --locked python -m nuitka \
  --mode="${MODE}" \
  --output-filename="${NAME}" \
  --no-deployment-flag=self-execution \
  --include-data-files="$SITE_PACKAGES/shamir_mnemonic/wordlist.txt=./shamir_mnemonic/wordlist.txt" \
  --include-data-dir="$SITE_PACKAGES/mnemonic/wordlist=./mnemonic/wordlist" \
  --nofollow-import-to='pygments.lexers.[!_p]*' \
  --nofollow-import-to='pygments.lexers.p[!y]*' \
  --nofollow-import-to='pygments.lexers._[!m]*' \
  --nofollow-import-to='pygments.styles.[!_]*' \
  --lto=no \
  --report=nuitka-report.xml \
  --remove-output \
  --disable-cache=ccache \
  --experimental=force-dependencies-pefile \
  "src/${NAME//-/_}/cli.py"

# The licenses go into the folder, or beside a portable file
NOTICES=THIRD_PARTY_NOTICES.txt
if [ "${MODE}" = standalone ]; then NOTICES="cli.dist/${NOTICES}"; fi
uv run --locked python scripts/notices.py nuitka-report.xml "${NOTICES}"
