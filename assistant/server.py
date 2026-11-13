"""Tiny local web server (standard library only) for the visual dashboard.

GET  /               dashboard (web/index.html)
GET  /api/state      current state as JSON
GET  /api/events     Server-Sent Events stream of state updates
POST /api/key        {"key": "B", "shift": false}   - a shortcut press
POST /api/open       {"app", "title", "site"}       - simulate opening a window
POST /api/focus      {"id"}                         - simulate clicking a window
POST /api/close      {"id"}
POST /api/blocklist  {"add": "..."} or {"remove": "..."}
"""
from __future__ import annotations

import json
import mimetypes
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .core import Assistant

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class App:
    """Wraps the Assistant with a lock and change notifications."""

    def __init__(self, assistant: Assistant, extra: dict | None = None):
        self.assistant = assistant
        self.extra = extra or {}
        self.cond = threading.Condition()
        self.version = 0
        self.last_key: dict | None = None

    def mutate(self, fn, *args, **kwargs):
        with self.cond:
            result = fn(*args, **kwargs)
            self.version += 1
            self.cond.notify_all()
            return result

    def press(self, key: str, shift: bool = False, source: str = "dashboard"):
        """A shortcut press from either the global listener or the dashboard.

        When the dashboard is focused both see the same key press, so a press
        from the *other* source within 0.5 s is treated as a duplicate.
        """
        key = key.upper()
        print(f"[key] {source}: {'Shift + ' if shift else ''}{key}", flush=True)
        now = time.monotonic()
        lk = self.last_key
        if lk and lk["key"] == key and lk["shift"] == shift and lk["source"] != source \
                and now - lk["at"] < 0.5:
            return
        def do():
            self.last_key = {"key": key, "shift": shift, "source": source, "at": now,
                             "n": (lk["n"] + 1) if lk else 1}
            self.assistant.handle_key(key, shift)
        self.mutate(do)

    def snapshot(self) -> dict:
        lk = self.last_key
        return {**self.assistant.to_dict(), **self.extra,
                "last_key": {k: lk[k] for k in ("key", "shift", "n")} if lk else None}


def make_handler(app: App):
    a = app.assistant

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the terminal quiet
            pass

        def _json(self, obj, status=200):
            body = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/api/state":
                with app.cond:
                    return self._json(app.snapshot())
            if path == "/api/events":
                return self._events()
            return self._static(path)

        def _static(self, path: str):
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            target = (WEB_DIR / rel).resolve()
            if not target.is_relative_to(WEB_DIR) or not target.is_file():
                self.send_error(404)
                return
            body = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            last = -1
            try:
                while True:
                    with app.cond:
                        app.cond.wait_for(lambda: app.version != last, timeout=15)
                        data = json.dumps(app.snapshot()) if app.version != last else None
                        last = app.version
                    self.wfile.write(f"data: {data}\n\n".encode() if data else b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                return

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError):
                return self._json({"error": "bad json"}, 400)

            if path == "/api/key":
                app.press(str(body.get("key", "")), bool(body.get("shift")), "dashboard")
            elif path == "/api/open":
                app.mutate(a.open_window, str(body.get("app", "")), str(body.get("title", "")),
                           body.get("site") or None)
            elif path == "/api/focus":
                app.mutate(a.focus_window, int(body.get("id", 0)))
            elif path == "/api/close":
                app.mutate(a.close_window, int(body.get("id", 0)))
            elif path == "/api/blocklist":
                if body.get("add"):
                    app.mutate(a.add_entry, str(body["add"]))
                elif body.get("remove"):
                    app.mutate(a.remove_entry, str(body["remove"]))
            else:
                return self._json({"error": "not found"}, 404)
            return self._json({"ok": True})

    return Handler


def serve(app: App, host: str, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), make_handler(app))
    server.daemon_threads = True
    return server
