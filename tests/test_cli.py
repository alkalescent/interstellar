import importlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
import reference
from conftest import SPLIT_PARTS, WORDS_24, assert_eth_addr
from mnemonic import Mnemonic
from packaging.version import parse as parse_version
from shamir_mnemonic import generate_mnemonics
from test_compat import ADDRESS, ADDRESS_24, MNEMONIC, MNEMONIC_24
from typer.testing import CliRunner

import interstellar
from interstellar.cli import app
from interstellar.tools import BIP39, SLIP39

runner = CliRunner()


def plain_output(result: Any) -> str:
    """Return the output without color codes, panel borders, or line breaks."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    return " ".join(text.replace("│", " ").split())


def assert_success_with_json(result: Any) -> Any:
    """Assert command succeeded and return its JSON: a list for BIP39 parts."""
    assert result.exit_code == 0
    return json.loads(result.stdout)


class TestVersion:
    """Test the version CLI command."""

    def test_version_matches_package(self) -> None:
        """Test version prints the package version from the version file."""
        from interstellar import __version__
        from interstellar._version import __version__ as built_version

        result = runner.invoke(app, ["version"])
        assert result.exit_code == 0
        assert result.stdout.strip() == f"v{__version__}"
        assert __version__ == built_version

    def test_version_fallback_without_version_file(self) -> None:
        """Test version falls back to 0.0.0 when the version file is missing."""
        try:
            with patch.dict(sys.modules, {"interstellar._version": None}):
                importlib.reload(interstellar)
                assert interstellar.__version__ == "0.0.0"
        finally:
            importlib.reload(interstellar)

    def test_version(self) -> None:
        """Test version command returns a valid version string."""
        result = runner.invoke(app, ["version"])
        assert result.exit_code == 0
        version_str = result.stdout.strip()
        assert version_str  # Not empty
        assert version_str.startswith("v"), "Version should start with 'v'"
        # Strip 'v' prefix and validate it's a proper PEP 440 version string
        parsed = parse_version(version_str.removeprefix("v"))
        assert parsed.release, "Version must have at least one release segment"


class TestDeconstruct:
    """Test the deconstruct CLI command."""

    def setup_method(self) -> None:
        """Setup test fixtures."""
        self.bip39 = BIP39()
        self.mnemo_24 = self.bip39.generate(WORDS_24)

    def test_bip39_option(self) -> None:
        """Test BIP39 deconstruction from --mnemonic option."""
        result = runner.invoke(
            app, ["deconstruct", "--mnemonic", self.mnemo_24, "--standard", "BIP39"]
        )

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert isinstance(output, list)
        assert len(output) == SPLIT_PARTS
        assert all(item["standard"] == "BIP39" for item in output)
        assert all(
            item["eth_addr"] == self.bip39.eth(item["mnemonic"]) for item in output
        )

    def test_slip39_default(self) -> None:
        """Test SLIP39 deconstruction with default 2-of-3."""
        result = runner.invoke(app, ["deconstruct", "--mnemonic", self.mnemo_24])

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["standard"] == "SLIP39"
        assert len(output["shares"]) == SPLIT_PARTS
        assert all(len(group) == 3 for group in output["shares"])
        assert output["eth_addr"] == self.bip39.eth(self.mnemo_24)

    def test_from_file_blank_first_line(self, tmp_path: Path) -> None:
        """Test deconstruction from a file that starts with a blank line."""
        seed = tmp_path / "seed.txt"
        seed.write_text(f"\n{self.mnemo_24}\n")

        result = runner.invoke(
            app, ["deconstruct", "--filename", str(seed), "--standard", "BIP39"]
        )

        assert result.exit_code == 0
        assert len(json.loads(result.stdout)) == SPLIT_PARTS

    def test_from_file_byte_order_mark(self, tmp_path: Path) -> None:
        """Test a UTF-8 file that starts with a byte order mark is read."""
        seed = tmp_path / "seed.txt"
        seed.write_text(self.mnemo_24, encoding="utf-8-sig")

        result = runner.invoke(
            app, ["deconstruct", "--filename", str(seed), "--standard", "BIP39"]
        )

        assert result.exit_code == 0
        assert len(json.loads(result.stdout)) == SPLIT_PARTS

    def test_from_file_refuses_partial_reads(self, tmp_path: Path) -> None:
        """Test a file is refused unless it is one mnemonic on one line.

        The first 12 words of this 24-word mnemonic are valid by themselves,
        so reading part of the file would back up another wallet.
        """
        first = "abandon " * 11 + "about"
        second = "abandon " * 11 + "almost"
        assert self.bip39.mnemo.check(first)
        assert self.bip39.mnemo.check(f"{first} {second}")
        seed = tmp_path / "seed.txt"

        for text in (
            f"{first}\n{second}\n",
            f"{first}, {second}\n",
            f"{first}\n\n{first}\n",
            f"{first},\n",
        ):
            seed.write_text(text)
            result = runner.invoke(app, ["deconstruct", "--filename", str(seed)])

            assert result.exit_code == 2
            assert "one mnemonic, with all its words on one line" in plain_output(
                result
            )
            assert "abandon" not in plain_output(result)

    def test_file_name_is_not_repeated(self, tmp_path: Path) -> None:
        """Test the error for a file does not repeat a name that may be a secret."""
        words = self.mnemo_24.split()
        seed = tmp_path / "_".join(words[:4])
        seed.write_text("one,two\n")

        result = runner.invoke(app, ["deconstruct", "--filename", str(seed)])

        assert result.exit_code == 2
        assert "Check the value of --filename" in plain_output(result)
        assert "_".join(words[1:3]) not in plain_output(result)

    def test_bip39_parts_do_not_name_the_wallet(self) -> None:
        """Test the address for reconstruct --address is printed apart from the parts."""
        address = self.bip39.eth(self.mnemo_24)

        result = runner.invoke(
            app, ["deconstruct", "--mnemonic", self.mnemo_24, "--standard", "BIP39"]
        )

        assert f"--address: {address}" in result.stderr
        assert address not in result.stdout

    def test_irregular_whitespace_and_case(self) -> None:
        """Test a mnemonic with capitals and any kind of space is accepted."""
        words = self.mnemo_24.split()
        # Ideographic and no-break spaces come from phone keyboards and web pages
        messy = "  " + "\u3000".join(words[:12]).upper() + "\u00a0\t"
        messy += "  ".join(words[12:]) + " "

        result = runner.invoke(
            app, ["deconstruct", "--mnemonic", messy, "--standard", "BIP39"]
        )

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        assert [item["mnemonic"] for item in output] == parts

    def test_prompt(self) -> None:
        """Test the mnemonic is read at a hidden prompt when no option gives it."""
        result = runner.invoke(app, ["deconstruct"], input=f"{self.mnemo_24}\n")

        assert result.exit_code == 0
        assert "BIP39 mnemonic" in result.stderr
        assert "Read 24 words" in result.stderr
        assert self.mnemo_24 not in result.output
        output = json.loads(result.stdout)
        assert output["standard"] == "SLIP39"
        assert len(output["shares"]) == SPLIT_PARTS

    def test_invalid_standard(self) -> None:
        """Test deconstruction with invalid standard."""
        result = runner.invoke(
            app, ["deconstruct", "--mnemonic", self.mnemo_24, "--standard", "INVALID"]
        )

        assert result.exit_code == 2
        assert "Standard must be either" in plain_output(result)

    def test_missing_mnemonic(self) -> None:
        """Test a blank mnemonic is a usage error, and a closed prompt aborts."""
        result = runner.invoke(app, ["deconstruct", "--mnemonic", "  "])

        assert result.exit_code == 2
        assert "Mnemonic is required" in plain_output(result)
        assert runner.invoke(app, ["deconstruct"]).exit_code == 1

    def test_slip39_3of5(self) -> None:
        """Test SLIP39 deconstruction with custom 3-of-5."""
        result = runner.invoke(
            app,
            [
                "deconstruct",
                "--mnemonic",
                self.mnemo_24,
                "--required",
                "3",
                "--total",
                "5",
            ],
        )

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["standard"] == "SLIP39"
        assert len(output["shares"]) == SPLIT_PARTS
        assert all(len(group) == 5 for group in output["shares"])

    def test_slip39_5of7(self) -> None:
        """Test SLIP39 deconstruction with custom 5-of-7."""
        result = runner.invoke(
            app,
            [
                "deconstruct",
                "--mnemonic",
                self.mnemo_24,
                "--required",
                "5",
                "--total",
                "7",
            ],
        )

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["standard"] == "SLIP39"
        assert len(output["shares"]) == SPLIT_PARTS
        assert all(len(group) == 7 for group in output["shares"])

    def test_from_file(self) -> None:
        """Test deconstruction from file."""
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt") as f:
            f.write(self.mnemo_24)
            temp_file = f.name

        try:
            result = runner.invoke(
                app, ["deconstruct", "--filename", temp_file, "--standard", "BIP39"]
            )

            assert result.exit_code == 0
            output = json.loads(result.stdout)
            assert len(output) == SPLIT_PARTS
        finally:
            os.unlink(temp_file)

    def test_with_digits(self) -> None:
        """Test deconstruction with digits output."""
        result = runner.invoke(
            app, ["deconstruct", "--mnemonic", self.mnemo_24, "--digits"]
        )

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["digits"] is True
        # Verify shares contain digits
        first_share = output["shares"][0][0]
        assert all(word.isdigit() or word == " " for word in first_share)


class TestReconstruct:
    """Test the reconstruct CLI command."""

    def setup_method(self) -> None:
        """Setup test fixtures."""
        self.bip39 = BIP39()
        self.slip39 = SLIP39()
        self.mnemo_24 = self.bip39.generate(WORDS_24)

    def test_slip39_file_blank_lines(self, tmp_path: Path) -> None:
        """Test SLIP39 reconstruction from a file with blank lines."""
        group1, group2 = (
            ",".join(self.slip39.deconstruct(part, required=2, total=3)[:2])
            for part in self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        )
        shares = tmp_path / "shares.txt"
        shares.write_text(f"\n{group1}\n\n{group2}\n  \n")

        result = runner.invoke(app, ["reconstruct", "--filename", str(shares)])

        assert result.exit_code == 0
        assert json.loads(result.stdout)["mnemonic"] == self.mnemo_24

    def test_bip39_file(self, tmp_path: Path) -> None:
        """Test BIP39 reconstruction from a file with one part on each line."""
        parts = tmp_path / "parts.txt"
        parts.write_text("\n".join(self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)))

        result = runner.invoke(
            app, ["reconstruct", "--filename", str(parts), "--standard", "BIP39"]
        )

        assert result.exit_code == 0
        assert json.loads(result.stdout)["mnemonic"] == self.mnemo_24

    def test_bip39_irregular_whitespace_and_case(self) -> None:
        """Test BIP39 parts with extra spaces and capitals are accepted."""
        parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        messy = [" " + part.upper().replace(" ", "  ") for part in parts]

        result = runner.invoke(
            app,
            ["reconstruct", "--shares", ",".join(messy), "--standard", "BIP39"],
        )

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["mnemonic"] == self.mnemo_24

    def test_prompt(self) -> None:
        """Test the shares are read at a hidden prompt when no option gives them."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        shares_group1 = self.slip39.deconstruct(bip_parts[0], required=2, total=3)
        shares_group2 = self.slip39.deconstruct(bip_parts[1], required=2, total=3)
        shares_str = f"{shares_group1[0]},{shares_group1[1]};{shares_group2[0]},{shares_group2[1]}"

        result = runner.invoke(app, ["reconstruct"], input=f"{shares_str}\n")

        assert result.exit_code == 0
        assert "Shares" in result.stderr
        assert shares_group1[0] not in result.output
        output = json.loads(result.stdout)
        assert output["mnemonic"] == self.mnemo_24

    def test_address_match(self) -> None:
        """Test --address passes when the shares recover the original mnemonic."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        shares_group1 = self.slip39.deconstruct(bip_parts[0], required=2, total=3)
        shares_group2 = self.slip39.deconstruct(bip_parts[1], required=2, total=3)
        shares_str = f"{shares_group1[0]},{shares_group1[1]};{shares_group2[0]},{shares_group2[1]}"
        address = self.bip39.eth(self.mnemo_24)

        result = runner.invoke(
            app, ["reconstruct", "--shares", shares_str, "--address", address.lower()]
        )

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["mnemonic"] == self.mnemo_24
        assert output["eth_addr"] == address

    def test_warns_without_address(self) -> None:
        """Test an unchecked join warns on stderr and leaves stdout as JSON.

        The first group alone recovers a valid 12-word mnemonic, so a join
        with the second group left out needs the warning too.
        """
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        groups = [
            ",".join(self.slip39.deconstruct(part, required=2, total=3)[:2])
            for part in bip_parts
        ]

        for shares, recovered in (
            (";".join(groups), self.mnemo_24),
            (groups[0], bip_parts[0]),
        ):
            args = ["reconstruct", "--shares", shares]
            result = runner.invoke(app, args)

            assert result.exit_code == 0
            assert "Warning: no --address given" in result.stderr
            assert recovered not in result.stderr
            assert json.loads(result.stdout)["mnemonic"] == recovered

            address = self.bip39.eth(recovered)
            result = runner.invoke(app, [*args, "--address", address])

            assert result.exit_code == 0
            assert result.stderr == ""

    @pytest.mark.parametrize("order", [(1, 0), (0, 0)])
    def test_address_mismatch_groups(self, order: tuple[int, int]) -> None:
        """Test --address fails when groups are swapped or one is repeated."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        groups = [
            ",".join(self.slip39.deconstruct(part, required=2, total=3)[:2])
            for part in bip_parts
        ]
        shares_str = ";".join(groups[index] for index in order)
        address = self.bip39.eth(self.mnemo_24)

        result = runner.invoke(
            app, ["reconstruct", "--shares", shares_str, "--address", address]
        )

        assert result.exit_code == 2
        assert "does not derive --address" in plain_output(result)
        wrong = self.bip39.reconstruct([bip_parts[index] for index in order])
        assert wrong not in plain_output(result)

    def test_address_mismatch_swapped_parts(self) -> None:
        """Test --address fails when BIP39 parts are swapped."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        address = self.bip39.eth(self.mnemo_24)

        result = runner.invoke(
            app,
            [
                "reconstruct",
                "--shares",
                f"{bip_parts[1]},{bip_parts[0]}",
                "--standard",
                "BIP39",
                "--address",
                address,
            ],
        )

        assert result.exit_code == 2
        assert "does not derive --address" in plain_output(result)

    @pytest.mark.parametrize("kind", ["group", "other split", "part", "digits"])
    def test_same_half_twice(self, kind: str) -> None:
        """Test one half given twice is refused, and no mnemonic is printed.

        The join would be a valid mnemonic of another wallet. The half can come
        as the same group, as a second set of shares of that half, or as the
        same BIP39 part, in words or digits.
        """
        half = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)[0]
        args = ["reconstruct"]
        if kind in ("group", "other split"):
            sets = [self.slip39.deconstruct(half, required=2, total=3)[:2]]
            sets.append(sets[0] if kind == "group" else self.slip39.deconstruct(half))
            shares = ";".join(",".join(shares[:2]) for shares in sets)
        else:
            shares = f"{half},{half}"
            args += ["--standard", "BIP39"]
            if kind == "digits":
                numbers = " ".join(str(self.bip39.map[w]) for w in half.split())
                shares = f"{numbers},{numbers}"
                args.append("--digits")

        result = runner.invoke(app, [*args, "--shares", shares])

        assert result.exit_code == 2
        assert result.stdout == ""
        assert "the same half of the mnemonic" in plain_output(result)
        assert half not in plain_output(result)
        assert self.bip39.reconstruct([half, half]) not in plain_output(result)

    @pytest.mark.parametrize("standard", ["SLIP39", "BIP39"])
    def test_equal_halves_need_the_address(self, standard: str) -> None:
        """Test a mnemonic whose halves are the same words joins with --address."""
        deconstructed = runner.invoke(
            app, ["deconstruct", "--mnemonic", MNEMONIC_24, "--standard", standard]
        )
        output = assert_success_with_json(deconstructed)
        if standard == "SLIP39":
            shares = ";".join(",".join(group[:2]) for group in output["shares"])
        else:
            shares = ",".join(part["mnemonic"] for part in output)
        args = ["reconstruct", "--standard", standard, "--shares", shares]

        assert runner.invoke(app, args).exit_code == 2
        result = runner.invoke(app, [*args, "--address", ADDRESS_24])

        assert assert_success_with_json(result)["mnemonic"] == MNEMONIC_24
        assert result.stderr == ""

    def test_invalid_standard(self) -> None:
        """Test reconstruction with invalid standard."""
        result = runner.invoke(
            app, ["reconstruct", "--shares", "dummy", "--standard", "INVALID"]
        )

        assert result.exit_code == 2
        assert "Standard must be either" in plain_output(result)

    def test_missing_shares(self, tmp_path: Path) -> None:
        """Test a blank file is a usage error, and a closed prompt aborts."""
        blank = tmp_path / "blank.txt"
        blank.write_text("\n  \n")

        result = runner.invoke(app, ["reconstruct", "--filename", str(blank)])

        assert result.exit_code == 2
        assert "Shares are required" in plain_output(result)
        assert runner.invoke(app, ["reconstruct"]).exit_code == 1

    @pytest.mark.parametrize(
        ("standard", "limit", "place"),
        [("SLIP39", 1024, "group 1, share 2"), ("BIP39", 2048, "part 2")],
    )
    def test_invalid_digit(self, standard: str, limit: int, place: str) -> None:
        """Test an invalid digit is refused by its place, without echoing it."""
        for typo in ("0", str(limit + 1), "abc", "1_2", "+3", "\u0663"):
            args = ["reconstruct", "--digits", "--standard", standard]
            result = runner.invoke(app, [*args, "--shares", f"1 2 3,1 {typo} 3"])

            assert result.exit_code == 2
            output = plain_output(result)
            assert (
                f"Invalid {standard} digit at {place}, word 2. "
                f"Must be an integer from 1 to {limit}." in output
            )
            assert typo == "0" or typo not in output

    def test_digits_with_leading_zeros(self) -> None:
        """Test digits padded to one width, as stamped on a plate, are read."""
        part = self.bip39.generate(12)
        padded = " ".join(f"{self.bip39.map[word]:04}" for word in part.split())

        result = runner.invoke(
            app,
            ["reconstruct", "--digits", "--standard", "BIP39", "--shares", padded],
        )

        assert result.exit_code == 0
        assert json.loads(result.stdout)["mnemonic"] == part

    @pytest.mark.parametrize("standard", ["SLIP39", "slip39"])
    def test_padded_share_file(self, tmp_path: Path, standard: str) -> None:
        """Test recovery from a Windows file with spaced, padded digit shares."""
        shares = SLIP39().deconstruct(MNEMONIC)[:2]
        digits = [
            "  ".join(
                f"{reference.SLIP39_WORDS.index(word) + 1:04}" for word in share.split()
            )
            for share in shares
        ]
        backup = tmp_path / "shares.txt"
        backup.write_bytes(f"\ufeff\r\n{digits[0]},\t{digits[1]}\r\n".encode())

        result = runner.invoke(
            app,
            [
                "reconstruct",
                "--filename",
                str(backup),
                "--digits",
                "--standard",
                standard,
                "--address",
                ADDRESS,
            ],
        )

        recovered = assert_success_with_json(result)
        assert recovered["mnemonic"] == MNEMONIC

    def test_slip39_file(self) -> None:
        """Test SLIP39 reconstruction from file."""
        # Create shares
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        shares_group1 = self.slip39.deconstruct(bip_parts[0], required=2, total=3)
        shares_group2 = self.slip39.deconstruct(bip_parts[1], required=2, total=3)

        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt") as f:
            f.write(f"{shares_group1[0]},{shares_group1[1]}\n")
            f.write(f"{shares_group2[0]},{shares_group2[1]}\n")
            temp_file = f.name

        try:
            result = runner.invoke(app, ["reconstruct", "--filename", temp_file])

            assert result.exit_code == 0
            output = json.loads(result.stdout)
            assert output["standard"] == "BIP39"
            assert output["mnemonic"] == self.mnemo_24
            assert output["required"] == 2
            assert_eth_addr(output.get("eth_addr"))
            # Note: total cannot be reliably inferred from shares (not encoded in SLIP39)
            # It returns group_count which is 1 in our scheme
        finally:
            os.unlink(temp_file)

    def test_slip39_option(self) -> None:
        """Test SLIP39 reconstruction from --shares option."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        shares_group1 = self.slip39.deconstruct(bip_parts[0], required=2, total=3)
        shares_group2 = self.slip39.deconstruct(bip_parts[1], required=2, total=3)

        shares_str = f"{shares_group1[0]},{shares_group1[1]};{shares_group2[0]},{shares_group2[1]}"

        result = runner.invoke(app, ["reconstruct", "--shares", shares_str])

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["standard"] == "BIP39"
        assert output["mnemonic"] == self.mnemo_24
        assert_eth_addr(output.get("eth_addr"))

    def test_with_digits(self) -> None:
        """Test reconstruction with digits input."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        shares_group1 = self.slip39.deconstruct(bip_parts[0], required=2, total=3)
        shares_group2 = self.slip39.deconstruct(bip_parts[1], required=2, total=3)

        # Convert to digits
        digit_shares_g1 = [
            " ".join(str(self.slip39.map[word]) for word in share.split())
            for share in shares_group1[:2]
        ]
        digit_shares_g2 = [
            " ".join(str(self.slip39.map[word]) for word in share.split())
            for share in shares_group2[:2]
        ]

        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt") as f:
            f.write(f"{digit_shares_g1[0]},{digit_shares_g1[1]}\n")
            f.write(f"{digit_shares_g2[0]},{digit_shares_g2[1]}\n")
            temp_file = f.name

        try:
            result = runner.invoke(
                app, ["reconstruct", "--filename", temp_file, "--digits"]
            )

            assert result.exit_code == 0
            output = json.loads(result.stdout)
            assert output["mnemonic"] == self.mnemo_24
            assert output["digits"] is True
            assert_eth_addr(output.get("eth_addr"))
        finally:
            os.unlink(temp_file)


class TestRoundtrip:
    """Test full roundtrip: deconstruct -> reconstruct."""

    def setup_method(self) -> None:
        """Setup test fixtures."""
        self.bip39 = BIP39()
        self.mnemo_24 = self.bip39.generate(WORDS_24)

    @pytest.mark.parametrize("digits", [False, True])
    @pytest.mark.parametrize("standard", ["SLIP39", "BIP39"])
    @pytest.mark.parametrize("words", [12, 15, 18, 21, 24])
    def test_every_word_count(self, words: int, standard: str, digits: bool) -> None:
        """Test each mnemonic length returns whole, in both formats."""
        mnemo = self.bip39.generate(words)
        flags = ["--standard", standard] + (["--digits"] if digits else [])
        split = SPLIT_PARTS if words == WORDS_24 else 1

        output = assert_success_with_json(
            runner.invoke(app, ["deconstruct", "--mnemonic", mnemo, *flags])
        )
        if standard == "SLIP39":
            assert output["split"] == len(output["shares"]) == split
            assert output["digits"] is digits
            shares = ";".join(",".join(group[:2]) for group in output["shares"])
        else:
            assert len(output) == split
            assert all(part["digits"] is digits for part in output)
            shares = ",".join(part["mnemonic"] for part in output)
        assert re.fullmatch(r"[\d ,;]+" if digits else r"[a-z ,;]+", shares)

        output = assert_success_with_json(
            runner.invoke(app, ["reconstruct", "--shares", shares, *flags])
        )
        assert output["standard"] == "BIP39"
        assert output["mnemonic"] == mnemo
        assert output["eth_addr"] == self.bip39.eth(mnemo)
        assert output["digits"] is digits

    @pytest.mark.parametrize(
        ("required", "total"), [(1, 1), (2, 2), (2, 3), (3, 5), (5, 7), (16, 16)]
    )
    def test_thresholds(self, required: int, total: int) -> None:
        """Test M-of-N splits, from the smallest to the largest."""
        options = ["--required", str(required), "--total", str(total)]
        output = assert_success_with_json(
            runner.invoke(app, ["deconstruct", "--mnemonic", self.mnemo_24, *options])
        )
        assert [len(group) for group in output["shares"]] == [total, total]

        shares = ";".join(",".join(group[:required]) for group in output["shares"])
        output = assert_success_with_json(
            runner.invoke(app, ["reconstruct", "--shares", shares])
        )
        assert output["mnemonic"] == self.mnemo_24
        assert output["required"] == required

    def test_file_based(self, tmp_path: Path) -> None:
        """Test full roundtrip using files for both operations."""
        seed = tmp_path / "seed.txt"
        seed.write_text(self.mnemo_24)
        output = assert_success_with_json(
            runner.invoke(app, ["deconstruct", "--filename", str(seed)])
        )

        shares = tmp_path / "shares.txt"
        shares.write_text("\n".join(",".join(group[:2]) for group in output["shares"]))
        output = assert_success_with_json(
            runner.invoke(app, ["reconstruct", "--filename", str(shares)])
        )
        assert output["mnemonic"] == self.mnemo_24

    def test_default_2of3(self) -> None:
        """Test full roundtrip with default 2-of-3 threshold."""
        # Deconstruct
        result = runner.invoke(app, ["deconstruct", "--mnemonic", self.mnemo_24])

        assert result.exit_code == 0
        decon_output = json.loads(result.stdout)

        # Extract 2 shares from each group
        shares_str = f"{decon_output['shares'][0][0]},{decon_output['shares'][0][1]};"
        shares_str += f"{decon_output['shares'][1][0]},{decon_output['shares'][1][1]}"

        # Reconstruct
        result = runner.invoke(app, ["reconstruct", "--shares", shares_str])

        assert result.exit_code == 0
        recon_output = json.loads(result.stdout)

        # Verify roundtrip
        assert recon_output["mnemonic"] == self.mnemo_24
        assert recon_output["required"] == 2
        assert_eth_addr(recon_output.get("eth_addr"))

    def test_3of5(self) -> None:
        """Test full roundtrip with 3-of-5 threshold."""
        # Deconstruct
        result = runner.invoke(
            app,
            [
                "deconstruct",
                "--mnemonic",
                self.mnemo_24,
                "--required",
                "3",
                "--total",
                "5",
            ],
        )

        assert result.exit_code == 0
        decon_output = json.loads(result.stdout)

        # Extract 3 shares from each group
        shares_str = f"{decon_output['shares'][0][0]},{decon_output['shares'][0][1]},{decon_output['shares'][0][2]};"
        shares_str += f"{decon_output['shares'][1][0]},{decon_output['shares'][1][1]},{decon_output['shares'][1][2]}"

        # Reconstruct
        result = runner.invoke(app, ["reconstruct", "--shares", shares_str])

        assert result.exit_code == 0
        recon_output = json.loads(result.stdout)

        # Verify roundtrip and auto-detected thresholds
        assert recon_output["mnemonic"] == self.mnemo_24
        assert recon_output["required"] == 3
        assert_eth_addr(recon_output.get("eth_addr"))

    def test_5of7(self) -> None:
        """Test full roundtrip with 5-of-7 threshold."""
        # Deconstruct
        result = runner.invoke(
            app,
            [
                "deconstruct",
                "--mnemonic",
                self.mnemo_24,
                "--required",
                "5",
                "--total",
                "7",
            ],
        )

        assert result.exit_code == 0
        decon_output = json.loads(result.stdout)

        # Extract 5 shares from each group
        shares_str = (
            ",".join(decon_output["shares"][0][:5])
            + ";"
            + ",".join(decon_output["shares"][1][:5])
        )

        # Reconstruct
        result = runner.invoke(app, ["reconstruct", "--shares", shares_str])

        assert result.exit_code == 0
        recon_output = json.loads(result.stdout)

        # Verify roundtrip and auto-detected thresholds
        assert recon_output["mnemonic"] == self.mnemo_24
        assert recon_output["required"] == 5
        assert_eth_addr(recon_output.get("eth_addr"))

    def test_bip39_only(self) -> None:
        """Test BIP39-only roundtrip (no SLIP39)."""
        # Deconstruct to BIP39
        result = runner.invoke(
            app, ["deconstruct", "--mnemonic", self.mnemo_24, "--standard", "BIP39"]
        )

        assert result.exit_code == 0
        decon_output = json.loads(result.stdout)
        assert isinstance(decon_output, list)
        assert len(decon_output) == 2

        # Create file with BIP39 parts (one per line for get_mnemos)
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt") as f:
            f.write(f"{decon_output[0]['mnemonic']}\n")
            f.write(f"{decon_output[1]['mnemonic']}\n")
            temp_file = f.name

        try:
            # Reconstruct from BIP39
            result = runner.invoke(
                app, ["reconstruct", "--filename", temp_file, "--standard", "BIP39"]
            )

            assert result.exit_code == 0
            recon_output = json.loads(result.stdout)

            # Verify roundtrip
            assert recon_output["mnemonic"] == self.mnemo_24
        finally:
            os.unlink(temp_file)

    def test_bip39_with_digits(self) -> None:
        """Test BIP39-only roundtrip with digits mode."""
        # Deconstruct to BIP39 with digits
        result = runner.invoke(
            app,
            [
                "deconstruct",
                "--mnemonic",
                self.mnemo_24,
                "--standard",
                "BIP39",
                "--digits",
            ],
        )

        assert result.exit_code == 0
        decon_output = json.loads(result.stdout)
        assert isinstance(decon_output, list)
        assert len(decon_output) == 2
        assert decon_output[0]["digits"] is True
        assert decon_output[1]["digits"] is True
        # Verify mnemonics are in digit format (space-separated numbers)
        first_mnemonic = decon_output[0]["mnemonic"]
        assert all(char.isdigit() or char == " " for char in first_mnemonic)

        # Create file with BIP39 digit parts (one per line)
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt") as f:
            f.write(f"{decon_output[0]['mnemonic']}\n")
            f.write(f"{decon_output[1]['mnemonic']}\n")
            temp_file = f.name

        try:
            # Reconstruct from BIP39 digits
            result = runner.invoke(
                app,
                [
                    "reconstruct",
                    "--filename",
                    temp_file,
                    "--standard",
                    "BIP39",
                    "--digits",
                ],
            )

            assert result.exit_code == 0
            recon_output = json.loads(result.stdout)

            # Verify roundtrip
            assert recon_output["mnemonic"] == self.mnemo_24
            assert recon_output["digits"] is True
        finally:
            os.unlink(temp_file)

    def test_with_digits(self) -> None:
        """Test full roundtrip with digits mode."""
        # Deconstruct with digits
        result = runner.invoke(
            app, ["deconstruct", "--mnemonic", self.mnemo_24, "--digits"]
        )

        assert result.exit_code == 0
        decon_output = json.loads(result.stdout)
        assert decon_output["digits"] is True

        # Create file with digit shares
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt") as f:
            f.write(f"{decon_output['shares'][0][0]},{decon_output['shares'][0][1]}\n")
            f.write(f"{decon_output['shares'][1][0]},{decon_output['shares'][1][1]}\n")
            temp_file = f.name

        try:
            # Reconstruct with digits
            result = runner.invoke(
                app, ["reconstruct", "--filename", temp_file, "--digits"]
            )

            assert result.exit_code == 0
            recon_output = json.loads(result.stdout)

            # Verify roundtrip
            assert recon_output["mnemonic"] == self.mnemo_24
            assert recon_output["digits"] is True
            assert_eth_addr(recon_output.get("eth_addr"))
        finally:
            os.unlink(temp_file)


class TestErrors:
    """Test that errors name the problem without printing the input."""

    def setup_method(self) -> None:
        """Setup test fixtures."""
        self.bip39 = BIP39()
        self.slip39 = SLIP39()
        self.mnemo_24 = self.bip39.generate(WORDS_24)

    def test_tracebacks_hide_locals(self) -> None:
        """Test an unforeseen error's traceback leaves out the mnemonic.

        Typer's traceback prints each frame's local variables unless the app
        turns that off, and here the locals hold the mnemonic. CliRunner never
        reaches Typer's traceback printer, so the CLI runs in a subprocess.
        """
        script = (
            "import sys\n"
            "from interstellar.cli import app\n"
            "from interstellar.tools import BIP39\n"
            "def fail(*args, **kwargs):\n"
            "    raise RuntimeError('unforeseen failure')\n"
            "BIP39.deconstruct = fail\n"
            "app(['deconstruct', '--mnemonic', sys.argv[1]], prog_name='interstellar')\n"
        )
        standard = {"TYPER_STANDARD_TRACEBACK", "_TYPER_STANDARD_TRACEBACK"}
        env = {k: v for k, v in os.environ.items() if k not in standard}
        # Typer's own traceback, uncolored and unwrapped, so a printed local
        # appears as one string
        env |= {
            "_TYPER_FORCE_DISABLE_TERMINAL": "1",
            "TERMINAL_WIDTH": "500",
            "PYTHONIOENCODING": "utf-8",
        }

        result = subprocess.run(
            [sys.executable, "-c", script, self.mnemo_24],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )

        assert result.returncode == 1
        assert "unforeseen failure" in result.stderr
        # A local's value prints cut to 80 characters, so check the start
        assert " ".join(self.mnemo_24.split()[:3]) not in result.stderr

    @pytest.mark.parametrize(
        ("command", "option"),
        [("deconstruct", "--mnemonic"), ("reconstruct", "--shares")],
    )
    def test_missing_quotes(self, command: str, option: str) -> None:
        """Test words outside an option are refused without repeating them."""
        words = self.mnemo_24.split()

        for args in ([option, *words], words):
            result = runner.invoke(app, [command, *args])

            assert result.exit_code == 2
            output = plain_output(result)
            assert "Put quotes around the whole value" in output
            assert "at a hidden prompt" in output
            assert " ".join(words[1:4]) not in output

    @pytest.mark.parametrize(
        ("command", "option"),
        [("deconstruct", "--mnemonic"), ("reconstruct", "--shares")],
    )
    def test_two_inputs(self, tmp_path: Path, command: str, option: str) -> None:
        """Test a file next to typed words is refused, and not ignored."""
        file = tmp_path / "words.txt"
        file.write_text(self.mnemo_24, encoding="utf-8")

        result = runner.invoke(
            app, [command, option, self.mnemo_24, "--filename", str(file)]
        )

        assert result.exit_code == 2
        assert f"Give only one of {option} and --filename" in plain_output(result)

    @pytest.mark.parametrize(
        ("args", "problem"),
        [
            ([MNEMONIC], "No such command"),
            ([f" {MNEMONIC}"], "No such command"),
            (MNEMONIC.split(), "No such command"),
            (["deconstruct", "--filename", MNEMONIC], "Check the value of --filename"),
            # Longer than any file's name can be
            (
                ["reconstruct", "--filename", MNEMONIC * 3],
                "Check the value of --filename",
            ),
        ],
    )
    def test_misplaced_mnemonic(self, args: list[str], problem: str) -> None:
        """Test a mnemonic without a command, or as a file's name, is not repeated."""
        result = runner.invoke(app, args)

        assert result.exit_code == 2
        assert problem in plain_output(result)
        assert "abandon" not in plain_output(result)

    def test_completion_after_an_unknown_command(self) -> None:
        """Test shell completion gets no error for a name that does not exist."""
        env = {
            "_INTERSTELLAR_COMPLETE": "complete_zsh",
            "_TYPER_COMPLETE_ARGS": "interstellar unknown --",
        }

        result = runner.invoke(app, prog_name="interstellar", env=env)

        assert "No such command" not in plain_output(result)
        assert "--version" in plain_output(result)

    def test_invalid_thresholds(self) -> None:
        """Test thresholds SLIP39 cannot split fail before splitting."""
        for required, total in (("3", "2"), ("0", "3"), ("1", "3"), ("2", "17")):
            result = runner.invoke(
                app,
                [
                    "deconstruct",
                    "--mnemonic",
                    self.mnemo_24,
                    "--required",
                    required,
                    "--total",
                    total,
                ],
            )

            assert result.exit_code == 2
            assert "--required and --total must be" in plain_output(result)
            assert self.mnemo_24 not in plain_output(result)

    def test_unreadable_files(self, tmp_path: Path) -> None:
        """Test a file that is not UTF-8 text is refused by both commands."""
        utf_16 = tmp_path / "utf-16.txt"
        utf_16.write_text(self.mnemo_24, encoding="utf-16")

        for command in ("deconstruct", "reconstruct"):
            for path in (utf_16, tmp_path):
                result = runner.invoke(app, [command, "--filename", str(path)])

                assert result.exit_code == 2
                assert "Cannot read a UTF-8 text file" in plain_output(result)

            missing = str(tmp_path / "missing.txt")
            result = runner.invoke(app, [command, "--filename", missing])

            assert result.exit_code == 2
            assert "File not found" in plain_output(result)

    def test_invalid_mnemonic(self) -> None:
        """Test a bad checksum or another language fails, printing no mnemonic."""
        start = self.mnemo_24.rsplit(" ", 1)[0]
        bad_checksum = next(
            mnemonic
            for mnemonic in (f"{start} {word}" for word in self.bip39.words)
            if not self.bip39.mnemo.check(mnemonic)
        )
        japanese = Mnemonic("japanese").generate(128)

        for mnemonic in (bad_checksum, japanese):
            result = runner.invoke(app, ["deconstruct", "--mnemonic", mnemonic])

            assert result.exit_code == 2
            output = plain_output(result)
            assert "Invalid BIP39 mnemonic" in output
            assert " ".join(mnemonic.split()[:3]) not in output

    def test_mistyped_share(self) -> None:
        """Test a mistyped share word fails without printing the shares."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        group1 = self.slip39.deconstruct(bip_parts[0], required=2, total=3)
        group2 = self.slip39.deconstruct(bip_parts[1], required=2, total=3)
        typo = group2[0].split()
        typo[5] = "notaword"
        shares_str = f"{group1[0]},{group1[1]};{' '.join(typo)},{group2[1]}"

        result = runner.invoke(app, ["reconstruct", "--shares", shares_str])

        assert result.exit_code == 2
        assert "The shares in group 2 do not recover" in plain_output(result)
        assert "notaword" not in plain_output(result)
        assert group2[1] not in plain_output(result)

    def test_wrong_set_of_shares(self) -> None:
        """Test shares that are missing, extra, or mixed up fail by group.

        A separator with nothing after it is refused as well: it can stand for
        a group that was left out, and the first group alone recovers a valid
        12-word mnemonic.
        """
        first, second = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        a1, a2, a3 = self.slip39.deconstruct(first, required=2, total=3)
        b1, b2, _ = self.slip39.deconstruct(second, required=2, total=3)
        other_split = self.slip39.deconstruct(first, required=2, total=3)[1]

        for shares, group in (
            (f"{a1};{b1},{b2}", 1),
            (f"{a1},{a2},{a3};{b1},{b2}", 1),
            (f"{a1},{a1};{b1},{b2}", 1),
            (f"{a1},{other_split};{b1},{b2}", 1),
            (f"{a1},{a2};{b1},{a3}", 2),
            (f"{a1},{a2};{b1},{b2},", 2),
            (f"{a1},{a2};", 2),
            (f"{a1},{a2};{b1},{b2};", 3),
        ):
            result = runner.invoke(app, ["reconstruct", "--shares", shares])

            assert result.exit_code == 2
            output = plain_output(result)
            assert f"The shares in group {group} do not recover" in output
            assert "exactly the required number of different shares" in output
            assert not any(
                share in output for share in (a1, a2, a3, b1, b2, other_split)
            )

    def test_needed_shares(self) -> None:
        """Test the error says how many shares the group itself needs."""
        first, second = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        a1, a2, a3, *_ = self.slip39.deconstruct(first, required=3, total=5)
        b1, *_ = self.slip39.deconstruct(second, required=2, total=3)

        for shares, needed in (
            (f"{a1},{a2}", "this group needs 3"),
            (f"{a1},{a2},{a3};{b1}", "this group needs 2"),
            # An unreadable group must not get the number of the one before it
            (f"{a1},{a2},{a3};", "2 for 2-of-3"),
        ):
            result = runner.invoke(app, ["reconstruct", "--shares", shares])

            assert result.exit_code == 2
            assert f"different shares ({needed})" in plain_output(result)

    def test_secret_of_another_size(self) -> None:
        """Test another tool's shares are refused if no mnemonic fits them."""
        shares = generate_mnemonics(1, [(2, 3)], bytes(range(18)))[0]

        result = runner.invoke(app, ["reconstruct", "--shares", ",".join(shares[:2])])

        assert result.exit_code == 2
        assert "The secret in group 1 is not the size of a BIP39" in plain_output(
            result
        )
        assert shares[0] not in plain_output(result)

    def test_invalid_bip39_parts(self) -> None:
        """Test BIP39 parts that do not join fail without printing them."""
        part = self.bip39.generate(12)
        bad_part = part.rsplit(" ", 1)[0] + " notaword"

        result = runner.invoke(
            app,
            ["reconstruct", "--shares", f"{part},{bad_part}", "--standard", "BIP39"],
        )

        assert result.exit_code == 2
        assert "The parts do not form a BIP39 mnemonic" in plain_output(result)
        assert part not in plain_output(result)


