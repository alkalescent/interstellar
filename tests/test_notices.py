"""Tests for scripts/notices.py, which writes the licenses inside a binary."""

import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "notices.py"


def run_script(
    folder: Path, mode: str = "standalone", package: str = "typer", libraries: str = ""
) -> tuple[subprocess.CompletedProcess, str]:
    """Run the script on a report like Nuitka's, and return what it wrote."""
    report = folder / "report.xml"
    report.write_text(
        f'<nuitka-compilation-report mode="{mode}">{libraries}'
        f'<distributions><distribution name="{package}" /></distributions>'
        "</nuitka-compilation-report>",
        encoding="utf-8",
    )
    output = folder / "notices.txt"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(report), str(output)],
        env={**os.environ, "PYTHONPATH": str(folder)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    return result, output.read_text(encoding="utf-8") if output.exists() else ""


class TestNotices:
    """Tests for the license texts and for what stops the build."""

    def test_texts(self, tmp_path: Path) -> None:
        """Test a folder's notices hold each package's license and Python's."""
        result, text = run_script(tmp_path)

        assert result.returncode == 0, result.stderr
        assert f"- typer {version('typer')}\n" in text
        # typer's own license, and the one of the Click code inside it
        assert "Permission is hereby granted, free of charge" in text
        assert "Copyright 2014 Pallets" in text
        assert "PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2" in text
        # Python holds zstd from 3.14 on
        assert ("For Zstandard software" in text) == (sys.version_info >= (3, 14))

    def test_portable_file(self, tmp_path: Path) -> None:
        """Test a portable file's notices hold the license of what unpacks it."""
        result, text = run_script(tmp_path, mode="onefile")

        assert result.returncode == 0, result.stderr
        assert "For Zstandard software" in text

    def test_python_pages(self) -> None:
        """Test each Python version's page holds its texts, and links to none."""
        pages = sorted((SCRIPT.parents[1] / "licenses").glob("python-*.rst"))

        assert pages
        for page in pages:
            text = page.read_text(encoding="utf-8")
            assert "include::" not in text
            assert "Thai Open Source Software Center" in text

    def test_package_without_license(self, tmp_path: Path) -> None:
        """Test a package that ships no license file stops the build."""
        info = tmp_path / "bare-1.0.dist-info"
        info.mkdir()
        (info / "METADATA").write_text("Name: bare\nVersion: 1.0\n")
        (info / "RECORD").write_text("bare.py,,\n")

        result, text = run_script(tmp_path, package="bare")

        assert result.returncode == 1
        assert "bare 1.0 has no license file" in result.stderr
        assert text == ""

    def test_native_libraries(self, tmp_path: Path) -> None:
        """Test a library outside the packages has its text, or stops the build."""
        # Python's page has the texts for libssl and libz, but not for libzstd
        known = "".join(
            f'<included_dll name="{name}" package="" />'
            for name in ("libssl.so.3", "libuuid.so.1", "libz.so.1", "libzstd.so.1")
        )
        inside = '<included_dll name="libnew.so.1" package="typer" />'
        program = '<included_dll name="cli.dll" package="" reason="main binary" />'
        outside = '<included_dll name="libnew.so.1" package="" />'

        result, text = run_script(tmp_path, libraries=known + inside + program)
        assert result.returncode == 0, result.stderr
        assert "Copyright (C) 2007 Theodore Ts'o" in text
        assert "Copyright (c) Meta Platforms, Inc." in text

        result, _ = run_script(tmp_path, libraries=known + outside)
        assert result.returncode == 1
        assert "No license text for libnew.so.1" in result.stderr
