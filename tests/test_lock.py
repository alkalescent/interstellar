"""Tests for the packages uv.lock installs with the tool."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def runtime_files(lock: Path) -> dict[str, list[str]]:
    """Return the files a lock lists for each package needed at runtime."""
    packages = tomllib.loads(lock.read_text(encoding="utf-8"))["package"]
    tool = next(p for p in packages if p["name"] == "interstellar")
    names = [d["name"] for d in tool["dependencies"]]
    files: dict[str, list[str]] = {}
    while names:
        name = names.pop()
        if name in files:
            continue
        # A name has one entry per version, when platforms need different ones
        entries = [p for p in packages if p["name"] == name]
        files[name] = [
            file["url"].rsplit("/", 1)[-1]
            for entry in entries
            for file in entry.get("wheels") or [entry["sdist"]]
        ]
        for entry in entries:
            extras = entry.get("optional-dependencies", {}).values()
            for group in [entry.get("dependencies", []), *extras]:
                names += [d["name"] for d in group]
    return files


class TestRuntimePackages:
    """Tests for the packages the tool needs at runtime."""

    def test_no_compiled_library(self) -> None:
        """Test every package has only wheels that run on any platform."""
        files = runtime_files(ROOT / "uv.lock")
        assert {"mnemonic", "shamir-mnemonic", "typer"} <= files.keys()
        compiled = {
            package: names
            for package, names in files.items()
            if not all(name.endswith("-none-any.whl") for name in names)
        }
        assert not compiled
