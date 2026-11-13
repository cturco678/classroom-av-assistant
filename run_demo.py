#!/usr/bin/env python3
"""Run the Classroom AV Assistant local demo.

    python3 run_demo.py            # simulated laptop + classroom, speaks aloud
    python3 run_demo.py --live     # also react to the real frontmost window (macOS)
    python3 run_demo.py --mute     # print messages instead of speaking

Then use the shortcuts in the dashboard window (Ctrl+Option+letter on a Mac,
Ctrl+Alt+letter elsewhere). Press Ctrl+Option+H for help mode.
"""
from __future__ import annotations

import argparse
import os
import sys
import webbrowser
from pathlib import Path

# If pynput (for shortcuts that work in any app) isn't available here but the
# project's .venv has it, re-launch with the .venv's Python automatically.
_VENV_PY = Path(__file__).resolve().parent / ".venv" / "bin" / "python"
try:
    import pynput  # noqa: F401
except ImportError:
    in_venv = sys.prefix != sys.base_prefix
    if _VENV_PY.exists() and not in_venv and "--no-global" not in sys.argv:
        os.execv(str(_VENV_PY), [str(_VENV_PY), *sys.argv])

from assistant.core import Assistant
from assistant.server import App, serve
from assistant.speech import Speaker

DASHBOARD_TITLE = "Classroom AV Assistant"

MODIFIERS = {
    # name: (browser modifier flags, spoken label)
    "ctrl+alt": ({"ctrl": True, "alt": True, "shift": False, "meta": False},
                 "Control Option" if sys.platform == "darwin" else "Control Alt"),
    "ctrl+shift": ({"ctrl": True, "alt": False, "shift": True, "meta": False}, "Control Shift"),
}


def seed(a: Assistant):
    """A typical start of lecture: slides up, demo code and course site open."""
    a.open_window("Google Chrome", "Course Website - EECS 495", site="Course Website", announce=False)
    a.open_window("Visual Studio Code", "recursion_demo.py", announce=False)
    a.open_window("Microsoft PowerPoint", "Lecture 12 - Recursion.pptx", announce=False)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--mute", action="store_true", help="print instead of speaking")
    p.add_argument("--voice", help="macOS voice name, e.g. Samantha")
    p.add_argument("--rate", type=int, default=210, help="speech rate (words per minute)")
    p.add_argument("--live", action="store_true", help="watch the real frontmost window (macOS)")
    p.add_argument("--modifier", choices=MODIFIERS, default="ctrl+alt",
                   help="shortcut modifier (ctrl+shift avoids VoiceOver's Ctrl+Option keys)")
    p.add_argument("--no-browser", action="store_true", help="don't open the dashboard automatically")
    p.add_argument("--debug-keys", action="store_true",
                   help="print every Control/Option key combo the global listener sees")
    p.add_argument("--no-global", action="store_true",
                   help="only accept shortcuts while the dashboard page is focused")
    args = p.parse_args()

    flags, label = MODIFIERS[args.modifier]
    speaker = Speaker(enabled=not args.mute, voice=args.voice, rate=args.rate)
    assistant = Assistant(speak=speaker, modifier_label=label)
    seed(assistant)
    app = App(assistant, extra={"modifier": flags, "live": args.live, "title": DASHBOARD_TITLE,
                                "global_hotkeys": False})

    if not args.no_global:
        try:
            from assistant.hotkeys import accessibility_trusted, start_global_hotkeys
            start_global_hotkeys(lambda k, s: app.press(k, s, "global"), flags, debug=args.debug_keys)
            if args.debug_keys:
                print("Key test on: hold Control or Option and press a key; each one is printed here.")
            trusted = accessibility_trusted()
            app.extra["global_hotkeys"] = trusted is not False
            if trusted is False:
                print("\n  Shortcuts only work while the dashboard is focused, because macOS hasn't")
                print("  given this app permission to see key presses. To fix it:")
                print("    System Settings > Privacy & Security > Accessibility   -> turn on your Terminal app")
                print("    System Settings > Privacy & Security > Input Monitoring -> turn on your Terminal app")
                print("  then quit Terminal completely (Cmd+Q), reopen it and run the demo again.\n")
            else:
                print("Global shortcuts on: they work in any app.")
        except ImportError:
            print("pynput not installed, so shortcuts only work while the dashboard is focused.")
            print("  To fix:  python3 -m venv .venv && .venv/bin/pip install pynput")

    if args.live:
        if sys.platform != "darwin":
            print("--live only works on macOS; continuing in simulated mode.")
        else:
            from assistant.live import LiveWatcher
            LiveWatcher(app, DASHBOARD_TITLE).start()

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
