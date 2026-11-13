"""Audio feedback: a discreet chime followed by speech. Works on macOS and Windows.

* macOS:   built-in `say` (speech) and `afplay` (chimes).
* Windows: the built-in Windows voice (System.Speech via one long-running,
           hidden PowerShell process) and Windows system sounds (winsound).
* Anything else, or --mute: messages are printed only.

A new message interrupts the previous one, the way a screen reader does.
"""
from __future__ import annotations

import base64
import shutil
import subprocess
import sys
import threading

MAC_SOUNDS = {
    "warn": "/System/Library/Sounds/Tink.aiff",   # possibly sensitive window
    "block": "/System/Library/Sounds/Glass.aiff",  # something was blocked
}
WIN_SOUNDS = {
    "warn": "SystemAsterisk",
    "block": "SystemExclamation",
}

# Reads one message per line from stdin; each new line cancels the current speech.
_PS_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.Rate = __RATE__
__VOICE__
$in = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), [System.Text.Encoding]::UTF8)
while ($true) {
  $line = $in.ReadLine()
  if ($line -eq $null) { break }
  $s.SpeakAsyncCancelAll()
  if ($line.Trim().Length -gt 0) { [void]$s.SpeakAsync($line) }
}
"""


def _sapi_rate(wpm: int) -> int:
    """Map words-per-minute (macOS style) to the Windows -10..10 scale (0 is about 180 wpm)."""
    return max(-10, min(10, round((wpm - 180) / 15)))


class Speaker:
    def __init__(self, enabled: bool = True, voice: str | None = None, rate: int = 210):
        self.voice = voice
        self.rate = rate
        self.backend: str | None = None
        if enabled:
            if sys.platform == "darwin" and shutil.which("say"):
                self.backend = "mac"
            elif sys.platform == "win32" and shutil.which("powershell"):
                self.backend = "windows"
        self._lock = threading.Lock()
        self._gen = 0
        self._proc: subprocess.Popen | None = None  # mac: current say/afplay
        self._ps: subprocess.Popen | None = None    # windows: long-running speech process

    @property
    def enabled(self) -> bool:
        return self.backend is not None

    def __call__(self, text: str, sound: str | None = None):
        print(f"[speak{'/' + sound if sound else ''}] {text}", flush=True)
        if not self.backend:
            return
        with self._lock:
            self._gen += 1
            gen = self._gen
            if self._proc and self._proc.poll() is None:
                self._proc.terminate()
        target = self._run_mac if self.backend == "mac" else self._run_windows
        threading.Thread(target=target, args=(gen, text, sound), daemon=True).start()

    # ------------------------------------------------------------------ macOS
    def _start(self, gen: int, cmd: list[str]) -> subprocess.Popen | None:
        with self._lock:
            if gen != self._gen:
                return None
            self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return self._proc

    def _run_mac(self, gen: int, text: str, sound: str | None):
        path = MAC_SOUNDS.get(sound or "")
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

    # ---------------------------------------------------------------- Windows
    def _windows_proc(self) -> subprocess.Popen | None:
        if self._ps and self._ps.poll() is None:
            return self._ps
        voice = ""
        if self.voice:
            voice = "try { $s.SelectVoice('" + self.voice.replace("'", "''") + "') } catch {}"
        script = _PS_SCRIPT.replace("__RATE__", str(_sapi_rate(self.rate))).replace("__VOICE__", voice)
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        try:
            self._ps = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-EncodedCommand", encoded],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as e:
            print(f"[speech] could not start Windows speech: {e}", flush=True)
            self.backend = None
            return None
        return self._ps

    def _send_windows(self, line: str):
        data = (line.replace("\r", " ").replace("\n", " ") + "\n").encode("utf-8")
        for _ in range(2):  # restart the speech process once if it died
            p = self._windows_proc()
            if p is None:
                return
            try:
                p.stdin.write(data)
                p.stdin.flush()
                return
            except (BrokenPipeError, OSError):
                self._ps = None

    def _run_windows(self, gen: int, text: str, sound: str | None):
        with self._lock:
            self._send_windows("")  # stop whatever is being said right now
        alias = WIN_SOUNDS.get(sound or "")
        if alias:
            try:
                import winsound
                winsound.PlaySound(alias, winsound.SND_ALIAS | winsound.SND_NODEFAULT)
            except Exception:
                pass
        with self._lock:
            if gen == self._gen:
                self._send_windows(text)
