"""Tests for the vendored Keccak-256 implementation."""

from __future__ import annotations

import pytest

from interstellar.keccak import keccak256

# Published Keccak-256 digests. These are original Keccak, as used by
# Ethereum, not NIST SHA3-256.
VECTORS = [
    (b"", "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"),
    (b"abc", "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"),
    (
        b"The quick brown fox jumps over the lazy dog",
        "4d741b6f1eb29cb2a9b9911c82f56fa8d73b04959d3d9d222895df6c0b28aa15",
    ),
    (
        b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
        "45d3b367a6904e6e8d502ee04999a7c27647f91fa845d456525fd352ae3d7371",
    ),
]

# Digests of 0xa5 repeated, from OpenSSL's KECCAK-256. The lengths sit around
# one and two blocks of 136 bytes, where the padding changes shape.
BLOCK_EDGES = [
    (135, "e9cd15a85e4b32b79132637b22775876cc597d8be1d19d8daf42a46d2233f0f7"),
    (136, "520624732be0bc2eff4ca18c833d85f5783325cb37fc3d8ec1d385aa9a6fc7f8"),
    (137, "171c6f03b55a0672ff99dbca84110b6bc3b8f75e1b31b5979cca100ba74f520a"),
    (271, "8120ccd106d0d12b5194a16a9c8f833cebb26322399aee713544cd882f1314a6"),
    (272, "af54f02f4ebd3bf890b8024b76e344c954d5dbe7d9d1efe16cd874072262d763"),
    (273, "e422c5f6991cb0b921ae432fe997af30d59d03905c0db68fd8fe97cb0c32e56e"),
]


@pytest.mark.parametrize(("data", "expected"), VECTORS)
def test_published_vectors(data: bytes, expected: str) -> None:
    """Test digests match the published Keccak-256 vectors."""
    assert keccak256(data).hex() == expected


@pytest.mark.parametrize(("size", "expected"), BLOCK_EDGES)
def test_block_edges(size: int, expected: str) -> None:
    """Test inputs around the block size match another implementation."""
    assert keccak256(b"\xa5" * size).hex() == expected
