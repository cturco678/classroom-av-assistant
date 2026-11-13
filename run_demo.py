#!/usr/bin/env python3
"""Run the Classroom AV Assistant local demo (macOS or Windows).

    python3 run_demo.py            # Mac      (on Windows:  py run_demo.py)
    python3 run_demo.py --live     # also react to the real window in front
    python3 run_demo.py --mute     # print messages instead of speaking

Shortcuts: Control+Option+letter on a Mac, Ctrl+Alt+letter on Windows.
Press the shortcut with H for help mode.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

# Window titles can contain any character; never crash printing them to an
# old Windows console.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

# If pynput (for shortcuts that work in any app) isn't available here but the
# project's .venv has it, re-launch with the .venv's Python automatically.
_ROOT = Path(__file__).resolve().parent
_VENV_PY = _ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
try:
    import pynput  # noqa: F401
except ImportError:
    in_venv = sys.prefix != sys.base_prefix
    if _VENV_PY.exists() and not in_venv and "--no-global" not in sys.argv:
        argv = [str(_VENV_PY), str(Path(__file__).resolve()), *sys.argv[1:]]
        if sys.platform == "win32":  # execv is unreliable on Windows consoles
            try:
                sys.exit(subprocess.call(argv))
            except KeyboardInterrupt:
                sys.exit(0)
        os.execv(argv[0], argv)

from assistant.core import Assistant
from assistant.server import App, serve
from assistant.speech import Speaker

DASHBOARD_TITLE = "Classroom AV Assistant"
IS_MAC = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"

MODIFIERS = {
    # name: (modifier flags, spoken label)
    "ctrl+alt": ({"ctrl": True, "alt": True, "shift": False, "meta": False},
                 "Control Option" if IS_MAC else "Control Alt"),
    "ctrl+shift": ({"ctrl": True, "alt": False, "shift": True, "meta": False}, "Control Shift"),
}


def seed(a: Assistant):
    """A typical start of lecture: slides up, demo code and course site open."""
    a.open_window("Google Chrome", "Course Website - EECS 495", site="Course Website", announce=False)
    a.open_window("Visual Studio Code", "recursion_demo.py", announce=False)
    a.open_window("Microsoft PowerPoint", "Lecture 12 - Recursion.pptx", announce=False)


def start_hotkeys(app: App, flags: dict, debug: bool):
    try:
        from assistant.hotkeys import accessibility_trusted, start_global_hotkeys
    except ImportError:
        pass
    else:
        try:
            start_global_hotkeys(lambda k, s: app.press(k, s, "global"), flags, debug=debug)
        except ImportError:
            pass
        else:
            if debug:
                print("Key test on: shortcut-style key combos are printed here.")
            trusted = accessibility_trusted()  # None on Windows: no permission needed
            app.extra["global_hotkeys"] = trusted is not False
            if trusted is False:
                print("\n  Shortcuts only work while the dashboard is focused, because macOS hasn't")
                print("  given this app permission to see key presses. To fix it:")
                print("    System Settings > Privacy & Security > Accessibility   -> turn on your Terminal app")
                print("    System Settings > Privacy & Security > Input Monitoring -> turn on your Terminal app")
                print("  then quit Terminal completely (Cmd+Q), reopen it and run the demo again.\n")
            else:
                print("Global shortcuts on: they work in any app.")
            return
    print("pynput not installed, so shortcuts only work while the dashboard is focused. To fix:")
    if IS_WINDOWS:
        print(r"  py -m venv .venv   then   .venv\Scripts\pip install -r requirements.txt")
    else:
        print("  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--mute", action="store_true", help="print instead of speaking")
    p.add_argument("--voice", help="voice name, e.g. Samantha (Mac) or 'Microsoft Zira Desktop' (Windows)")
    p.add_argument("--rate", type=int, default=210, help="speech rate (words per minute)")
    p.add_argument("--live", action="store_true", help="watch the real window in front (Mac/Windows)")
    p.add_argument("--modifier", choices=MODIFIERS, default="ctrl+alt",
                   help="shortcut modifier (ctrl+shift avoids VoiceOver's Ctrl+Option keys on a Mac)")
    p.add_argument("--no-browser", action="store_true", help="don't open the dashboard automatically")
    p.add_argument("--debug-keys", action="store_true",
                   help="print every shortcut-style key combo the global listener sees")
    p.add_argument("--no-global", action="store_true",
                   help="only accept shortcuts while the dashboard page is focused")
    args = p.parse_args()

    flags, label = MODIFIERS[args.modifier]
    speaker = Speaker(enabled=not args.mute, voice=args.voice, rate=args.rate)
    if not args.mute and not speaker.enabled:
        print("No speech engine found on this computer; messages will be printed only.")
    assistant = Assistant(speak=speaker, modifier_label=label)
    seed(assistant)
    app = App(assistant, extra={"modifier": flags, "live": args.live, "title": DASHBOARD_TITLE,
                                "global_hotkeys": False})

    if not args.no_global:
        start_hotkeys(app, flags, args.debug_keys)

    if args.live:
        from assistant.live import LiveWatcher, supported
        if supported():
            LiveWatcher(app, DASHBOARD_TITLE).start()
        else:
            print("--live only works on macOS and Windows; continuing in simulated mode.")
            app.extra["live"] = False

    server = serve(app, "127.0.0.1", args.port)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"{DASHBOARD_TITLE} running at {url}  (Ctrl+C to stop)")
    app.mutate(assistant.say, f"Classroom assistant ready. Press {label} H for help.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
