import random

import pytest
from conftest import WORDS_24
from shamir_mnemonic.share import Share

from interstellar.tools import BIP39, SLIP39

# Test constants
WORDS_12 = 12
WORDS_20 = 20
SHARES_REQUIRED = 2
SHARES_TOTAL = 3


class TestBIP39:
    """Test BIP39 mnemonic generation and validation."""

    def setup_method(self) -> None:
        """Setup test fixtures."""
        self.bip39 = BIP39()

    def test_gen_12_words(self) -> None:
        """Test generating a 12-word mnemonic."""
        mnemo = self.bip39.generate(WORDS_12)
        words = mnemo.split()
        assert len(words) == WORDS_12
        assert self.bip39.mnemo.check(mnemo)

    def test_gen_24_words(self) -> None:
        """Test generating a 24-word mnemonic."""
        mnemo = self.bip39.generate(WORDS_24)
        words = mnemo.split()
        assert len(words) == WORDS_24
        assert self.bip39.mnemo.check(mnemo)

    @pytest.mark.parametrize("split", [0, -1, 3])
    def test_invalid_split(self, split: int) -> None:
        """Test a split that is not a positive divisor raises ValueError."""
        with pytest.raises(ValueError, match="Invalid BIP39 entropy split"):
            self.bip39.deconstruct(self.bip39.generate(WORDS_24), split=split)

    def test_invalid_mnemo(self) -> None:
        """Test that invalid mnemonic raises error on deconstruct."""
        invalid_mnemo = "invalid mnemonic phrase here test fail bad"
        with pytest.raises(ValueError, match="Invalid BIP39 mnemo"):
            self.bip39.deconstruct(invalid_mnemo)

    @pytest.mark.parametrize(
        "mnemo", ["", " ", " ".join(["abandon"] * 12), " ".join(["abandon"] * 11)]
    )
    def test_no_address_for_an_invalid_mnemo(self, mnemo: str) -> None:
        """Test a phrase no wallet accepts gives no address, which would mislead."""
        with pytest.raises(ValueError, match="Invalid BIP39 mnemo"):
            self.bip39.eth(mnemo)


class TestSLIP39:
    """Test SLIP39 mnemonic generation and validation."""

    def setup_method(self) -> None:
        """Setup test fixtures."""
        self.slip39 = SLIP39()
        self.bip39 = BIP39()

    @pytest.mark.parametrize("word_count", [WORDS_20, 33])
    def test_gen_words(self, word_count: int) -> None:
        """Test generating a valid single share at either supported length."""
        mnemo = self.slip39.generate(word_count)
        # Parsing validates the share's checksum and structure.
        # Otherwise, it will raise an exception.
        assert Share.from_mnemonic(mnemo).member_threshold == 1
        words = mnemo.split()
        assert len(words) == word_count

    def test_share_combos(self) -> None:
        """Test reconstruction with different share combinations."""
        mnemo = self.bip39.generate(WORDS_24)
        shares = self.slip39.deconstruct(
            mnemo, required=SHARES_REQUIRED, total=SHARES_TOTAL
        )

        # Test all possible 2-share combinations
        assert self.slip39.reconstruct(shares[:SHARES_REQUIRED]) == mnemo
        assert self.slip39.reconstruct(shares[1:]) == mnemo
        assert self.slip39.reconstruct([shares[0], shares[SHARES_REQUIRED]]) == mnemo


class TestIntegration:
    """Integration tests for the complete workflow."""

    def setup_method(self) -> None:
        """Setup test fixtures."""
        self.bip39 = BIP39()
        self.slip39 = SLIP39()

    @pytest.mark.parametrize("size", [16, 20, 24, 28, 32])
    def test_split_property(self, size: int) -> None:
        """Test every split joins back whole or is refused, for each entropy size."""
        rng = random.Random(size)  # The same made-up entropies on every run
        for _ in range(20):
            mnemo = self.bip39.mnemo.to_mnemonic(rng.randbytes(size))
            for split in (1, 2, 4):
                if split > 1 and (size, split) != (32, 2):
                    # Each part would fall below BIP39's smallest size, 16 bytes
                    with pytest.raises(ValueError):
                        self.bip39.deconstruct(mnemo, split)
                    continue
                parts = self.bip39.deconstruct(mnemo, split)
                assert len(parts) == split
                assert all(self.bip39.mnemo.check(part) for part in parts)
                assert self.bip39.reconstruct(parts) == mnemo
