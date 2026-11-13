"""Core state model for the Classroom AV Assistant prototype.

Pure logic, no I/O: the speech engine, web server and live window watcher
are plugged in from outside. That keeps this file easy to unit test and lets
the same logic later drive real AV hardware instead of the simulated screens.

Concepts
--------
* Window   - an application window open on the instructor's laptop.
* Screen   - a physical classroom display, identified by *location*
             (keys 1-2 = center main screens, 3-6 = wall TVs).
             By default every screen mirrors the laptop's active window
             (that is how Prof. Venky's room works). A screen can be
             "pinned" to a specific window with Ctrl+Option+<digit>.
* Blocking - a screen whose content is blocked has its *output turned off*
             (we never minimise windows, so nothing sensitive is revealed
             behind them). Blocking is either automatic (window matches the
             block list) or manual (Ctrl+Option+B on the active window).
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Callable

BROWSERS = {
    "google chrome", "chrome", "safari", "firefox", "microsoft edge",
    "arc", "brave browser", "opera",
}

DEFAULT_SCREENS = [
    # number, spoken name, location id, kind
    (1, "center main screen, left", "center-left", "main"),
    (2, "center main screen, right", "center-right", "main"),
    (3, "left wall TV, front", "left-front", "tv"),
    (4, "right wall TV, front", "right-front", "tv"),
    (5, "left wall TV, back", "left-back", "tv"),
    (6, "right wall TV, back", "right-back", "tv"),
]

# Prof. Venky's requested defaults.
DEFAULT_BLOCKLIST = ["Gmail", "Google Chat", "Google Sheets", "WhatsApp"]

# Words that make a window "possibly sensitive" -> chime + recommendation.
DEFAULT_WATCH_KEYWORDS = [
    "mail", "inbox", "outlook", "chat", "message", "messages", "imessage",
    "whatsapp", "slack", "discord", "teams", "sheets", "grade", "gradebook",
    "bank", "calendar", "messenger", "signal", "telegram",
]


@dataclass
class Window:
    id: int
    app: str
    title: str
    site: str | None = None  # for browser tabs, e.g. "Gmail"

    def block_key(self) -> str:
        """What gets added to the block list for this window."""
        if self.site:
            return self.site
        if self.app.lower() in BROWSERS:
            # Browser titles usually end in the site name: "Inbox - Gmail"
            parts = [p.strip() for p in re.split(r"\s[-–—|]\s", self.title) if p.strip()]
            return parts[-1] if parts else self.app
        return self.app

    def spoken(self) -> str:
        if self.title and self.title != self.app:
            return f"{self.app}, {self.title}"
        return self.app

    def haystack(self) -> str:
        return " ".join(x for x in (self.app, self.title, self.site or "") if x).lower()


@dataclass
class Screen:
    number: int
    name: str
    location: str
    kind: str
    pinned_window: int | None = None

    def spoken(self) -> str:
        return f"screen {self.number}, {self.name}"


@dataclass(frozen=True)
class Shortcut:
    key: str
    name: str
    description: str


def format_screens(nums: list[int]) -> str:
    """[1] -> 'Screen 1'; [1,2] -> 'Screens 1 and 2'; [1..6] -> 'Screens 1 through 6'."""
    nums = sorted(nums)
    if not nums:
        return "No screens"
    if len(nums) == 1:
        return f"Screen {nums[0]}"
    if len(nums) > 2 and nums == list(range(nums[0], nums[-1] + 1)):
        return f"Screens {nums[0]} through {nums[-1]}"
    return "Screens " + ", ".join(map(str, nums[:-1])) + f" and {nums[-1]}"


SpeakFn = Callable[[str, "str | None"], None]


class Assistant:
    """The background assistant: owns windows, screens, block list and shortcuts."""

    def __init__(
        self,
        screens=None,
        blocklist=None,
        watch_keywords=None,
        speak: SpeakFn | None = None,
        modifier_label: str = "Control Option",
        clock: Callable[[], float] = time.time,
    ):
        self.screens = [Screen(*s) for s in (screens or DEFAULT_SCREENS)]
        self.blocklist: list[str] = list(DEFAULT_BLOCKLIST if blocklist is None else blocklist)
        self.watch_keywords = [k.lower() for k in (watch_keywords or DEFAULT_WATCH_KEYWORDS)]
        self.windows: list[Window] = []
        self.active_id: int | None = None
        self.manual_blocked: set[int] = set()
        self.help_mode = False
        self.undo_stack: list[tuple[str, dict]] = []
        self.last_message = ""
        self.log: list[dict] = []
        self.modifier_label = modifier_label
        self._speak = speak or (lambda text, sound: None)
        self._clock = clock
        self._next_id = 1
        self._warned: set[int] = set()

        self.shortcuts: dict[str, Shortcut] = {}
        for key, name, desc in [
            ("I", "Identify", "Say what every classroom screen is showing right now."),
            ("Q", "Query", "Say the active window and which screens are showing it."),
            ("W", "Switch window", "Move to the next open window. Add Shift to go back."),
            ("B", "Block", "Turn off every screen showing the active window. Press again to turn them back on."),
            ("A", "Add to block list", "Add the active window's app or site to the block list, so it is always kept off the screens."),
            ("D", "Delete from block list", "Remove the active window's app or site from the block list."),
            ("S", "Scan", "Check all open windows and suggest sensitive ones to block."),
            ("U", "Undo", "Undo the last action."),
            ("R", "Repeat", "Repeat the last spoken message."),
            ("H", "Help mode", "Explore the keyboard. Shortcuts are described instead of performed. Press again to leave."),
            ("0", "Mirror all", "Return every screen to mirroring the active window."),
        ]:
            self.shortcuts[key] = Shortcut(key, name, desc)
        for s in self.screens:
            self.shortcuts[str(s.number)] = Shortcut(
                str(s.number), f"Send to screen {s.number}",
                f"Send the active window to {s.spoken()}.",
            )

    # ------------------------------------------------------------------ queries
    def window(self, wid: int | None) -> Window | None:
        return next((w for w in self.windows if w.id == wid), None)

    @property
    def active(self) -> Window | None:
        return self.window(self.active_id)

    def blocklist_matches(self, w: Window) -> list[str]:
        hay = w.haystack()
        return [e for e in self.blocklist if e.strip() and e.lower() in hay]

    def blocklist_match(self, w: Window) -> str | None:
        m = self.blocklist_matches(w)
        return m[0] if m else None

    def is_risky(self, w: Window) -> bool:
        if self.blocklist_match(w):
            return False
        hay = w.haystack()
        return any(k in hay for k in self.watch_keywords)

    def displayed(self, s: Screen) -> Window | None:
        if s.pinned_window is not None:
            w = self.window(s.pinned_window)
            if w:
                return w
        return self.active

    def screen_state(self, s: Screen) -> dict:
        w = self.displayed(s)
        if w is None:
            return {"state": "idle", "window": None, "reason": None}
        if w.id in self.manual_blocked:
            return {"state": "off", "window": w, "reason": "manual"}
        entry = self.blocklist_match(w)
        if entry:
            return {"state": "off", "window": w, "reason": f"block list: {entry}"}
        return {"state": "on", "window": w, "reason": None}

    def screens_showing(self, w: Window) -> list[int]:
        return [s.number for s in self.screens if (d := self.displayed(s)) and d.id == w.id]

    def is_blocked(self, w: Window) -> bool:
        return w.id in self.manual_blocked or self.blocklist_match(w) is not None

    # ------------------------------------------------------------------- output
    def say(self, text: str, sound: str | None = None, kind: str = "info", remember: bool = True):
        if remember:
            self.last_message = text
        self._log(text, kind, spoken=True)
        self._speak(text, sound)

    def _log(self, text: str, kind: str = "event", spoken: bool = False):
        self.log.append({"t": self._clock(), "text": text, "kind": kind, "spoken": spoken})
        del self.log[:-100]

    def _combo(self, key: str) -> str:
        return f"{self.modifier_label} {key}"

    # -------------------------------------------- world events (desktop / live)
    def open_window(self, app: str, title: str, site: str | None = None,
                    focus: bool = True, announce: bool = True) -> Window:
        w = Window(self._next_id, app.strip() or "Untitled app", title.strip(), (site or "").strip() or None)
        self._next_id += 1
        self.windows.append(w)
        if focus:
            self.active_id = w.id
        self._log(f"Opened {w.spoken()}")
        if announce:
            self._announce(w, opened=True)
        return w

    def close_window(self, wid: int):
        w = self.window(wid)
        if not w:
            return
        self.windows.remove(w)
        for s in self.screens:
            if s.pinned_window == wid:
                s.pinned_window = None
        self.manual_blocked.discard(wid)
        if self.active_id == wid:
            self.active_id = self.windows[-1].id if self.windows else None
        self._log(f"Closed {w.spoken()}")

    def focus_window(self, wid: int, announce: bool = True):
        w = self.window(wid)
        if not w or wid == self.active_id:
            return
        self.active_id = wid
        self._log(f"Focused {w.spoken()}")
        if announce:
            self._announce(w, opened=False)

    def live_focus(self, app: str, title: str):
        """Called by the live macOS watcher when the real frontmost window changes."""
        existing = next((w for w in self.windows if w.app == app and w.title == title), None)
        if existing:
            self.focus_window(existing.id)
        else:
            self.open_window(app, title)

    def _announce(self, w: Window, opened: bool):
        """The background blocker / recommendation engine."""
        if self.is_blocked(w):
            if self.active_id == w.id or self.screens_showing(w):
                nums = self.screens_showing(w)
                where = f"{format_screens(nums)} turned off." if nums else "Not on any screen."
                verb = "opened" if opened else "active"
                self.say(f"Blocked window {verb}: {w.spoken()}. {where}", sound="block", kind="block")
        elif self.is_risky(w) and w.id not in self._warned:
            self._warned.add(w.id)
            self.say(
                f"Possibly sensitive window: {w.spoken()}. "
                f"Press {self._combo('A')} to add it to the block list.",
                sound="warn", kind="warn",
            )

    # ----------------------------------------------------------------- shortcuts
    def handle_key(self, key: str, shift: bool = False):
        key = key.upper()
        if key == "ESC":
            if self.help_mode:
                self.help_mode = False
                self.say("Help mode off.")
            return
        sc = self.shortcuts.get(key)
        if self.help_mode and key != "H":
            if sc:
                self.say(f"{self._combo(key)}: {sc.name}. {sc.description}", kind="help", remember=False)
            else:
                self.say(f"{self._combo(key)} does nothing.", kind="help", remember=False)
            return
        if not sc:
            self.say(f"{self._combo(key)} is not a shortcut. Press {self._combo('H')} for help.")
            return
        self._log(f"Shortcut {self._combo(key)} ({sc.name})", kind="key")
        if key.isdigit():
            if key == "0":
                self.mirror_all()
            else:
                self.send_to_screen(int(key))
            return
        {
            "I": self.identify,
            "Q": self.query,
            "W": lambda: self.switch_window(reverse=shift),
            "B": self.toggle_block,
            "A": self.add_active_to_blocklist,
            "D": self.remove_active_from_blocklist,
            "S": self.scan,
            "U": self.undo,
            "R": self.repeat,
            "H": self.toggle_help,
        }[key]()

    # --- undo support
    def _snapshot(self) -> dict:
        return {
            "active": self.active_id,
            "pins": {s.number: s.pinned_window for s in self.screens},
            "manual": set(self.manual_blocked),
            "blocklist": list(self.blocklist),
        }

    def _push_undo(self, desc: str):
        self.undo_stack.append((desc, self._snapshot()))
        del self.undo_stack[:-50]

    def _restore(self, snap: dict):
        if self.window(snap["active"]):
            self.active_id = snap["active"]
        for s in self.screens:
            pin = snap["pins"].get(s.number)
            s.pinned_window = pin if self.window(pin) else None
        self.manual_blocked = {i for i in snap["manual"] if self.window(i)}
        self.blocklist = list(snap["blocklist"])

    # --- actions
    def identify(self):
        groups: dict[str, list[int]] = {}
        for s in self.screens:
            st = self.screen_state(s)
            if st["state"] == "idle":
                phrase = "no input"
            elif st["state"] == "off":
                phrase = "turned off, blocked"
            else:
                phrase = st["window"].spoken()
            groups.setdefault(phrase, []).append(s.number)
        if len(groups) == 1:
            phrase = next(iter(groups))
            self.say(f"All screens: {phrase}.")
        else:
            self.say(" ".join(f"{format_screens(n)}: {p}." for p, n in groups.items()))

    def query(self):
        w = self.active
        if not w:
            self.say("No active window.")
            return
        nums = self.screens_showing(w)
        total = f"{len(self.windows)} windows open."
        if not nums:
            self.say(f"Active window: {w.spoken()}. Not on any screen. {total}")
        elif self.is_blocked(w):
            self.say(f"Active window: {w.spoken()}. It is blocked, so {format_screens(nums).lower()} "
                     f"{'is' if len(nums) == 1 else 'are'} turned off. {total}")
        else:
            self.say(f"Active window: {w.spoken()}. Showing on {format_screens(nums).lower()}. {total}")

    def switch_window(self, reverse: bool = False):
        if not self.windows:
            self.say("No windows open.")
            return
        ids = [w.id for w in self.windows]
        i = ids.index(self.active_id) if self.active_id in ids else -1
        i = (i + (-1 if reverse else 1)) % len(ids)
        self._push_undo("switch window")
        self.active_id = ids[i]
        w = self.active
        msg = f"Window {i + 1} of {len(ids)}: {w.spoken()}."
        if self.is_blocked(w):
            self.say(msg + " Blocked. Its screens are off.", sound="block", kind="block")
        else:
            self.say(msg)

    def toggle_block(self):
        w = self.active
        if not w:
            self.say("No active window to block.")
            return
        if w.id in self.manual_blocked:
            self._push_undo(f"unblock {w.app}")
            self.manual_blocked.discard(w.id)
            if self.blocklist_match(w):
                self.say(f"Unblocked {w.app}, but it is still on the block list, so its screens stay off.")
            else:
                nums = self.screens_showing(w)
                self.say(f"Unblocked {w.app}. {format_screens(nums)} back on." if nums else f"Unblocked {w.app}.")
        else:
            self._push_undo(f"block {w.app}")
            self.manual_blocked.add(w.id)
            nums = self.screens_showing(w)
            where = f"{format_screens(nums)} turned off." if nums else "It is not on any screen."
            self.say(f"Blocked {w.app}. {where}", sound="block", kind="block")

    def add_entry(self, entry: str, announce: bool = True) -> bool:
        entry = entry.strip()
        if not entry or entry.lower() in (e.lower() for e in self.blocklist):
            if announce and entry:
                self.say(f"{entry} is already on the block list.")
            return False
        self._push_undo(f"add {entry} to block list")
        self.blocklist.append(entry)
        if announce:
            self.say(f"Added {entry} to the block list.")
        return True

    def remove_entry(self, entry: str, announce: bool = True) -> bool:
        match = next((e for e in self.blocklist if e.lower() == entry.strip().lower()), None)
        if not match:
            return False
        self._push_undo(f"remove {match} from block list")
        self.blocklist.remove(match)
        if announce:
            self.say(f"Removed {match} from the block list.")
        return True

    def add_active_to_blocklist(self):
        w = self.active
        if not w:
            self.say("No active window.")
            return
        existing = self.blocklist_match(w)
        if existing:
            self.say(f"{w.app} is already blocked by the block list entry {existing}.")
            return
        key = w.block_key()
        self._push_undo(f"add {key} to block list")
        self.blocklist.append(key)
        nums = self.screens_showing(w)
        tail = f" {format_screens(nums)} turned off." if nums else ""
        self.say(f"Added {key} to the block list.{tail}", sound="block", kind="block")

    def remove_active_from_blocklist(self):
        w = self.active
        if not w:
            self.say("No active window.")
            return
        matches = self.blocklist_matches(w)
        if not matches:
            self.say(f"{w.app} is not on the block list.")
            return
        self._push_undo(f"remove {', '.join(matches)} from block list")
        for m in matches:
            self.blocklist.remove(m)
        msg = f"Removed {' and '.join(matches)} from the block list."
        if w.id in self.manual_blocked:
            msg += " It is still manually blocked."
        elif self.screens_showing(w):
            msg += f" {format_screens(self.screens_showing(w))} back on."
        self.say(msg)

    def scan(self):
        risky = [w for w in self.windows if self.is_risky(w)]
        blocked = [w for w in self.windows if self.is_blocked(w)]
        parts = [f"Scanned {len(self.windows)} windows."]
        if blocked:
            parts.append(f"{len(blocked)} blocked.")
        if risky:
            names = "; ".join(w.spoken() for w in risky)
            parts.append(f"{len(risky)} may be sensitive: {names}. "
                         f"Switch to one and press {self._combo('A')} to block it.")
            self.say(" ".join(parts), sound="warn", kind="warn")
        else:
            parts.append("No other sensitive windows found.")
            self.say(" ".join(parts))

    def send_to_screen(self, n: int):
        s = next((s for s in self.screens if s.number == n), None)
        if not s:
            self.say(f"There is no screen {n}.")
            return
        w = self.active
        if not w:
            self.say("No active window to send.")
            return
        if s.pinned_window == w.id:
            self.say(f"{s.spoken().capitalize()} is already showing {w.app}.")
            return
        self._push_undo(f"send {w.app} to screen {n}")
        s.pinned_window = w.id
        msg = f"Sent {w.app} to {s.spoken()}."
        if self.is_blocked(w):
            msg += " Its output stays off because the window is blocked."
        self.say(msg)

    def mirror_all(self):
        if all(s.pinned_window is None for s in self.screens):
            self.say("All screens are already mirroring the active window.")
            return
        self._push_undo("mirror all screens")
        for s in self.screens:
            s.pinned_window = None
        self.say("All screens now mirror the active window.")

    def undo(self):
        if not self.undo_stack:
            self.say("Nothing to undo.")
            return
        desc, snap = self.undo_stack.pop()
        self._restore(snap)
        self.say(f"Undid {desc}.")

    def repeat(self):
        if self.last_message:
            self.say(self.last_message, kind="repeat", remember=False)
        else:
            self.say("Nothing to repeat yet.", remember=False)

    def toggle_help(self):
        self.help_mode = not self.help_mode
        if self.help_mode:
            self.say(f"Help mode on. Press any shortcut to hear what it does. "
                     f"Press {self._combo('H')} or Escape to leave help mode.", kind="help")
        else:
            self.say("Help mode off.", kind="help")

    # ---------------------------------------------------------------- serialise
    def to_dict(self) -> dict:
        def win(w: Window | None):
            if not w:
                return None
            return {"id": w.id, "app": w.app, "title": w.title, "site": w.site,
                    "spoken": w.spoken(), "block_key": w.block_key()}

        screens = []
        for s in self.screens:
            st = self.screen_state(s)
            screens.append({
                "number": s.number, "name": s.name, "location": s.location, "kind": s.kind,
                "pinned": s.pinned_window is not None and self.window(s.pinned_window) is not None,
                "state": st["state"], "reason": st["reason"], "window": win(st["window"]),
            })
        return {
            "windows": [
                {**win(w), "active": w.id == self.active_id,
                 "blocked": self.is_blocked(w), "manual_blocked": w.id in self.manual_blocked,
                 "blocklist_match": self.blocklist_match(w), "risky": self.is_risky(w),
                 "screens": self.screens_showing(w)}
                for w in self.windows
            ],
            "active_id": self.active_id,
            "screens": screens,
            "blocklist": self.blocklist,
            "help_mode": self.help_mode,
            "last_message": self.last_message,
            "log": self.log[-40:],
            "undo": [d for d, _ in self.undo_stack[-5:]],
            "shortcuts": [{"key": s.key, "name": s.name, "description": s.description}
                          for s in self.shortcuts.values()],
            "modifier_label": self.modifier_label,
        }
