"""Optional live mode: watch the REAL frontmost window on this computer.

When you open e.g. Gmail in Chrome, the dashboard's simulated classroom screens
go dark and the chime plays: the background blocker reacting to your actual
desktop.

* Windows: uses built-in Windows functions; no permissions needed.
* macOS:   uses AppleScript; window titles need Accessibility permission for
           your terminal app (without it only the app name is seen).
"""
from __future__ import annotations

import re
import subprocess
import sys
import threading
import time
from pathlib import Path

# ----------------------------------------------------------------- helpers
# Windows .exe name -> friendly app name (anything else uses the file name)
EXE_NAMES = {
    "chrome": "Google Chrome", "msedge": "Microsoft Edge", "firefox": "Firefox",
    "brave": "Brave Browser", "opera": "Opera",
    "powerpnt": "Microsoft PowerPoint", "winword": "Microsoft Word", "excel": "Microsoft Excel",
    "outlook": "Microsoft Outlook", "olk": "Microsoft Outlook", "ms-teams": "Microsoft Teams",
    "teams": "Microsoft Teams", "code": "Visual Studio Code", "slack": "Slack",
    "whatsapp": "WhatsApp", "discord": "Discord", "zoom": "Zoom", "explorer": "File Explorer",
    "windowsterminal": "Windows Terminal", "cmd": "Command Prompt", "powershell": "PowerShell",
    "acrobat": "Adobe Acrobat", "notepad": "Notepad",
}
# Store apps (WhatsApp, Calendar, Mail...) all run inside this host process;
# for those the window title is the best app name we have.
FRAME_HOSTS = {"applicationframehost"}

# Browsers append their own name to the page title: "Inbox - Gmail - Google Chrome".
_BROWSER_SUFFIX = re.compile(
    r"\s+[-–—]\s+(Google Chrome|Microsoft​?\s?Edge|Mozilla Firefox|Firefox|Brave|Opera)$"
)

IGNORE_APPS = {"loginwindow", "ScreenSaverEngine", "Dock"}
IGNORE_TITLES = {"Program Manager", "Task Switching", "Task View", "Search", "Start",
                 "Notification Center", "Action center"}


def clean_title(title: str) -> str:
    """Drop the browser's own name from the end of a window title."""
    title = title.strip()
    # Edge also adds "and 3 more pages - Personal" style segments before its name
    title = _BROWSER_SUFFIX.sub("", title)
    title = re.sub(r"\s+and \d+ more pages?(\s+[-–—]\s+[^-–—]+)?$", "", title)
    return title.strip()


def app_name_from_exe(exe_path: str, title: str) -> str:
    stem = Path(exe_path.replace("\\", "/")).stem.lower() if exe_path else ""
    if stem in FRAME_HOSTS:
        return title or "Windows app"
    return EXE_NAMES.get(stem, Path(exe_path.replace("\\", "/")).stem if exe_path else "Unknown app")


# ----------------------------------------------------------------- macOS
_MAC_SCRIPT = '''
tell application "System Events"
  set p to first application process whose frontmost is true
  set appName to name of p
  set winTitle to ""
  try
    set winTitle to name of front window of p
  end try
end tell
return appName & linefeed & winTitle
'''


def _frontmost_mac() -> tuple[str, str] | None:
    try:
        out = subprocess.run(["osascript", "-e", _MAC_SCRIPT], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    app, _, title = out.stdout.rstrip("\n").partition("\n")
    return app.strip(), title.strip()


# ----------------------------------------------------------------- Windows
def _frontmost_windows() -> tuple[str, str] | None:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    kernel32 = ctypes.WinDLL("kernel32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    title = buf.value

    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe = ""
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if handle:
        size = wintypes.DWORD(1024)
        pbuf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, pbuf, ctypes.byref(size)):
            exe = pbuf.value
        kernel32.CloseHandle(handle)
    return app_name_from_exe(exe, title), title


def frontmost() -> tuple[str, str] | None:
    """(app name, cleaned window title) of the window in front, or None."""
    if sys.platform == "win32":
        cur = _frontmost_windows()
    elif sys.platform == "darwin":
        cur = _frontmost_mac()
    else:
        return None
    if not cur:
        return None
    return cur[0], clean_title(cur[1])


def supported() -> bool:
    return sys.platform in ("win32", "darwin")


class LiveWatcher(threading.Thread):
    def __init__(self, app, dashboard_title: str, interval: float = 1.0):
        super().__init__(daemon=True)
        self.app = app
        self.dashboard_title = dashboard_title
        self.interval = interval
        self._last: tuple[str, str] | None = None

    def run(self):
        while True:
            try:
                cur = frontmost()
            except Exception as e:  # keep watching even if one check fails
                print(f"[live] {e}", flush=True)
                cur = None
            if cur and cur != self._last:
                self._last = cur
                app_name, title = cur
                # Ignore the dashboard itself and desktop chrome (taskbar, Start menu...).
                # (On Windows an untitled window is the taskbar/desktop; on a Mac it just
                # means no Accessibility permission, so the app name is still useful.)
                untitled_windows = sys.platform == "win32" and not title
                if (app_name not in IGNORE_APPS and title not in IGNORE_TITLES
                        and not untitled_windows and self.dashboard_title not in title):
                    self.app.mutate(self.app.assistant.live_focus, app_name, title)
            time.sleep(self.interval)
