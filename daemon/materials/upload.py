"""Handle Railway's build_materials_zip request: zip the session folder and upload it.

Not a background mirror (see dc1228ea) — this only runs when Railway asks,
which only happens when a participant clicks the download button.
"""
from __future__ import annotations

import base64
import json
import ssl
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from daemon import log
from daemon.materials.offline_site import DRIVE_ZIP, SITE_DIR, OfflineDeck
from daemon.materials.viewed_decks import ZipDeck, select_viewed_decks
from daemon.materials.zip_builder import (
    ZipTooLargeError,
    build_session_zip,
    session_zip_filename,
)
from daemon.misc.state import misc_state
from daemon.slides import seen_slides
from daemon.slides.seen_slides import is_seen_slug

_UPLOAD_PATH = "/api/materials/zip/upload"
_TIMEOUT_S = 30


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def build_multipart(
    fields: dict[str, str], file_part: tuple[str, bytes] | None
) -> tuple[bytes, str]:
    """Encode a multipart/form-data body. Returns (body, boundary)."""
    boundary = f"----materials-zip-{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    if file_part is not None:
        filename, payload = file_part
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(
            (
                f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                "Content-Type: application/zip\r\n\r\n"
            ).encode()
        )
        chunks.append(payload)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), boundary


def post_multipart(url: str, body: bytes, boundary: str, config) -> None:
    token = base64.b64encode(
        f"{config.host_username}:{config.host_password}".encode()
    ).decode("ascii")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Basic {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    with urllib.request.urlopen(request, timeout=_TIMEOUT_S, context=_ssl_context()):
        pass


def _offline_site(decks: list[ZipDeck], folder: Path) -> dict[str, bytes]:
    """The open-from-disk copy of the participant site, as the zip's interact/ folder.

    It links only the decks Railway already holds: those are the ones it will put in
    slides/. Best effort: the materials ship without it rather than not at all.
    """
    from daemon.materials.offline_copy import current_site, write_drive_zip

    try:
        cached = {slug for slug, deck in misc_state.slides_updated.items() if deck.get("status") == "cached"}
        linked = [
            OfflineDeck(title=str(misc_state.slides_catalog[d.slug].get("title") or d.slug), filename=d.filename)
            for d in decks
            if d.slug in cached
        ] + [OfflineDeck(title="Seen slides", filename=d.filename) for d in decks if is_seen_slug(d.slug)]
        files = current_site(linked)
        if files is None:
            return {}
        # Someone is taking the materials home now: the Drive folder gets today's copy too.
        drive_files = current_site() if linked else files
        if drive_files and write_drive_zip(folder, drive_files):
            log.info("materials", f"offline copy written: {DRIVE_ZIP}")
        return {f"{SITE_DIR}/{path}": content for path, content in files.items()}
    except Exception as exc:  # noqa: BLE001
        log.error("materials", f"Offline copy left out of the session zip: {exc}")
        return {}


def handle_build_materials_zip(data: dict, config) -> None:
    """Build the session zip and POST it to Railway; report failures the same way."""
    session_id = str(data.get("session_id") or "")
    folder: Path | None = getattr(config, "session_folder", None)
    url = f"{config.server_url}{_UPLOAD_PATH}"

    fields: dict[str, str] = {"session_id": session_id}
    file_part: tuple[str, bytes] | None = None

    try:
        if folder is None:
            raise FileNotFoundError("No active session folder")
        decks = select_viewed_decks(list(misc_state.slides_viewed), dict(misc_state.slides_catalog))
        seen = seen_slides.service().state()
        if seen and seen.count:  # Railway holds it already, as one more cached deck
            decks.append(ZipDeck(slug=seen.slug, filename=seen_slides.ZIP_FILENAME))
        site = _offline_site(decks, folder)
        try:
            payload = build_session_zip(folder, site)
        except ZipTooLargeError:
            if not site:
                raise
            # The materials themselves matter more than the copy of the site.
            payload = build_session_zip(folder)
        filename = session_zip_filename(folder)
        fields["filename"] = filename
        file_part = (filename, payload)
        fields["decks"] = json.dumps([deck.model_dump() for deck in decks])
        deck_names = ", ".join(deck.filename for deck in decks) or "none"
        log.info(
            "materials",
            f"↑ built session zip {filename} ({len(payload)} bytes), decks: {deck_names}",
        )
    except (FileNotFoundError, ZipTooLargeError, OSError) as exc:
        fields["error"] = str(exc)
        log.error("materials", f"Session zip build failed: {exc}")

    body, boundary = build_multipart(fields, file_part)
    try:
        post_multipart(url, body, boundary, config)
    except (urllib.error.URLError, OSError) as exc:
        log.error("materials", f"Session zip upload failed: {exc}")
        if file_part is not None:
            _report_upload_failure(url, session_id, str(exc), config)


def _report_upload_failure(url: str, session_id: str, reason: str, config) -> None:
    """A big archive can time out on a slow uplink; a few bytes of error usually still
    get through, and they release the participants Railway holds waiting for this build."""
    body, boundary = build_multipart(
        {"session_id": session_id, "error": f"Upload failed: {reason}"}, None
    )
    try:
        post_multipart(url, body, boundary, config)
    except (urllib.error.URLError, OSError) as exc:
        log.error("materials", f"Could not report the failed upload either: {exc}")
