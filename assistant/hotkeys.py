"""System-wide shortcuts: work no matter which app is in front. macOS and Windows.

Uses `pynput` (see requirements.txt).

* Windows: works out of the box, no permissions needed. Our shortcuts are
  *swallowed*, so Ctrl+Alt+I doesn't also trigger something in Word or
  PowerPoint. (Windows doesn't let normal programs see keys while an
  "Run as administrator" window is in front.)
* macOS: the app running this program (Terminal, iTerm, VS Code...) must be
  allowed under System Settings > Privacy & Security > Accessibility AND
  Input Monitoring, otherwise macOS silently delivers no key events.

We match on *physical key codes*, not characters, because on a Mac holding
Option changes the character (Option+B types "∫").
"""
from __future__ import annotations

import queue
import sys
import threading

# macOS virtual key codes (kVK_ANSI_*) -> key name
MAC_VK = {
    0: "A", 11: "B", 8: "C", 2: "D", 14: "E", 3: "F", 5: "G", 4: "H", 34: "I", 38: "J",
    40: "K", 37: "L", 46: "M", 45: "N", 31: "O", 35: "P", 12: "Q", 15: "R", 1: "S",
    17: "T", 32: "U", 9: "V", 13: "W", 7: "X", 16: "Y", 6: "Z",
    29: "0", 18: "1", 19: "2", 20: "3", 21: "4", 23: "5", 22: "6", 26: "7", 28: "8", 25: "9",
    82: "0", 83: "1", 84: "2", 85: "3", 86: "4", 87: "5", 88: "6", 89: "7", 91: "8", 92: "9",  # keypad
}

# Windows message ids used by the low-level keyboard hook
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105


def win_vk_name(vk: int | None) -> str | None:
    """Windows virtual-key code -> key name (letters, digits, numpad digits)."""
    if vk is None:
        return None
    if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
        return chr(vk)
    if 0x60 <= vk <= 0x69:
        return str(vk - 0x60)
    return None


def combo_matches(held: set[str], modifier: dict) -> bool:
    """Are exactly the configured modifiers held? (Shift is allowed extra unless it's part of the combo.)"""
    for flag in ("ctrl", "alt", "meta"):
        if bool(modifier.get(flag)) != (flag in held):
            return False
    return not (modifier.get("shift") and "shift" not in held)


def accessibility_trusted() -> bool | None:
    """True/False on macOS if we can tell, None otherwise (Windows needs no permission)."""
    if sys.platform != "darwin":
        return None
    try:
        from ApplicationServices import AXIsProcessTrusted  # comes with pynput's pyobjc deps
        return bool(AXIsProcessTrusted())
    except Exception:
        return None


def start_global_hotkeys(on_press, modifier: dict, debug: bool = False):
    """Start a background listener. Calls on_press(key, shift) for each shortcut.

    Returns the listener, or raises ImportError if pynput isn't installed.
    """
    from pynput import keyboard

    # Handle shortcuts on a worker thread so the OS keyboard hook stays fast
    # (Windows drops hooks that take too long).
    jobs: queue.Queue = queue.Queue()

    def worker():
        while True:
            name, shift = jobs.get()
            try:
                on_press(name, shift)
            except Exception as e:  # never let a bug kill shortcuts
                print(f"[hotkeys] error handling {name}: {e}", flush=True)

    threading.Thread(target=worker, daemon=True).start()

    def dispatch(name: str, held: set[str]):
        if debug:
            print(f"[key test] shortcut: {' + '.join(sorted(held))} + {name}", flush=True)
        jobs.put((name, (not modifier.get("shift")) and "shift" in held))

    if sys.platform == "win32":
        return _start_windows(keyboard, modifier, dispatch, debug)
    return _start_generic(keyboard, modifier, dispatch, debug)


def _start_windows(keyboard, modifier, dispatch, debug):
    """Windows: inspect raw key events and swallow the ones that are our shortcuts."""
    import ctypes

    user32 = ctypes.WinDLL("user32")
    user32.GetAsyncKeyState.restype = ctypes.c_short

    def is_down(vk: int) -> bool:
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    def held_now() -> set[str]:
        held = set()
        if is_down(0x11):  # VK_CONTROL
            held.add("ctrl")
        if is_down(0x12):  # VK_MENU (Alt)
            held.add("alt")
        if is_down(0x10):  # VK_SHIFT
            held.add("shift")
        if is_down(0x5B) or is_down(0x5C):  # Windows keys
            held.add("meta")
        return held

    down: set[str] = set()
    listener = None

    def win32_filter(msg, data):
        name = win_vk_name(data.vkCode)
        if name is None:
            return True
        if msg in (WM_KEYUP, WM_SYSKEYUP):
            if name in down:  # we swallowed the key press, so swallow its release too
                down.discard(name)
                listener.suppress_event()
            return True
        if msg not in (WM_KEYDOWN, WM_SYSKEYDOWN):
            return True
        held = held_now()
        if debug and held - {"shift"}:
            print(f"[key test] saw: {' + '.join(sorted(held))} + {name}", flush=True)
        if not combo_matches(held, modifier):
            return True
        if name not in down:  # ignore auto-repeat while held
            down.add(name)
            dispatch(name, held)
        listener.suppress_event()  # don't let the app in front also react

    listener = keyboard.Listener(win32_event_filter=win32_filter)
    listener.daemon = True
    listener.start()
    return listener


def _start_generic(keyboard, modifier, dispatch, debug):
    """macOS (and Linux): listen to key events and track modifiers ourselves."""
    K = keyboard.Key
    groups = {
        "ctrl": {K.ctrl, K.ctrl_l, K.ctrl_r},
        "alt": {K.alt, K.alt_l, K.alt_r, getattr(K, "alt_gr", K.alt)},
        "shift": {K.shift, K.shift_l, K.shift_r},
        "meta": {K.cmd, K.cmd_l, K.cmd_r},
    }
    held: set[str] = set()
    down: set[str] = set()  # ignore auto-repeat while a key is held

    def mod_of(key):
        return next((name for name, keys in groups.items() if key in keys), None)

    def name_of(key) -> str | None:
        vk = getattr(key, "vk", None)
        if sys.platform == "darwin":
            return MAC_VK.get(vk)
        ch = getattr(key, "char", None)
        if ch:
            if ord(ch) < 32:  # Ctrl+letter arrives as a control character
                ch = chr(ord(ch) + 64)
            if ch.isalnum():
                return ch.upper()
        return None

    def press(key):
        m = mod_of(key)
        if m:
            held.add(m)
            return
        name = name_of(key)
        if debug and held:  # only combos with a modifier, so normal typing isn't logged
            print(f"[key test] saw: {' + '.join(sorted(held))} + {name or key}", flush=True)
        if not name or name in down:
            return
        down.add(name)
        if combo_matches(held, modifier):
            dispatch(name, set(held))

    def release(key):
        m = mod_of(key)
        if m:
            held.discard(m)
            return
        name = name_of(key)
        if name:
            down.discard(name)

    listener = keyboard.Listener(on_press=press, on_release=release)
    listener.daemon = True
    listener.start()
    return listener
