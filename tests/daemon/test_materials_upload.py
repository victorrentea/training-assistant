import io
import types
import zipfile

import pytest

from daemon.materials.upload import build_multipart, handle_build_materials_zip


@pytest.fixture(autouse=True)
def _no_live_daemon(monkeypatch):
    """The copy of the participant site is snapshotted from the daemon on loopback; a
    daemon running on this machine must not leak into these tests."""
    monkeypatch.setattr("daemon.materials.offline_copy._local_fetch", lambda path: None)


def _config(tmp_path):
    return types.SimpleNamespace(
        session_folder=tmp_path,
        server_url="https://interact.example.test",
        host_username="host",
        host_password="secret",
    )


def test_build_multipart_encodes_fields_and_file():
    body, boundary = build_multipart(
        {"session_id": "e2etst", "filename": "Session.zip"}, ("Session.zip", b"PK\x03\x04")
    )
    assert f"--{boundary}".encode() in body
    assert b'name="session_id"' in body
    assert b"e2etst" in body
    assert b'name="file"; filename="Session.zip"' in body
    assert b"PK\x03\x04" in body
    assert body.endswith(f"--{boundary}--\r\n".encode())


def test_build_multipart_without_file_part():
    body, boundary = build_multipart({"session_id": "e2etst", "error": "boom"}, None)
    assert b'name="error"' in body
    assert b"boom" in body
    assert b'name="file"' not in body


def test_handler_posts_archive(tmp_path, monkeypatch):
    (tmp_path / "ai-summary.md").write_text("summary", encoding="utf-8")
    posted = {}

    def _fake_post(url, body, boundary, config):
        posted["url"] = url
        posted["body"] = body

    monkeypatch.setattr("daemon.materials.upload.post_multipart", _fake_post)
    handle_build_materials_zip({"session_id": "e2etst"}, _config(tmp_path))

    assert posted["url"] == "https://interact.example.test/api/materials/zip/upload"
    assert b'name="file"' in posted["body"]
    assert b'name="error"' not in posted["body"]


def test_handler_reports_error_when_folder_missing(tmp_path, monkeypatch):
    posted = {}

    def _fake_post(url, body, boundary, config):
        posted["body"] = body

    monkeypatch.setattr("daemon.materials.upload.post_multipart", _fake_post)
    config = _config(tmp_path / "missing")
    handle_build_materials_zip({"session_id": "e2etst"}, config)

    assert b'name="error"' in posted["body"]
    assert b'name="file"' not in posted["body"]


def test_handler_reports_error_when_zip_too_large(tmp_path, monkeypatch):
    import daemon.materials.zip_builder as builder

    monkeypatch.setattr(builder, "MAX_ZIP_BYTES", 16)
    (tmp_path / "payload.bin").write_bytes(bytes(range(256)) * 64)
    posted = {}

    def _fake_post(url, body, boundary, config):
        posted["body"] = body

    monkeypatch.setattr("daemon.materials.upload.post_multipart", _fake_post)
    handle_build_materials_zip({"session_id": "e2etst"}, _config(tmp_path))

    assert b'name="error"' in posted["body"]
    assert b"limit" in posted["body"]


def test_handler_survives_no_session_folder_configured(monkeypatch):
    posted = {}

    def _fake_post(url, body, boundary, config):
        posted["body"] = body

    monkeypatch.setattr("daemon.materials.upload.post_multipart", _fake_post)
    config = types.SimpleNamespace(
        session_folder=None,
        server_url="https://interact.example.test",
        host_username="host",
        host_password="secret",
    )
    handle_build_materials_zip({"session_id": "e2etst"}, config)

    assert b'name="error"' in posted["body"]


def test_handler_names_the_viewed_decks_for_railway(tmp_path, monkeypatch):
    from daemon.misc.state import misc_state

    (tmp_path / "ai-summary.md").write_text("summary", encoding="utf-8")
    posted = {}
    monkeypatch.setattr(
        "daemon.materials.upload.post_multipart",
        lambda url, body, boundary, config: posted.update(body=body),
    )
    monkeypatch.setattr(misc_state, "slides_viewed", [
        {"slug": "agentic-engineering", "page": 3, "seconds": 6011},
        {"slug": "bio-victor", "page": 1, "seconds": 4},
    ])
    monkeypatch.setattr(misc_state, "slides_catalog", {
        "agentic-engineering": {"title": "Agentic Engineering 🔥", "drive_export_url": "https://drive/ae"},
        "bio-victor": {"title": "About Victor", "drive_export_url": "https://drive/bio"},
    })

    handle_build_materials_zip({"session_id": "e2etst"}, _config(tmp_path))

    assert b'name="decks"' in posted["body"]
    assert b'"filename": "Agentic Engineering.pdf"' in posted["body"]
    assert b"bio-victor" not in posted["body"]


def test_handler_adds_the_offline_site_and_writes_the_drive_copy(tmp_path, monkeypatch):
    (tmp_path / "ai-summary.md").write_text("summary", encoding="utf-8")
    answers = {"state": {"session_name": "S", "wiki_updated_at": None}, "notes": {"notes_content": "n"}}
    monkeypatch.setattr("daemon.materials.offline_copy._local_fetch", lambda path: answers.get(path))
    posted = {}
    monkeypatch.setattr(
        "daemon.materials.upload.post_multipart",
        lambda url, body, boundary, config: posted.update(body=body),
    )

    handle_build_materials_zip({"session_id": "e2etst"}, _config(tmp_path))

    start = posted["body"].index(b"PK\x03\x04")
    with zipfile.ZipFile(io.BytesIO(posted["body"][start:])) as archive:
        names = archive.namelist()
    assert "ai-summary.md" in names
    assert "interact/index.html" in names
    assert "interact/offline-data.js" in names
    assert "interact.zip" not in names
    assert (tmp_path / "interact.zip").is_file()


def test_failed_upload_is_reported_so_railway_stops_waiting(tmp_path, monkeypatch):
    import urllib.error

    (tmp_path / "ai-summary.md").write_text("summary", encoding="utf-8")
    bodies = []

    def _fake_post(url, body, boundary, config):
        bodies.append(body)
        if b'name="file"' in body:
            raise urllib.error.URLError("The write operation timed out")

    monkeypatch.setattr("daemon.materials.upload.post_multipart", _fake_post)
    handle_build_materials_zip({"session_id": "e2etst"}, _config(tmp_path))

    assert len(bodies) == 2
    assert b'name="error"' in bodies[1]
    assert b"write operation timed out" in bodies[1]
