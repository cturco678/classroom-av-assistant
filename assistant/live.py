"""Optional live mode (macOS): watch the REAL frontmost window on this laptop.

When you open e.g. Gmail in Chrome, the dashboard's simulated classroom screens
go dark and the chime plays - the background blocker reacting to your actual
desktop. Window titles need Accessibility permission for the terminal app
(System Settings > Privacy & Security > Accessibility); without it only the
app name is seen.
"""
from __future__ import annotations

import subprocess
import threading
import time

SCRIPT = '''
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

IGNORE_APPS = {"loginwindow", "ScreenSaverEngine", "Dock"}


def frontmost() -> tuple[str, str] | None:
    try:
        out = subprocess.run(["osascript", "-e", SCRIPT], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    app, _, title = out.stdout.rstrip("\n").partition("\n")
    return app.strip(), title.strip()


class LiveWatcher(threading.Thread):
    def __init__(self, app, dashboard_title: str, interval: float = 1.0):
        super().__init__(daemon=True)
        self.app = app
        self.dashboard_title = dashboard_title
        self.interval = interval
        self._last: tuple[str, str] | None = None

    def run(self):
        while True:
            cur = frontmost()
            if cur and cur != self._last:
                self._last = cur
                app_name, title = cur
                # Ignore the dashboard itself so it doesn't count as "the lecture".
                if app_name not in IGNORE_APPS and self.dashboard_title not in title:
                    self.app.mutate(self.app.assistant.live_focus, app_name, title)
            time.sleep(self.interval)
