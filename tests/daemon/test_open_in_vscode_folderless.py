"""The session notes open in the VS Code window that has no folder (the notes pad)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from daemon.adapters import macos


def _window(folders, opened):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            assert self.headers["x-relay-token"] == "tok"
            self._reply({"ok": True, "app": "vscode", "folders": folders})

        def do_POST(self):
            length = int(self.headers["Content-Length"])
            opened.append(json.loads(self.rfile.read(length))["path"])
            self._reply({"ok": True})

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def registry(tmp_path, monkeypatch):
    monkeypatch.setattr(macos, "_IDE_REGISTRY", tmp_path)
    servers = []
    yield tmp_path, servers
    for s in servers:
        s.shutdown()


def _register(registry, name, server):
    folder, servers = registry
    servers.append(server)
    (folder / f"vscode-{name}.json").write_text(
        json.dumps({"port": server.server_address[1], "token": "tok"})
    )


def test_opens_in_the_window_without_a_folder(registry, monkeypatch):
    in_project, in_notes = [], []
    _register(registry, "1", _window([{"path": "/w/petclinic"}], in_project))
    _register(registry, "2", _window([], in_notes))
    monkeypatch.setattr(macos.subprocess, "run", lambda *a, **k: pytest.fail("fell back to open -a"))

    macos.open_in_vscode("/notes/x - notes.txt")

    assert in_notes == ["/notes/x - notes.txt"]
    assert in_project == []


def test_falls_back_to_open_when_every_window_has_a_folder(registry, monkeypatch):
    _register(registry, "1", _window([{"path": "/w/petclinic"}], []))
    (registry[0] / "vscode-9.json").write_text(json.dumps({"port": 1, "token": "dead"}))
    calls = []
    monkeypatch.setattr(macos.subprocess, "run", lambda cmd, **k: calls.append(cmd))

    macos.open_in_vscode("/notes/x - notes.txt")

    assert calls == [["open", "-a", "Visual Studio Code", "/notes/x - notes.txt"]]
