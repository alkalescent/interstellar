"""The command line against SLIP39 and BIP39 written a second time.

reference.py follows the two standards' texts and shares no code with the
packages the tool uses. These tests have the command line read what the
reference writes, and have the reference read what the command line writes.

Other people's programs made two sets of values, which hold reference.py to
something outside this repository as well:

* go_phrases.json comes from a Go program that takes the phrase and its seed
  from go-bip39 v1.1.0, and the points and the address from go-ethereum
  v1.11.3. Its notes name the cases with a key or a coordinate that starts with
  a zero byte, which a wrong conversion drops.
* PUBLISHED_SHARES is the example in the documentation of the Elixir package
  slip39 0.1.1 (https://slip39.hexdocs.pm/0.1.1, Apache-2.0).
"""

from __future__ import annotations

import hashlib
import itertools
import json
from collections.abc import Iterable, Sequence
from dataclasses import replace
from pathlib import Path
from random import Random
from typing import Any

import pytest
import reference
from mnemonic import Mnemonic
from reference import Share
from shamir_mnemonic import combine_mnemonics
from test_cli import plain_output
from typer.testing import CliRunner, Result

from interstellar.cli import app

GO_PHRASES = json.loads(
    Path(__file__).with_name("go_phrases.json").read_text(encoding="utf-8")
)

PUBLISHED_SHARES = (
    "acid smug academic acid argue forbid lobe spill elder mayor submit huge "
    "gray vintage fiscal fortune total mailman inherit texture exhaust float "
    "fake flea galaxy",
    "acid smug academic agency artwork medical born clogs rescue cover "
    "moisture fiscal floral traffic moisture rescue clogs suitable inside "
    "emphasis overall shrimp hormone webcam dominant",
    "acid smug academic always arena vexed rocky devote parcel ending enlarge "
    "busy aquatic award secret often glance corner income platform furl "
    "kidney actress nylon estimate",
    "acid smug academic aquatic apart chest dance secret flip temple activity "
    "clogs deal believe adequate justice painting jerky hush auction medal "
    "unfold duckling dragon database",
    "acid smug academic axis aunt else victim jewelry detect cards tidy "
    "temple bolt location human realize type lying join husky syndrome "
    "fitness cover belong quick",
)

# Bytes of entropy in a phrase of 12, 15, 18, 21, and 24 words
SIZES = (16, 20, 24, 28, 32)

VECTORS = Path(__file__).with_name("vectors")


def _git_hash(data: bytes) -> str:
    """Return the hash that Git names a file with these contents by."""
    header = b"blob %d\0" % len(data)
    return hashlib.sha1(header + data, usedforsecurity=False).hexdigest()


def _run(command: str, typed: str, *options: str) -> Result:
    return CliRunner().invoke(app, [command, *options], input=f"{typed}\n")


def _reconstruct(*groups: Iterable[Share | str], options: Sequence[str] = ()) -> Result:
    rows = [",".join(map(str, group)) for group in groups]
    return _run("reconstruct", ";".join(rows), *options)


def _answer(result: Result) -> Any:
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


@pytest.mark.parametrize(
    ("words", "blob"),
    [
        pytest.param(
            reference.SLIP39_WORDS,
            "5673e7ca7f20ed7a5e70b3a7fa5e6df277ee29ab",
            id="slip-0039/wordlist.txt",
        ),
        pytest.param(
            reference.BIP39_WORDS,
            "942040ed50f7205cafc465496229128ba4f78e75",
            id="bip-0039/english.txt",
        ),
    ],
)
def test_the_word_lists_are_the_standards_own(words: Sequence[str], blob: str) -> None:
    """Test each list equals the file beside the standard's text.

    The hash is the one Git gives that file in satoshilabs/slips and in
    bitcoin/bips.
    """
    assert _git_hash("".join(f"{word}\n" for word in words).encode()) == blob


@pytest.mark.parametrize("extendable", [0, 1])
@pytest.mark.parametrize("size", SIZES)
def test_shares_from_elsewhere_recover(size: int, extendable: int) -> None:
    """Test shares recover with either backup flag and any iteration exponent.

    The other program chooses the exponent. SLIP39 has the flag since May 2024,
    and shares from before then do not set it.
    """
    rng = Random(size + extendable)
    for exponent in range(4):
        secret = rng.randbytes(size)
        threshold = rng.randint(2, 16)
        groups = [(threshold, rng.randint(threshold, 16))]
        [shares] = reference.split(
            secret, groups, rng, extendable=extendable, exponent=exponent
        )
        answer = _answer(_reconstruct(rng.sample(shares, threshold)))
        assert answer["mnemonic"] == reference.to_phrase(secret)
        assert answer["required"] == threshold


