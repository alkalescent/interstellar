"""Tests for Ethereum address derivation.

These are golden-vector tests. The addresses below are the values standard
wallets show for these seed phrases, and they are what the previous
hdwallet-backed implementation produced, so any drift in the vendored
secp256k1, BIP32, or EIP-55 code fails here.
"""

from __future__ import annotations

import hmac

import pytest

from interstellar.wallet import _N, _P, _add, _derive_child, _multiply, eth_address

# BIP39 test mnemonics paired with the first address on m/44'/60'/0'/0/0.
VECTORS = [
    (
        "abandon abandon abandon abandon abandon abandon abandon abandon "
        "abandon abandon abandon about",
        "0x9858EfFD232B4033E47d90003D41EC34EcaEda94",
    ),
    (
        "legal winner thank year wave sausage worth useful legal winner thank yellow",
        "0x58A57ed9d8d624cBD12e2C467D34787555bB1b25",
    ),
    (
        "zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo zoo wrong",
        "0xfc2077CA7F403cBECA41B1B0F62D91B5EA631B5E",
    ),
]

# secp256k1 generator, from SEC 2.
GENERATOR = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)
# 2G, a published multiple used to check the point arithmetic directly.
DOUBLE_GENERATOR = (
    0xC6047F9441ED7D6D3045406E95C07CD85C778E4B8CEF3CA7ABAC09B95C709EE5,
    0x1AE168FEA63DC339A3C58419466CEAEEF7F632653266D0E1236431A950CFE52A,
)

# The last private key of test vectors 1 to 4 in BIP-0032 (BSD-2-Clause), with
# its seed, path, and chain code. In 3 and 4 the key before it starts with a
# zero byte.
# https://github.com/bitcoin/bips/blob/master/bip-0032.mediawiki#test-vectors
BIP32_VECTORS = [
    (
        "000102030405060708090a0b0c0d0e0f",
        "0' 1 2' 2 1000000000",
        "471b76e389e528d6de6d816857e012c5455051cad6660850e58372a6c3e6e7c8",
        "c783e67b921d2beb8f6b389cc646d7263b4145701dadd2161548a8b078e65e9e",
    ),
    (
        "fffcf9f6f3f0edeae7e4e1dedbd8d5d2cfccc9c6c3c0bdbab7b4b1aeaba8a5a2"
        "9f9c999693908d8a8784817e7b7875726f6c696663605d5a5754514e4b484542",
        "0 2147483647' 1 2147483646' 2",
        "bb7d39bdb83ecf58f2fd82b6d918341cbef428661ef01ab97c28a4842125ac23",
        "9452b549be8cea3ecb7a84bec10dcfd94afe4d129ebfd3b3cb58eedf394ed271",
    ),
    (
        "4b381541583be4423346c643850da4b320e46a87ae3d2a4e6da11eba819cd4ac"
        "ba45d239319ac14f863b8d5ab5a0d0c64d2e8a1e7d1457df2e5a3c51c73235be",
        "0'",
        "491f7a2eebc7b57028e0d3faa0acda02e75c33b03c48fb288c41e2ea44e1daef",
        "e5fea12a97b927fc9dc3d2cb0d1ea1cf50aa5a1fdc1f933e8906bb38df3377bd",
    ),
    (
        "3ddd5602285899a946114506157c7997e5444528f3003f6134712147db19b678",
        "0' 1'",
        "3a2086edd7d9df86c3487a5905a1712a9aa664bce8cc268141e07549eaa8661d",
        "a48ee6674c5264a237703fd383bccd9fad4d9378ac98ab05e6e7029b06360c0d",
    ),
]


@pytest.mark.parametrize(("mnemonic", "expected"), VECTORS)
def test_known_addresses(mnemonic: str, expected: str) -> None:
    """Test derivation reproduces the standard BIP44 addresses."""
    assert eth_address(mnemonic) == expected


