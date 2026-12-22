import random

import pytest
from conftest import SPLIT_PARTS, WORDS_24
from shamir_mnemonic.share import Share

from interstellar.tools import BIP39, SLIP39

# Test constants
WORDS_12 = 12
WORDS_20 = 20
BIP39_WORDLIST_SIZE = 2048
SLIP39_WORDLIST_SIZE = 1024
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

    def test_wordlist(self) -> None:
        """Test BIP39 wordlist has correct properties."""
        assert len(self.bip39.words) == BIP39_WORDLIST_SIZE
        assert self.bip39.words == sorted(self.bip39.words)
        assert len(self.bip39.map) == BIP39_WORDLIST_SIZE


class TestSLIP39:
    """Test SLIP39 mnemonic generation and validation."""

    def setup_method(self) -> None:
        """Setup test fixtures."""
        self.slip39 = SLIP39()
        self.bip39 = BIP39()

    def test_gen_20_words(self) -> None:
        """Test generating a 20-word mnemonic."""
        mnemo = self.slip39.generate(WORDS_20)
        # Parsing validates the share's checksum and structure.
        # Otherwise, it will raise an exception.
        assert Share.from_mnemonic(mnemo).member_threshold == 1
        words = mnemo.split()
        assert len(words) == WORDS_20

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

    def test_wordlist(self) -> None:
        """Test SLIP39 wordlist has correct properties."""
        assert len(self.slip39.words) == SLIP39_WORDLIST_SIZE
        assert self.slip39.words == sorted(self.slip39.words)
        assert len(self.slip39.map) == SLIP39_WORDLIST_SIZE


class TestIntegration:
    """Integration tests for the complete workflow."""

    def setup_method(self) -> None:
        """Setup test fixtures."""
        self.bip39 = BIP39()
        self.slip39 = SLIP39()

    def test_full_24_word_workflow(self) -> None:
        """Test the complete workflow from main function with 24-word mnemonic."""
        # Generate initial mnemonic
        mnemo = self.bip39.generate(WORDS_24)

        # Deconstruct into 2 BIP39 parts
        bip_one, bip_two = self.bip39.deconstruct(mnemo, split=SPLIT_PARTS)
        assert self.bip39.mnemo.check(bip_one)
        assert self.bip39.mnemo.check(bip_two)

        # Convert first BIP39 part to SLIP39 shares
        slip_one = self.slip39.deconstruct(
            bip_one, required=SHARES_REQUIRED, total=SHARES_TOTAL
        )
        assert len(slip_one) == SHARES_TOTAL

        # Reconstruct first BIP39 part
        bip_one_reconstructed = self.slip39.reconstruct(slip_one[:SHARES_REQUIRED])
        assert bip_one_reconstructed == bip_one

        # Convert second BIP39 part to SLIP39 shares
        slip_two = self.slip39.deconstruct(
            bip_two, required=SHARES_REQUIRED, total=SHARES_TOTAL
        )
        assert len(slip_two) == SHARES_TOTAL

        # Reconstruct second BIP39 part
        bip_two_reconstructed = self.slip39.reconstruct(slip_two[:SHARES_REQUIRED])
        assert bip_two_reconstructed == bip_two

        # Reconstruct full mnemonic
        mnemo_reconstructed = self.bip39.reconstruct(
            [bip_one_reconstructed, bip_two_reconstructed]
        )
        assert mnemo_reconstructed == mnemo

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
