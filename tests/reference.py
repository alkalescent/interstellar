"""SLIP39 and BIP39 a second time, written from the two standards' texts alone.

The tool reads shares with the package shamir-mnemonic and phrases with the
package mnemonic. This file takes nothing from either but the two word lists,
so what one side writes and the other reads the same follows the standards:

* https://github.com/satoshilabs/slips/blob/master/slip-0039.md
* https://github.com/bitcoin/bips/blob/master/bip-0039.mediawiki

It is for tests only: the same Random gives the same shares.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from functools import cache
from random import Random

from mnemonic import Mnemonic
from shamir_mnemonic.wordlist import WORDLIST

BIP39_WORDS = Mnemonic("english").wordlist
SLIP39_WORDS = WORDLIST

# The points of the polynomial that hold the digest and the secret
DIGEST, SECRET = 254, 255


def _to_bits(data: bytes) -> str:
    return "".join(f"{byte:08b}" for byte in data)


def _to_numbers(bits: str, width: int) -> list[int]:
    return [int(bits[i : i + width], 2) for i in range(0, len(bits), width)]


def to_phrase(entropy: bytes) -> str:
    """Write entropy as a BIP39 phrase.

    Args:
        entropy: 16, 20, 24, 28, or 32 bytes.

    Returns:
        The words, whose last one holds the checksum.
    """
    bits = _to_bits(entropy)
    checksum = _to_bits(hashlib.sha256(entropy).digest())[: len(bits) // 32]
    return " ".join(BIP39_WORDS[number] for number in _to_numbers(bits + checksum, 11))


def to_entropy(phrase: str) -> bytes:
    """Read a BIP39 phrase.

    Args:
        phrase: The words, separated by spaces.

    Returns:
        The entropy.

    Raises:
        ValueError: If a word is not on the list, or the checksum is wrong.
    """
    bits = "".join(f"{BIP39_WORDS.index(word):011b}" for word in phrase.split())
    entropy = bytes(_to_numbers(bits[: len(bits) // 33 * 32], 8))
    if to_phrase(entropy) != phrase:
        raise ValueError("Checksum")
    return entropy


@dataclass(frozen=True)
class Share:
    """The fields of a share, in their order.

    The words hold the two thresholds and the group count less one.
    """

    identifier: int
    extendable: int
    exponent: int
    group: int
    group_threshold: int
    group_count: int
    member: int
    member_threshold: int
    value: bytes

    @property
    def common(self) -> tuple[int, ...]:
        """What the text wants to be the same in all the shares of a set."""
        return (
            self.identifier,
            self.extendable,
            self.exponent,
            self.group_threshold,
            self.group_count,
            len(self.value),
        )

    def __str__(self) -> str:
        """Write the share as words."""
        head = f"{self.identifier:015b}{self.extendable:b}{self.exponent:04b}"
        head += f"{self.group:04b}{self.group_threshold - 1:04b}"
        head += f"{self.group_count - 1:04b}"
        head += f"{self.member:04b}{self.member_threshold - 1:04b}"
        value = _to_bits(self.value)
        return seal(head + "0" * (-len(value) % 10) + value)


def _polymod(extendable: str, numbers: Iterable[int]) -> int:
    """Run RS1024 over the customization string and the words' numbers."""
    terms = (0xE0E040, 0x1C1C080, 0x3838100, 0x7070200, 0xE0E0009)
    terms += (0x1C0C2412, 0x38086C24, 0x3090FC48, 0x21B1F890, 0x3F3F120)
    checksum = 1
    for number in [
        *(b"shamir_extendable" if extendable == "1" else b"shamir"),
        *numbers,
    ]:
        top = checksum >> 20
        checksum = (checksum & 0xFFFFF) << 10 ^ number
        for bit, term in enumerate(terms):
            if top >> bit & 1:
                checksum ^= term
    return checksum


def seal(bits: str) -> str:
    """Add the checksum to a share's data, and write both as words.

    Args:
        bits: The share's data, which the text's table lists field by field.

    Returns:
        The words. Nothing here checks what they say.
    """
    numbers = _to_numbers(bits, 10)
    checksum = _polymod(bits[15], [*numbers, 0, 0, 0]) ^ 1
    numbers += _to_numbers(f"{checksum:030b}", 10)
    return " ".join(SLIP39_WORDS[number] for number in numbers)


def read(words: str) -> Share:
    """Read a share.

    Args:
        words: The share's words, separated by spaces.

    Returns:
        Its fields.

    Raises:
        ValueError: If the text refuses such a share.
    """
    numbers = [SLIP39_WORDS.index(word) for word in words.split()]
    bits = "".join(f"{number:010b}" for number in numbers)
    if _polymod(bits[15], numbers) != 1:
        raise ValueError("Checksum")
    head, value = bits[:40], bits[40:-30]
    padding = len(value) % 16
    if padding > 8 or "1" in value[:padding]:
        raise ValueError("Padding")
    if len(value) < 128:
        raise ValueError("Length")
    group, group_threshold, group_count, member, member_threshold = _to_numbers(
        head[20:], 4
    )
    return Share(
        identifier=int(head[:15], 2),
        extendable=int(head[15]),
        exponent=int(head[16:20], 2),
        group=group,
        group_threshold=group_threshold + 1,
        group_count=group_count + 1,
        member=member,
        member_threshold=member_threshold + 1,
        value=bytes(_to_numbers(value[padding:], 8)),
    )


