"""Tests for the version and frozen share checks in tests/smoke.py."""

import sys

import pytest
import smoke
import test_compat

# Stands in for the CLI: prints v1.2.3 whatever arguments follow
FAKE_CLI = [sys.executable, "-c", "print('v1.2.3')"]


class TestSmokeVersion:
    """Tests for smoke.test_version against EXPECTED_VERSION."""

    def test_unset_expected_version_passes(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test a local run without EXPECTED_VERSION checks only the format."""
        monkeypatch.delenv("EXPECTED_VERSION", raising=False)
        monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
        smoke.test_version(FAKE_CLI)

    def test_unset_expected_version_fails_in_actions(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test a GitHub Actions run without EXPECTED_VERSION fails."""
        monkeypatch.delenv("EXPECTED_VERSION", raising=False)
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
        with pytest.raises(AssertionError, match="unset under GitHub Actions"):
            smoke.test_version(FAKE_CLI)

    def test_matching_version_passes(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test the version passes when it equals EXPECTED_VERSION."""
        monkeypatch.setenv("EXPECTED_VERSION", "v1.2.3")
        smoke.test_version(FAKE_CLI)

    def test_other_version_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test the version fails when it differs from EXPECTED_VERSION."""
        monkeypatch.setenv("EXPECTED_VERSION", "v9.9.9")
        with pytest.raises(AssertionError, match="!= expected v9.9.9"):
            smoke.test_version(FAKE_CLI)

    def test_empty_expected_version_fails(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test a set but empty EXPECTED_VERSION fails, since CI lost the value."""
        monkeypatch.setenv("EXPECTED_VERSION", "")
        with pytest.raises(AssertionError, match="set but empty"):
            smoke.test_version(FAKE_CLI)

    def test_bare_v_expected_version_fails(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test a bare v, as from v plus an empty version output, fails."""
        monkeypatch.setenv("EXPECTED_VERSION", "v")
        with pytest.raises(AssertionError, match="!= expected v$"):
            smoke.test_version(FAKE_CLI)


class TestSmokeFrozenShares:
    """Tests for smoke.test_frozen_shares."""

    def test_shares_match_the_fixture(self) -> None:
        """Test the smoke test's copy equals the set frozen in test_compat.py."""
        assert smoke.FROZEN_SHARES == test_compat.MASTER_SHARES_2_OF_3[:2]
        assert smoke.FROZEN_MNEMONIC == test_compat.MNEMONIC
        assert smoke.FROZEN_ADDRESS == test_compat.ADDRESS

    def test_other_mnemonic_fails(self) -> None:
        """Test a command that recovers another mnemonic fails."""
        output = '{"mnemonic": "zoo", "eth_addr": "0x0"}'
        with pytest.raises(AssertionError, match="frozen shares should recover"):
            smoke.test_frozen_shares([sys.executable, "-c", f"print({output!r})"])