def test_a_set_with_groups_of_its_own_recovers_from_one_row() -> None:
    """Test a set that needs several of its groups goes in as one group.

    A row of the tool holds a whole set, so with the set's groups in rows of
    their own each row lacks the others.
    """
    rng = Random(39)
    secret = rng.randbytes(16)
    sets = reference.split(secret, [(1, 1), (2, 3), (3, 5), (2, 16)], rng, needed=2)
    for pair in itertools.combinations(sets, 2):
        rows = [rng.sample(group, group[0].member_threshold) for group in pair]
        row = rng.sample([*rows[0], *rows[1]], len(rows[0]) + len(rows[1]))
        assert _answer(_reconstruct(row))["mnemonic"] == reference.to_phrase(secret)
        apart = _reconstruct(*rows)
        assert (apart.exit_code, apart.stdout.strip()) == (2, "")


def _refused_sets() -> dict[str, list[Share | str]]:
    """Break one rule of "Combining the shares" at a time."""
    rng = Random(2)
    [[a, b, c]] = reference.split(rng.randbytes(16), [(2, 3)], rng)
    [[d], [e]] = reference.split(rng.randbytes(16), [(1, 1), (1, 1)], rng, needed=2)
    [[f], [g]] = reference.split(rng.randbytes(16), [(1, 1), (1, 1)], rng)
    [[short]] = reference.split(rng.randbytes(14), [(1, 1)], rng)
    # Needs three, so that the number of shares is right
    [[h, i, j]] = reference.split(rng.randbytes(16), [(3, 3)], rng)
    words = str(a).split()
    words[-1] = "academic" if words[-1] == "acid" else "acid"
    # A share that is enough by itself, for its padding to be all that is wrong:
    # 40 bits of fields, 2 bits of padding, and the value
    whole = str(replace(d, group_threshold=1)).split()[:-3]
    numbers = [reference.SLIP39_WORDS.index(word) for word in whole]
    bits = "".join(f"{number:010b}" for number in numbers)
    return {
        "a wrong checksum": [" ".join(words), b],
        "a padding of ones": [reference.seal(f"{bits[:40]}11{bits[42:]}")],
        "a padding of 12 bits": [reference.seal(f"{bits[:40]}{0:010b}{bits[40:]}")],
        "a value of 112 bits": [short],
        "two identifiers": [a, replace(b, identifier=b.identifier ^ 1)],
        "two backup flags": [a, replace(b, extendable=0)],
        "two iteration exponents": [a, replace(b, exponent=1)],
        "two group thresholds": [d, replace(e, group_threshold=1)],
        "two group counts": [d, replace(e, group_count=3)],
        "a group threshold above the count": [
            replace(d, group_count=1),
            replace(e, group_count=1),
        ],
        "a group too few": [d],
        "a group too many": [f, g],
        "two member thresholds": [a, replace(b, member_threshold=3)],
        "a member too few": [a],
        "a member too many": [a, b, c],
        "a member twice": [a, a],
        "a member with two values": [h, i, replace(i, value=j.value)],
        "a wrong digest": [a, replace(b, value=c.value)],
    }


@pytest.mark.parametrize(
    "shares", [pytest.param(value, id=key) for key, value in _refused_sets().items()]
)
def test_sets_the_standard_refuses_are_refused(shares: list[Share | str]) -> None:
    """Test the command line refuses what the standard says to refuse."""
    with pytest.raises(ValueError):
        reference.combine(map(str, shares))
    result = _reconstruct(shares)
    assert (result.exit_code, result.stdout.strip()) == (2, "")


def test_a_passphrase_from_elsewhere_gives_another_phrase() -> None:
    """Test shares with a passphrase give what the standard gives without one.

    The standard has no sign of a wrong passphrase, so the tool cannot see that
    one is missing.
    """
    rng = Random(39)
    secret = rng.randbytes(16)
    [shares] = reference.split(secret, [(2, 3)], rng, passphrase="TREZOR")
    given = [str(share) for share in shares[1:]]
    assert reference.combine(given, "TREZOR") == secret
    other = reference.combine(given)
    assert other != secret
    assert _answer(_reconstruct(given))["mnemonic"] == reference.to_phrase(other)


def test_published_shares_are_read() -> None:
    """Test every pair of a published set gives the secret printed beside it.

    That secret has 22 bytes, which no phrase holds, so the command line has to
    name the size as the reason that there is none.
    """
    for pair in itertools.combinations(PUBLISHED_SHARES, 2):
        assert reference.combine(pair) == b"My super hidden secret"
        assert combine_mnemonics(pair) == b"My super hidden secret"
        result = _reconstruct(pair)
        assert (result.exit_code, result.stdout.strip()) == (2, "")
        assert "is not the size of a BIP39 mnemonic" in plain_output(result)