@pytest.mark.parametrize(
    ("seed", "path", "key", "chain_code"),
    BIP32_VECTORS,
    ids=["vector-1", "vector-2", "vector-3", "vector-4"],
)
def test_bip32_vectors(seed: str, path: str, key: str, chain_code: str) -> None:
    """Test key derivation against the standard's own vectors."""
    digest = hmac.digest(b"Bitcoin seed", bytes.fromhex(seed), "sha512")
    child = int.from_bytes(digest[:32], "big"), digest[32:]
    for step in path.split():
        hardened = 2**31 if step.endswith("'") else 0
        child = _derive_child(*child, int(step.rstrip("'")) + hardened)
    assert child == (int(key, 16), bytes.fromhex(chain_code))


def test_scalar_multiplication_vectors() -> None:
    """Test point arithmetic against published multiples of the generator."""
    assert _multiply(1) == GENERATOR
    assert _multiply(2) == DOUBLE_GENERATOR


def test_opposite_points_sum_to_infinity() -> None:
    """Test a point plus its negative is the point at infinity, which is no key."""
    x, y = GENERATOR
    assert _add(GENERATOR, (x, _P - y)) is None
    assert _add(None, GENERATOR) == _add(GENERATOR, None) == GENERATOR
    assert _multiply(_N - 1) == (x, _P - y)
    with pytest.raises(ValueError, match="point at infinity"):
        _multiply(_N)


def test_passphrase_changes_address() -> None:
    """Test a BIP39 passphrase derives a different wallet."""
    mnemonic = VECTORS[0][0]
    assert eth_address(mnemonic, "trezor") != eth_address(mnemonic)


class FixedDigest:
    """Stands in for hmac.new, whose real output cannot be steered to an edge."""

    def __init__(self, *numbers: int) -> None:
        """Take the first half of each digest, in the order they are asked for."""
        self.numbers = list(numbers)

    def __call__(self, *_: object) -> FixedDigest:
        """Take the place of the call to hmac.new."""
        return self

    def digest(self) -> bytes:
        """Return the next digest."""
        return self.numbers.pop(0).to_bytes(32, "big") + bytes(32)


@pytest.mark.parametrize("tweak", [_N, _N + 1, 2**256 - 1, _N - 5])
@pytest.mark.parametrize("index", [0, 2**31])
def test_no_child_key_outside_the_range(
    monkeypatch: pytest.MonkeyPatch, index: int, tweak: int
) -> None:
    """Test the two cases in which BIP32 gives no child: past n, or a sum of 0."""
    monkeypatch.setattr("interstellar.wallet.hmac.new", FixedDigest(tweak))
    with pytest.raises(ValueError, match="no key at this index"):
        _derive_child(5, bytes(32), index)


@pytest.mark.parametrize("tweak", [0, 1, _N - 6, _N - 4, _N - 1])
def test_child_keys_at_the_edge(monkeypatch: pytest.MonkeyPatch, tweak: int) -> None:
    """Test the numbers next to those cases still give a key."""
    monkeypatch.setattr("interstellar.wallet.hmac.new", FixedDigest(tweak))
    assert _derive_child(5, bytes(32), 0) == ((tweak + 5) % _N, bytes(32))


@pytest.mark.parametrize("master", [0, _N, 2**256 - 1])
def test_no_address_from_a_bad_seed(
    monkeypatch: pytest.MonkeyPatch, master: int
) -> None:
    """Test a seed for which BIP32 gives no master key."""
    digests = FixedDigest(master, 1, 1, 1, 1, 1)
    monkeypatch.setattr("interstellar.wallet.hmac.new", digests)
    with pytest.raises(ValueError, match="no key for this seed"):
        eth_address(VECTORS[0][0])


def test_checksum_is_eip55_not_lowercase() -> None:
    """Test the address carries EIP-55 mixed-case, not a plain hex string."""
    address = eth_address(VECTORS[0][0])
    assert address.startswith("0x")
    assert len(address) == 42
    assert address != address.lower()


def test_derivation_is_deterministic() -> None:
    """Test repeated derivation returns the same address."""
    mnemonic = VECTORS[0][0]
    assert eth_address(mnemonic) == eth_address(mnemonic)
