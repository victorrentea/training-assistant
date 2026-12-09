"""macOS adapter — real implementations using osascript, plistlib, subprocess.

This module provides the real macOS-specific functionality:
- Local beep sound
- Google Drive process detection

For Docker/Linux testing, swap this with daemon.adapters.stub.
"""

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

# ── Beep ────────────────────────────────────────────────────────────────────

def beep() -> None:
    """Play a beep sound via osascript."""
    try:
        subprocess.run(
            ["osascript", "-e", "beep"],
            capture_output=True, text=True, timeout=2, check=False,
        )
    except Exception:
        pass


# ── Open file in editor ───────────────────────────────────────────────────────

_IDE_REGISTRY = Path.home() / ".walkie-talkie" / "ide"


def _folderless_vscode_window():
    """(port, token) of the VS Code window that has no folder open, or None.

    That window is the trainer's notes pad (loose notes, Untitled-N, the dated
    session notes). Every victor-vsc extension host publishes its listener in
    ~/.walkie-talkie/ide/vscode-<pid>.json; /ping answers with the window's
    folders, and the notes window is the one with none.
    """
    for entry_file in sorted(_IDE_REGISTRY.glob("vscode-*.json")):
        try:
            entry = json.loads(entry_file.read_text(encoding="utf-8"))
            port, token = int(entry["port"]), str(entry["token"])
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/ping", headers={"x-relay-token": token}
            )
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                ping = json.loads(resp.read().decode("utf-8"))
        except Exception:
            continue  # a dead window leaves its file behind; skip it
        if ping.get("app") == "vscode" and ping.get("folders") == []:
            return port, token
    return None


def _open_in_folderless_window(path) -> bool:
    """Open `path` in the no-folder VS Code window and raise it. False = no such window."""
    window = _folderless_vscode_window()
    if not window:
        return False
    port, token = window
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/open-file",
            data=json.dumps({"path": str(path)}).encode("utf-8"),
            headers={"x-relay-token": token, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def open_in_vscode(path) -> None:
    """Open a file in Visual Studio Code. Best-effort; never raises.

    Into the window with no folder open when there is one: `open -a` lands in the
    last-active window, usually a project window, and the trainer then had to drag
    the session notes over to the notes window by hand.
    """
    try:
        if _open_in_folderless_window(path):
            return
    except Exception:
        pass
    try:
        subprocess.run(
            ["open", "-a", "Visual Studio Code", str(path)],
            capture_output=True, text=True, timeout=5, check=False,
        )
    except Exception:
        pass


# ── Google Drive process detection ──────────────────────────────────────────

def is_google_drive_running() -> bool:
    """Check if the Google Drive desktop app is running."""
    if sys.platform != "darwin":
        return True
    try:
        proc = subprocess.run(
            ["pgrep", "-x", "Google Drive"],
            capture_output=True, text=True, check=False,
        )
        return proc.returncode == 0
    except Exception:
        return True