@pytest.mark.parametrize("digits", [False, True], ids=["words", "digits"])
@pytest.mark.parametrize(
    ("size", "required", "total"),
    [(16, 1, 1), (20, 2, 3), (24, 3, 5), (28, 16, 16), (32, 2, 3)],
)
def test_shares_made_here_recover_elsewhere(
    size: int, required: int, total: int, digits: bool
) -> None:
    """Test another program recovers the entropy from what the tool prints.

    A phrase of 24 words becomes two groups, and each gives half of the entropy
    in its place. Digits are the words' places on the list, counted from 1.
    """
    rng = Random(size)
    entropy = rng.randbytes(size)
    options = ["--required", str(required), "--total", str(total)]
    options += ["--digits"] if digits else []
    answer = _answer(_run("deconstruct", reference.to_phrase(entropy), *options))
    secrets = []
    for shares in answer["shares"]:
        assert len(shares) == total
        chosen = rng.sample(shares, required)
        if digits:
            chosen = [
                " ".join(reference.SLIP39_WORDS[int(n) - 1] for n in share.split())
                for share in chosen
            ]
        secrets.append(reference.combine(chosen))
    assert b"".join(secrets) == entropy
    assert len(secrets) == (2 if size == 32 else 1)


@pytest.mark.parametrize("size", SIZES)
def test_parts_are_phrases_elsewhere(size: int) -> None:
    """Test BIP39 parts are the phrases of the entropy's halves, both ways."""
    entropy = Random(size).randbytes(size)
    phrase = reference.to_phrase(entropy)
    halves = [entropy[:16], entropy[16:]] if size == 32 else [entropy]
    parts = [reference.to_phrase(half) for half in halves]
    answer = _answer(_run("deconstruct", phrase, "--standard", "BIP39"))
    assert [part["mnemonic"] for part in answer] == parts
    joined = _answer(_reconstruct(parts, options=["--standard", "BIP39"]))
    assert joined["mnemonic"] == phrase


@pytest.mark.parametrize("case", GO_PHRASES, ids=lambda case: case["note"])
def test_phrases_and_addresses_match_go(case: dict[str, str]) -> None:
    """Test a share gives the phrase and the address that two Go packages give."""
    entropy = bytes.fromhex(case["entropy"])
    assert reference.to_entropy(case["mnemonic"]) == entropy
    [shares] = reference.split(entropy, [(1, 1)], Random(0))
    answer = _answer(_reconstruct(shares))
    assert answer["mnemonic"] == case["mnemonic"]
    assert answer["eth_addr"] == case["eth_addr"]


def _standards_file(name: str, blob: str) -> Any:
    """Read a file of test vectors, if somebody has put it in tests/vectors."""
    data = (VECTORS / name).read_bytes().replace(b"\r\n", b"\n")
    assert _git_hash(data) == blob, f"{name} is not the file these tests are for"
    return json.loads(data)


@pytest.mark.skipif(
    not (VECTORS / "slip39.json").exists(),
    reason="tests/vectors/slip39.json is not here: vectors.json of "
    "trezor/python-shamir-mnemonic at 1525df19df50, 22,411 bytes, MIT license",
)
def test_slip39_vectors() -> None:
    """Test the vectors SLIP-0039 names. Their passphrase is TREZOR.

    The tool uses no passphrase, so the command line has to give what the
    reference gives without one.
    """
    blob = "d98c387aa1feb32ca9e6e4410cff870dfc6fb358"
    for description, shares, secret, _ in _standards_file("slip39.json", blob):
        result = _reconstruct(shares)
        if secret:
            assert combine_mnemonics(shares, b"TREZOR").hex() == secret, description
            assert reference.combine(shares, "TREZOR").hex() == secret, description
            phrase = reference.to_phrase(reference.combine(shares))
            assert _answer(result)["mnemonic"] == phrase, description
        else:
            assert (result.exit_code, result.stdout.strip()) == (2, ""), description
            with pytest.raises(ValueError):
                reference.combine(shares)


@pytest.mark.skipif(
    not (VECTORS / "bip39.json").exists(),
    reason="tests/vectors/bip39.json is not here: vectors.json of "
    "trezor/python-mnemonic at b57a5ad77a98, 152,400 bytes, MIT license",
)
def test_bip39_vectors() -> None:
    """Test the vectors BIP-0039 names. Their passphrase is TREZOR."""
    blob = "d362a5d4eb1ba800a52aec30116915cd4576e1fd"
    for entropy, phrase, seed, _ in _standards_file("bip39.json", blob)["english"]:
        [shares] = reference.split(bytes.fromhex(entropy), [(1, 1)], Random(0))
        assert _answer(_reconstruct(shares))["mnemonic"] == phrase
        assert Mnemonic.to_seed(phrase, "TREZOR").hex() == seed
