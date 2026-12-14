"""Account-owned checklist documents. Only random identifiers reach Azure Storage."""
from functools import cache
import hashlib
import json
import logging
import os
from uuid import UUID, uuid4

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError

from app.accounts.sessions import get_current_user
from app.accounts.users import User
from app.applications.service import canonical_program
from app.applications.state import get_app_state
from app.cases.store import get_case_owner
from app.core import db
from app.core.azure_identity import managed_identity
from app.core.config import get_settings
from app.core.field_crypto import decrypt_field, encrypt_field
from app.intake.documents.models import DocumentError, HTTP_STATUS
from app.intake.documents.upload import MAX_BYTES, Upload

router = APIRouter(prefix="/api/applications/{case_id}/{program}/uploads")
log = logging.getLogger(__name__)
KEY_NAME = "ilera-application-uploads-key"
MAX_METADATA = 128 * 1024
MIME = {"pdf": "application/pdf", "jpeg": "image/jpeg", "png": "image/png"}


class Metadata(BaseModel):
    item: str = Field(min_length=1, max_length=300)
    name: str = Field(min_length=1, max_length=512)
    reading: bool
    filled: dict
    pages: dict[str, int] | None = None
    nameMismatch: dict | None = None
    cardValidation: dict | None = None
    readError: str | None = None
    confirmed: bool = False


def owner(case_id: str, program: str, user: User = Depends(get_current_user)):
    if get_case_owner(case_id) != user.id:
        raise HTTPException(404, "case not found")
    return case_id, canonical_program(program), user.id


@cache
def container():
    from azure.storage.blob import BlobServiceClient

    url = get_settings().uploads_blob_account_url
    if not url:
        raise HTTPException(503, "Document storage unavailable")
    return BlobServiceClient(url, credential=managed_identity(), logging_enable=False,
                             retry_total=2, connection_timeout=5, read_timeout=30
                             ).get_container_client("application-uploads")


def exists(blob_id):
    # A checklist row can outlive a blob. Only a confirmed 404 counts as absent.
    return container().get_blob_client(str(blob_id)).exists()


def discard(blob_id):
    try:
        container().delete_blob(str(blob_id))
    except Exception:
        # The wrapped key is gone. Storage lifecycle also removes orphan ciphertext.
        log.warning("application_upload_cleanup_failed id=%s", blob_id)


def unwrap(wrapped):
    return decrypt_field(wrapped, key_name=KEY_NAME).encode()


def seal(key, metadata):
    return Fernet(key).encrypt(metadata.model_dump_json().encode())


def store(scope, metadata, upload, previous):
    state = get_app_state(*scope[:2])
    if not state or state.program != scope[1]:
        raise HTTPException(409, "Open the application first")
    blob_id = uuid4()
    key = Fernet.generate_key()
    wrapped = encrypt_field(key.decode(), key_name=KEY_NAME)
    nonce = os.urandom(12)
    # Derive a separate key for file content and bind it to this blob.
    cipher = AESGCM(hashlib.sha256(b"file:" + key).digest())
    payload = nonce + cipher.encrypt(nonce, upload.data, blob_id.bytes)
    slot = hashlib.sha256(metadata.item.encode()).hexdigest()
    with db.connection() as conn:
        if not conn.execute("SELECT id FROM cases WHERE id=%s AND owner_user_id=%s FOR UPDATE",
                            (scope[0], scope[2])).fetchone():
            raise HTTPException(404, "case not found")
        rows = conn.execute("""SELECT slot, blob_id FROM application_uploads
            WHERE case_id=%s AND program=%s AND owner_id=%s AND expires_at > now()""", scope).fetchall()
        current = dict(rows).get(slot)
        if current != previous and (previous is not None or exists(current)):
            raise HTTPException(409, "Document changed. Reload the application.")
        if not current and len(rows) >= 40:
            raise HTTPException(409, "Upload limit reached")
        container().upload_blob(str(blob_id), payload, overwrite=False)
        conn.execute("""INSERT INTO application_uploads
            (case_id, program, owner_id, slot, blob_id, mime, wrapped_key, metadata)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (case_id, program, owner_id, slot) DO UPDATE SET
            blob_id=excluded.blob_id, mime=excluded.mime, wrapped_key=excluded.wrapped_key,
            metadata=excluded.metadata, expires_at=excluded.expires_at""",
            (*scope, slot, blob_id, MIME[upload.kind], wrapped, seal(key, metadata)))
    if previous:
        discard(previous)
    log.info("application_upload_saved id=%s", blob_id)
    return {"id": blob_id}


