"""Tests for the options that scripts/build.sh gives to Nuitka."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build.sh"


pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake uv is a shell script"
)


def run_build(folder: Path) -> list[list[str]]:
    """Run the script with a fake uv, and return the commands it gives to uv."""
    (folder / "pyproject.toml").write_text('[project]\nname = "interstellar"\n')
    # Runs the `uv run --locked python -c` that reads the name, and prints the rest
    uv = folder / "uv"
    uv.write_text(
        "#!/bin/bash\nshift 3\n"
        f'if [ "$1" = -c ]; then exec "{sys.executable}" "$@"; else echo "$@"; fi\n'
    )
    uv.chmod(0o755)

    result = subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=folder,
        env={
            **os.environ,
            "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}",
        },
        capture_output=True,
        text=True,
        check=True,
    )
    return [line.split() for line in result.stdout.splitlines()]


def test_downloads(tmp_path: Path) -> None:
    """Test Nuitka is told to do without the programs that it would fetch."""
    nuitka, _ = run_build(tmp_path)

    assert "--disable-cache=ccache" in nuitka
    assert "--experimental=force-dependencies-pefile" in nuitka
    assert "--assume-yes-for-downloads" not in nuitka
