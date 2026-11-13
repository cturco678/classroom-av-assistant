"""Audio feedback: a discreet chime followed by speech.

Uses the built-in macOS `say` and `afplay` commands (no installs needed).
A new message interrupts the previous one, the way a screen reader does.
On other platforms (or with --mute) messages are printed instead.
"""
from __future__ import annotations

import shutil
import subprocess
import threading

SOUNDS = {
    "warn": "/System/Library/Sounds/Tink.aiff",   # possibly sensitive window
    "block": "/System/Library/Sounds/Glass.aiff",  # something was blocked
}


class Speaker:
    def __init__(self, enabled: bool = True, voice: str | None = None, rate: int = 210):
        self.enabled = enabled and shutil.which("say") is not None
        self.voice = voice
        self.rate = rate
        self._lock = threading.Lock()
        self._gen = 0
        self._proc: subprocess.Popen | None = None

    def __call__(self, text: str, sound: str | None = None):
        print(f"[speak{'/' + sound if sound else ''}] {text}", flush=True)
        if not self.enabled:
            return
        with self._lock:
            self._gen += 1
            gen = self._gen
            if self._proc and self._proc.poll() is None:
                self._proc.terminate()
        threading.Thread(target=self._run, args=(gen, text, sound), daemon=True).start()

    def _start(self, gen: int, cmd: list[str]) -> subprocess.Popen | None:
        with self._lock:
            if gen != self._gen:
                return None
            self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return self._proc

    def _run(self, gen: int, text: str, sound: str | None):
        path = SOUNDS.get(sound or "")
        if path and shutil.which("afplay"):
            p = self._start(gen, ["afplay", path])
            if p is None:
                return
            p.wait()
        cmd = ["say", "-r", str(self.rate)]
        if self.voice:
            cmd += ["-v", self.voice]
        p = self._start(gen, cmd + ["--", text])
        if p:
            p.wait()