async def bounded_body(request, limit):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, "Upload too large")
        data.extend(chunk)
    return bytes(data)


@router.post("")
async def save_upload(request: Request, previous: UUID | None = None, scope=Depends(owner)):
    # Four-byte big-endian JSON length, UTF-8 metadata, then the original binary.
    body = await bounded_body(request, MAX_BYTES + MAX_METADATA + 4)
    length = int.from_bytes(body[:4], "big")
    if length > MAX_METADATA:
        raise HTTPException(413, "Metadata too large")
    try:
        metadata = Metadata.model_validate_json(body[4:4 + length])
        upload = Upload.parse(body[4 + length:])
    except ValidationError:
        raise HTTPException(422, "Invalid upload metadata") from None
    except DocumentError as exc:
        raise HTTPException(HTTP_STATUS[exc.code], exc.code.value) from None
    return await run_in_threadpool(store, scope, metadata, upload, previous)


_SCOPE = "case_id=%s AND program=%s AND owner_id=%s AND expires_at > now()"


@router.get("")
def list_uploads(response: Response, scope=Depends(owner)):
    response.headers["Cache-Control"] = "private, no-store"
    with db.connection() as conn:
        rows = conn.execute(f"""SELECT blob_id, mime, wrapped_key, metadata
            FROM application_uploads WHERE {_SCOPE}""", scope).fetchall()
    return [dict(json.loads(Fernet(unwrap(wrapped)).decrypt(bytes(data))),
                 id=blob_id, type=mime) for blob_id, mime, wrapped, data in rows if exists(blob_id)]


def lookup(scope, blob_id):
    with db.connection() as conn:
        row = conn.execute(f"""SELECT mime, wrapped_key, metadata FROM application_uploads
            WHERE {_SCOPE} AND blob_id=%s""", (*scope, blob_id)).fetchone()
    if not row:
        raise HTTPException(404, "Document not found")
    return row


@router.get("/{blob_id}")
def download(blob_id: UUID, scope=Depends(owner)):
    mime, wrapped, _ = lookup(scope, blob_id)
    key = unwrap(wrapped)
    payload = container().download_blob(str(blob_id)).readall()
    cipher = AESGCM(hashlib.sha256(b"file:" + key).digest())
    data = cipher.decrypt(payload[:12], payload[12:], blob_id.bytes)
    log.info("application_upload_read id=%s", blob_id)
    return Response(data, media_type=mime, headers={"Cache-Control": "private, no-store",
                    "Content-Disposition": "attachment", "X-Content-Type-Options": "nosniff"})


@router.patch("/{blob_id}")
def update(blob_id: UUID, body: Metadata, scope=Depends(owner)):
    if len(body.model_dump_json().encode()) > MAX_METADATA:
        raise HTTPException(413, "Metadata too large")
    _, wrapped, data = lookup(scope, blob_id)
    key = unwrap(wrapped)
    old = Metadata.model_validate_json(Fernet(key).decrypt(bytes(data)))
    if old.item != body.item:
        raise HTTPException(409, "Document changed")
    with db.connection() as conn:
        if not conn.execute(f"""UPDATE application_uploads SET metadata=%s
                WHERE {_SCOPE} AND blob_id=%s AND metadata=%s""",
                (seal(key, body), *scope, blob_id, data)).rowcount:
            raise HTTPException(409, "Document changed")
    return {"id": blob_id}


@router.delete("/{blob_id}")
def delete(blob_id: UUID, scope=Depends(owner)):
    with db.connection() as conn:
        if not conn.execute(f"DELETE FROM application_uploads WHERE {_SCOPE} AND blob_id=%s",
                            (*scope, blob_id)).rowcount:
            raise HTTPException(404, "Document not found")
    discard(blob_id)
    log.info("application_upload_deleted id=%s", blob_id)
    return {"deleted": True}