def _multiply(a: int, b: int) -> int:
    """Multiply two bytes as AES does, modulo x^8 + x^4 + x^3 + x + 1."""
    product = 0
    while b:
        product ^= a * (b & 1)
        a = a << 1 ^ (a >> 7) * 0x11B
        b >>= 1
    return product


@cache
def _invert(a: int) -> int:
    """Return the byte whose product with a is 1, which is a to the 254th."""
    result = 1
    for _ in range(254):
        result = _multiply(result, a)
    return result


def _interpolate(x: int, points: dict[int, bytes]) -> bytes:
    """Return the value at x of the polynomials through the points."""
    result = bytes(len(next(iter(points.values()))))
    for i, value in points.items():
        factor = 1
        for j in points:
            if i != j:
                factor = _multiply(factor, _multiply(x ^ j, _invert(i ^ j)))
        result = bytes(
            a ^ _multiply(factor, b) for a, b in zip(result, value, strict=True)
        )
    return result


def _split_secret(
    threshold: int, count: int, secret: bytes, rng: Random
) -> list[bytes]:
    if threshold == 1:
        return [secret] * count
    noise = rng.randbytes(len(secret) - 4)
    digest = hmac.digest(noise, secret, "sha256")[:4] + noise
    points = {i: rng.randbytes(len(secret)) for i in range(threshold - 2)}
    points |= {DIGEST: digest, SECRET: secret}
    return [_interpolate(i, points) for i in range(count)]


def _recover_secret(points: dict[int, bytes]) -> bytes:
    if len(points) == 1:
        return next(iter(points.values()))
    secret, digest = _interpolate(SECRET, points), _interpolate(DIGEST, points)
    if hmac.digest(digest[4:], secret, "sha256")[:4] != digest[:4]:
        raise ValueError("Digest")
    return secret


def _run_cipher(
    secret: bytes, rounds: Iterable[int], share: Share, passphrase: str
) -> bytes:
    """Encrypt with the rounds 0 to 3, or decrypt with 3 to 0."""
    half = len(secret) // 2
    left, right = secret[:half], secret[half:]
    salt = b"" if share.extendable else b"shamir" + share.identifier.to_bytes(2, "big")
    for i in rounds:
        key = hashlib.pbkdf2_hmac(
            "sha256",
            bytes([i]) + passphrase.encode("ascii"),
            salt + right,
            2500 << share.exponent,
            half,
        )
        left, right = right, bytes(a ^ b for a, b in zip(left, key, strict=True))
    return right + left


def split(
    secret: bytes,
    groups: Sequence[tuple[int, int]],
    rng: Random,
    *,
    needed: int = 1,
    extendable: int = 1,
    exponent: int = 0,
    passphrase: str = "",
) -> list[list[Share]]:
    """Split a secret into shares, as GenerateShares in the text does.

    Args:
        secret: The master secret.
        groups: The member threshold and the number of members of each group.
        rng: Where the shares' random parts come from.
        needed: The group threshold.
        extendable: The extendable backup flag, 0 in shares from before May 2024.
        exponent: The iteration exponent.
        passphrase: The passphrase, in ASCII.

    Returns:
        The shares of each group.
    """
    common = Share(
        identifier=rng.getrandbits(15),
        extendable=extendable,
        exponent=exponent,
        group=0,
        group_threshold=needed,
        group_count=len(groups),
        member=0,
        member_threshold=1,
        value=b"",
    )
    encrypted = _run_cipher(secret, range(4), common, passphrase)
    parts = _split_secret(needed, len(groups), encrypted, rng)
    return [
        [
            replace(common, group=i, member=j, member_threshold=threshold, value=value)
            for j, value in enumerate(_split_secret(threshold, count, part, rng))
        ]
        for i, (part, (threshold, count)) in enumerate(zip(parts, groups, strict=True))
    ]


def combine(shares: Iterable[str], passphrase: str = "") -> bytes:
    """Recover a secret, as "Combining the shares" in the text does.

    Args:
        shares: As many shares as the thresholds say, in any order.
        passphrase: The passphrase, in ASCII. A wrong one gives a wrong secret.

    Returns:
        The master secret.

    Raises:
        ValueError: If the text refuses such a set.
    """
    members = [read(words) for words in shares]
    first = members[0]
    if any(share.common != first.common for share in members):
        raise ValueError("Shares of different sets")
    groups: dict[int, list[Share]] = {}
    for share in members:
        groups.setdefault(share.group, []).append(share)
    if not len(groups) == first.group_threshold <= first.group_count:
        raise ValueError("Groups")
    parts = {}
    for index, group in groups.items():
        points = {share.member: share.value for share in group}
        thresholds = {share.member_threshold for share in group}
        if not len(points) == len(group) or thresholds != {len(group)}:
            raise ValueError("Members")
        parts[index] = _recover_secret(points)
    return _run_cipher(_recover_secret(parts), range(3, -1, -1), first, passphrase)