class TestAutoDetect:
    """Test automatic required/total detection from shares."""

    def setup_method(self) -> None:
        """Setup test fixtures."""
        self.bip39 = BIP39()
        self.slip39 = SLIP39()
        self.mnemo_24 = self.bip39.generate(WORDS_24)

    def test_2of3(self) -> None:
        """Test auto-detection of 2-of-3 threshold."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        shares_group1 = self.slip39.deconstruct(bip_parts[0], required=2, total=3)
        shares_group2 = self.slip39.deconstruct(bip_parts[1], required=2, total=3)

        shares_str = f"{shares_group1[0]},{shares_group1[1]};{shares_group2[0]},{shares_group2[1]}"

        result = runner.invoke(app, ["reconstruct", "--shares", shares_str])

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["required"] == 2
        assert_eth_addr(output.get("eth_addr"))
        # Note: total cannot be reliably inferred from shares

    def test_3of5(self) -> None:
        """Test auto-detection of 3-of-5 threshold."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        shares_group1 = self.slip39.deconstruct(bip_parts[0], required=3, total=5)
        shares_group2 = self.slip39.deconstruct(bip_parts[1], required=3, total=5)

        shares_str = f"{shares_group1[0]},{shares_group1[1]},{shares_group1[2]};"
        shares_str += f"{shares_group2[0]},{shares_group2[1]},{shares_group2[2]}"

        result = runner.invoke(app, ["reconstruct", "--shares", shares_str])

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["required"] == 3
        assert_eth_addr(output.get("eth_addr"))
        # Note: total cannot be reliably inferred from shares

    def test_5of7(self) -> None:
        """Test auto-detection of 5-of-7 threshold."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        shares_group1 = self.slip39.deconstruct(bip_parts[0], required=5, total=7)
        shares_group2 = self.slip39.deconstruct(bip_parts[1], required=5, total=7)

        shares_str = ",".join(shares_group1[:5]) + ";" + ",".join(shares_group2[:5])

        result = runner.invoke(app, ["reconstruct", "--shares", shares_str])

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["required"] == 5
        assert_eth_addr(output.get("eth_addr"))
        # Note: total cannot be reliably inferred from shares

    def test_with_digits(self) -> None:
        """Test auto-detection works with digits mode."""
        bip_parts = self.bip39.deconstruct(self.mnemo_24, SPLIT_PARTS)
        shares_group1 = self.slip39.deconstruct(bip_parts[0], required=3, total=5)
        shares_group2 = self.slip39.deconstruct(bip_parts[1], required=3, total=5)

        # Convert to digits
        digit_shares_g1 = [
            " ".join(str(self.slip39.map[word]) for word in share.split())
            for share in shares_group1[:3]
        ]
        digit_shares_g2 = [
            " ".join(str(self.slip39.map[word]) for word in share.split())
            for share in shares_group2[:3]
        ]

        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt") as f:
            f.write(",".join(digit_shares_g1) + "\n")
            f.write(",".join(digit_shares_g2) + "\n")
            temp_file = f.name

        try:
            result = runner.invoke(
                app, ["reconstruct", "--filename", temp_file, "--digits"]
            )

            assert result.exit_code == 0
            output = json.loads(result.stdout)
            assert output["required"] == 3
            assert_eth_addr(output.get("eth_addr"))
            # Note: total cannot be reliably inferred from shares
        finally:
            os.unlink(temp_file)
