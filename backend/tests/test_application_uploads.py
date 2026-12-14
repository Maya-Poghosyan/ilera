"""Real account checks and Postgres, with in-memory substitutes for Azure and Key Vault."""
import json
from contextlib import nullcontext
from types import SimpleNamespace

from cryptography.fernet import Fernet

from app.applications import uploads
from app.applications.state import ApplicationState, save_app_state
from app.core import db, field_crypto
from tests.factories import auth_headers, new_case, new_user


class Blobs(dict):
    def get_blob_client(self, key):
        return SimpleNamespace(exists=lambda: key in self)

    def upload_blob(self, key, data, overwrite):
        assert not overwrite and key not in self
        self[key] = data

    def download_blob(self, key):
        return SimpleNamespace(readall=lambda: self[key])

    def delete_blob(self, key):
        del self[key]


def test_owned_uploads(client, monkeypatch):
    blobs = Blobs()
    secret = SimpleNamespace(value=Fernet.generate_key().decode(), properties=SimpleNamespace(version="v1"))

    def get_secret(name, version=None):
        assert name == "ilera-application-uploads-key" and version in (None, "v1")
        return secret

    monkeypatch.setattr(uploads, "container", lambda: blobs)
    monkeypatch.setattr(field_crypto, "_vault", lambda: nullcontext(SimpleNamespace(get_secret=get_secret)))
    user = new_user()
    case = new_case(user)
    save_app_state(ApplicationState(case_id=case, program="IHSS"))
    headers = auth_headers(user)
    other = auth_headers(new_user())
    url = f"/api/applications/{case}/IHSS/uploads"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=other).status_code == 404
    assert client.get(f"/api/applications/{new_case()}/IHSS/uploads", headers=headers).status_code == 404
    meta = dict(item="Photo ID", name="private.pdf", reading=True, filled={})
    encoded = json.dumps(meta).encode()
    prefix = len(encoded).to_bytes(4, "big") + encoded
    file = b"%PDF-1.5 test content"
    assert client.post(url, headers=headers, content=prefix + b"invalid").status_code == 415
    assert not blobs
    response = client.post(url, headers=headers, content=prefix + file)
    assert response.status_code == 200, response.text
    key = response.json()["id"]
    path = f"{url}/{key}"
    assert file not in next(iter(blobs.values()))
    with db.connection() as conn:
        raw = conn.execute("SELECT metadata FROM application_uploads WHERE blob_id=%s", (key,)).fetchone()[0]
        assert b"private.pdf" not in bytes(raw)
    assert client.get(path, headers=other).status_code == 404
    assert client.delete(path, headers=other).status_code == 404
    assert client.get(path.replace("IHSS", "Other"), headers=headers).status_code == 404
    assert client.get(path, headers=headers).content == file
    meta.update(reading=False, confirmed=True, filled={"field": "example"})
    assert client.patch(path, headers=headers, json=meta).status_code == 200
    saved = client.get(url, headers=headers)
    assert "no-store" in saved.headers["cache-control"]
    assert saved.json()[0]["filled"] == meta["filled"]
    assert client.post(url, headers=headers, content=prefix + file).status_code == 409
    replacement = client.post(url + "?previous=" + key, headers=headers, content=prefix + file + b"2")
    new_key = replacement.json()["id"]
    assert client.get(path, headers=headers).status_code == 404
    assert client.delete(path, headers=headers).status_code == 404
    assert len(blobs) == 1
    assert client.delete(f"{url}/{new_key}", headers=headers).status_code == 200
    assert not blobs
    assert client.get(url, headers=headers).json() == []

    missing = client.post(url, headers=headers, content=prefix + file).json()["id"]
    blobs.delete_blob(missing)
    assert client.get(url, headers=headers).json() == []

    expired = client.post(url, headers=headers, content=prefix + file).json()["id"]
    with db.connection() as conn:
        conn.execute("UPDATE application_uploads SET expires_at=now() WHERE blob_id=%s", (expired,))
    assert client.get(url, headers=headers).json() == []
    assert client.get(f"{url}/{expired}", headers=headers).status_code == 404
