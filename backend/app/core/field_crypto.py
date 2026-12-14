"""Application-level encryption for a sensitive field stored in Postgres (e.g. an SSN).

PHI at rest is encrypted before it reaches the database, with a key held in Azure Key
Vault, so the database only ever holds ciphertext. This is stronger than the platform's
transparent at-rest encryption (whose key the database holds) and gives HIPAA breach safe
harbor independent of the database: a database compromise yields ciphertext, not SSNs.

It reuses the vault access and versioned-envelope pattern already used for mailbox
credentials (app/email_ingestion/credentials.py): Fernet (AES-128-CBC + HMAC) with the key
version pinned in each envelope, so rotating the current key never orphans existing rows.
The plaintext exists only in memory at the one point of use (filling a form).
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Iterator

from app.core.azure_identity import managed_identity
from app.core.config import get_settings


class FieldCryptoError(Exception):
    """Fixed-message error, safe to surface without leaking SDK detail or plaintext."""


@contextmanager
def _vault() -> Iterator:
    from azure.keyvault.secrets import SecretClient
    from app.email_ingestion.privacy import private_transport_logs

    settings = get_settings()
    credential = managed_identity(settings.email_managed_identity_client_id)
    with private_transport_logs(), credential:
        with SecretClient(vault_url=settings.email_key_vault_url, credential=credential,
                          logging_enable=False, connection_timeout=5, read_timeout=10, retry_total=2) as client:
            yield client


def encrypt_field(plaintext: str, *, key_name: str | None = None) -> str:
    """A versioned ciphertext envelope for `plaintext`. Never store the plaintext itself.

    Fails closed, by design: if the vault is unreachable or the key is missing, this raises
    FieldCryptoError rather than degrading to storing plaintext. A caller collecting an SSN
    (intake submit, form fill) should surface that as "couldn't save, try again" and let the
    user defer the SSN — never persist it unencrypted. There is intentionally no plaintext
    fallback, since that would defeat the encryption-at-rest guarantee.
    """
    from cryptography.fernet import Fernet

    try:
        with _vault() as client:
            secret = client.get_secret(key_name or get_settings().ssn_encryption_key_name)
        ciphertext = Fernet(secret.value.encode()).encrypt(plaintext.encode()).decode()
        return json.dumps({"key_version": secret.properties.version, "ciphertext": ciphertext})
    except Exception:
        raise FieldCryptoError("The secure value could not be sealed") from None


def decrypt_field(envelope: str, *, key_name: str | None = None) -> str:
    """The plaintext for an envelope produced by `encrypt_field`. Decrypt only at point of use."""
    from cryptography.fernet import Fernet

    try:
        sealed = json.loads(envelope)
        if not sealed.get("key_version"):
            raise ValueError("missing key version")
        with _vault() as client:
            secret = client.get_secret(key_name or get_settings().ssn_encryption_key_name, sealed["key_version"])
        return Fernet(secret.value.encode()).decrypt(sealed["ciphertext"].encode()).decode()
    except Exception:
        raise FieldCryptoError("The secure value could not be opened") from None


def is_encrypted_envelope(value: str) -> bool:
    """Whether a stored string is one of our envelopes (vs. plaintext or blank)."""
    if not value:
        return False
    try:
        sealed = json.loads(value)
        return isinstance(sealed, dict) and "ciphertext" in sealed and "key_version" in sealed
    except (ValueError, TypeError):
        return False
