"""Field encryption round-trips, stores only ciphertext, and pins the key version.

The Key Vault access is mocked so this runs without Azure; the Fernet crypto is real.
"""

import json
from contextlib import contextmanager

import pytest
from cryptography.fernet import Fernet

from app.core import field_crypto


@pytest.fixture
def fake_vault(monkeypatch):
    """A stand-in vault with a single versioned Fernet key."""
    key = Fernet.generate_key().decode()

    class _Secret:
        def __init__(self):
            self.value = key
            self.properties = type("P", (), {"version": "v1"})()

    @contextmanager
    def _vault():
        class _Client:
            def get_secret(self, name, version=None):
                return _Secret()
        yield _Client()

    monkeypatch.setattr(field_crypto, "_vault", _vault)
    return key


def test_round_trip(fake_vault):
    env = field_crypto.encrypt_field("123-45-6789")
    assert field_crypto.decrypt_field(env) == "123-45-6789"


def test_envelope_is_ciphertext_not_plaintext(fake_vault):
    env = field_crypto.encrypt_field("123-45-6789")
    assert "123-45-6789" not in env
    sealed = json.loads(env)
    assert sealed["key_version"] == "v1" and "ciphertext" in sealed


def test_is_encrypted_envelope(fake_vault):
    assert field_crypto.is_encrypted_envelope(field_crypto.encrypt_field("123-45-6789"))
    assert not field_crypto.is_encrypted_envelope("123-45-6789")
    assert not field_crypto.is_encrypted_envelope("")
    assert not field_crypto.is_encrypted_envelope(json.dumps({"foo": "bar"}))


def test_decrypt_requires_key_version(fake_vault):
    with pytest.raises(field_crypto.FieldCryptoError):
        field_crypto.decrypt_field(json.dumps({"ciphertext": "x"}))  # no key_version
