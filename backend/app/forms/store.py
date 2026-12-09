"""Form PDF templates, read from blob storage so the catalogue scales without redeploys.

Templates live in the `forms` container, keyed by the same relative path a schema's
`_meta.pdf_path` carries (e.g. "CDSS/IHSS/SOC-295.pdf"). They are static, so each is cached
in memory after the first fetch; a fill never re-downloads a template it has seen.

When no blob account is configured (local dev and tests), it falls back to the committed
copies under data/forms/, which remain the source the blob container is seeded from.
"""

from __future__ import annotations

import os
from functools import cache

_FORMS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "forms")
_CONTAINER = "forms"
_client = None


def _container_client():
    global _client
    if _client is None:
        from azure.storage.blob import BlobServiceClient
        from app.core.azure_identity import managed_identity
        from app.core.config import get_settings

        service = BlobServiceClient(
            account_url=get_settings().forms_blob_account_url, credential=managed_identity()
        )
        _client = service.get_container_client(_CONTAINER)
    return _client


@cache
def get_form_bytes(pdf_rel: str) -> bytes | None:
    """The template PDF bytes for a schema's pdf_path, or None when it cannot be found.

    Blob first; the committed local copy as a fallback when no blob account is set.
    """
    if not pdf_rel:
        return None
    from app.core.config import get_settings

    if get_settings().forms_blob_account_url:
        try:
            return _container_client().download_blob(pdf_rel).readall()
        except Exception:
            return None
    local = os.path.join(_FORMS_DIR, pdf_rel)
    if os.path.exists(local):
        with open(local, "rb") as fh:
            return fh.read()
    return None
