"""Write the licenses of the software inside a Nuitka binary into one file.

Usage: python scripts/notices.py nuitka-report.xml THIRD_PARTY_NOTICES.txt

Nuitka's report lists the packages and the native libraries it put into the
binary. A license that is not at hand fails the build.
"""

import re
import sys
import xml.etree.ElementTree as ET
from importlib.metadata import distribution
from pathlib import Path

# Holds Doc/license.rst of CPython's source, one file for each minor version, with
# the texts that the page only links to (`literalinclude`), and one file for each
# native library that needs a text of its own
LICENSES = Path(__file__).resolve().parents[1] / "licenses"

# typer's copy of Click has its license beside the code, not in .dist-info
LICENSE_FILE = re.compile(
    r"\.dist-info/licenses/|(^|/)(LICEN[CS]E|COPYING|NOTICE)[^/]*$", re.I
)

# Libraries that Python's page covers, or whose licenses ask for no notice with
# a binary (bzip2, liblzma, SQLite, and Microsoft's C runtime)
COVERED_LIBRARY = re.compile(
    r"(lib)?(python|crypto|ssl|ffi|expat|mpdec|z|bz2|lzma|sqlite3|vcruntime)(?![a-z])",
    re.I,
)


def notices(report: Path) -> str:
    """Collect the licenses of the software in a binary.

    Args:
        report: Path to the report that Nuitka wrote with the binary.

    Returns:
        The names of the software, then the license text of each.

    Raises:
        SystemExit: If a package or a native library has no license text.
    """
    root = ET.parse(report).getroot()
    texts = {}
    for element in root.iter("distribution"):
        package = distribution(element.get("name", ""))
        files = [f for f in package.files or [] if LICENSE_FILE.search(f.as_posix())]
        if not files:
            sys.exit(f"{package.name} {package.version} has no license file")
        texts[f"{package.name} {package.version}"] = "\n\n".join(
            file.read_text(encoding="utf-8").strip() for file in files
        )

    # A library inside a package comes under that package's license, and the
    # portable file for Windows holds this program itself as a library
    libraries = {
        library.get("name", "")
        for library in root.iter("included_dll")
        if not library.get("package") and library.get("reason") != "main binary"
    }
    print("Native libraries:", *sorted(libraries))
    for library in sorted(libraries):
        if COVERED_LIBRARY.match(library):
            continue
        name = library.partition(".")[0]
        file = LICENSES / f"{name}.txt"
        if not file.is_file():
            sys.exit(f"No license text for {library}")
        texts[name] = file.read_text(encoding="utf-8")

    if root.get("mode") == "onefile" or sys.version_info >= (3, 14):
        # A portable file unpacks itself with the zstd code that Nuitka carries,
        # and Python 3.14 and later hold zstd themselves
        zstd = "nuitka/build/inline_copy/zstd/LICENSE.txt"
        texts["Zstandard"] = (
            distribution("nuitka").locate_file(zstd).read_text(encoding="utf-8")
        )
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    texts[f"Python {version}"] = (LICENSES / f"python-{version}.rst").read_text(
        encoding="utf-8"
    )

    rule = "=" * 72
    return "\n".join(
        [
            "This program holds the software below, each under its own license:\n",
            *(f"- {name}" for name in texts),
            *(
                f"\n{rule}\n{name}\n{rule}\n\n{text.strip()}"
                for name, text in texts.items()
            ),
            "",
        ]
    )


if __name__ == "__main__":
    Path(sys.argv[2]).write_text(notices(Path(sys.argv[1])), encoding="utf-8")
