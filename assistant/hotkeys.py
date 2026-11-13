"""System-wide shortcuts: work no matter which app is in front.

Uses `pynput` (installed in .venv). On macOS the app running this program
(Terminal, iTerm, VS Code...) must be allowed under
  System Settings > Privacy & Security > Accessibility   and
  System Settings > Privacy & Security > Input Monitoring
otherwise macOS silently delivers no key events.

We match on *physical key codes*, not characters, because on a Mac holding
Option changes the character (Option+B types "∫").
"""
from __future__ import annotations

import sys

# macOS virtual key codes (kVK_ANSI_*) -> key name
MAC_VK = {
    0: "A", 11: "B", 8: "C", 2: "D", 14: "E", 3: "F", 5: "G", 4: "H", 34: "I", 38: "J",
    40: "K", 37: "L", 46: "M", 45: "N", 31: "O", 35: "P", 12: "Q", 15: "R", 1: "S",
    17: "T", 32: "U", 9: "V", 13: "W", 7: "X", 16: "Y", 6: "Z",
    29: "0", 18: "1", 19: "2", 20: "3", 21: "4", 23: "5", 22: "6", 26: "7", 28: "8", 25: "9",
    82: "0", 83: "1", 84: "2", 85: "3", 86: "4", 87: "5", 88: "6", 89: "7", 91: "8", 92: "9",  # keypad
}


def accessibility_trusted() -> bool | None:
    """True/False on macOS if we can tell, None otherwise."""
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
        if sys.platform == "win32" and vk is not None:
            if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
                return chr(vk)
            if 0x60 <= vk <= 0x69:  # numpad
                return str(vk - 0x60)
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
        for flag in ("ctrl", "alt", "meta"):
            if bool(modifier.get(flag)) != (flag in held):
                return
        if modifier.get("shift") and "shift" not in held:
            return
        shift = (not modifier.get("shift")) and "shift" in held
        try:
            on_press(name, shift)
        except Exception as e:  # never let a bug kill the listener
            print(f"[hotkeys] error handling {name}: {e}", flush=True)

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
