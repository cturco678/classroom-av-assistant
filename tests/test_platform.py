"""Tests for the platform helpers (pure functions, so they run on any OS)."""
import unittest

from assistant.hotkeys import combo_matches, win_vk_name
from assistant.live import app_name_from_exe, clean_title
from assistant.speech import _sapi_rate

CTRL_ALT = {"ctrl": True, "alt": True, "shift": False, "meta": False}
CTRL_SHIFT = {"ctrl": True, "alt": False, "shift": True, "meta": False}


class HotkeyTests(unittest.TestCase):
    def test_windows_key_codes(self):
        self.assertEqual(win_vk_name(0x49), "I")
        self.assertEqual(win_vk_name(0x33), "3")
        self.assertEqual(win_vk_name(0x63), "3")  # numpad 3
        self.assertIsNone(win_vk_name(0x0D))      # Enter
        self.assertIsNone(win_vk_name(None))

    def test_combo_matching(self):
        self.assertTrue(combo_matches({"ctrl", "alt"}, CTRL_ALT))
        self.assertTrue(combo_matches({"ctrl", "alt", "shift"}, CTRL_ALT))  # Shift+W = go back
        self.assertFalse(combo_matches({"ctrl"}, CTRL_ALT))
        self.assertFalse(combo_matches({"ctrl", "alt", "meta"}, CTRL_ALT))
        self.assertTrue(combo_matches({"ctrl", "shift"}, CTRL_SHIFT))
        self.assertFalse(combo_matches({"ctrl"}, CTRL_SHIFT))


class LiveTests(unittest.TestCase):
    def test_clean_title_strips_browser_name(self):
        self.assertEqual(clean_title("Inbox (3) - me@umich.edu - Gmail - Google Chrome"),
                         "Inbox (3) - me@umich.edu - Gmail")
        self.assertEqual(clean_title("Google Chat \u2014 Mozilla Firefox"), "Google Chat")
        self.assertEqual(clean_title("Inbox - Gmail and 2 more pages - Personal - Microsoft\u200b Edge"),
                         "Inbox - Gmail")
        self.assertEqual(clean_title("Lecture 12.pptx - PowerPoint"), "Lecture 12.pptx - PowerPoint")

    def test_app_names(self):
        self.assertEqual(app_name_from_exe(r"C:\Program Files\Google\Chrome\Application\chrome.exe", "x"),
                         "Google Chrome")
        self.assertEqual(app_name_from_exe(r"C:\Program Files\Microsoft Office\root\Office16\POWERPNT.EXE", "x"),
                         "Microsoft PowerPoint")
        # Store apps (e.g. WhatsApp) run inside ApplicationFrameHost: use the title
        self.assertEqual(app_name_from_exe(r"C:\Windows\System32\ApplicationFrameHost.exe", "WhatsApp"),
                         "WhatsApp")
        self.assertEqual(app_name_from_exe(r"C:\Tools\MyApp.exe", "x"), "MyApp")


class SpeechTests(unittest.TestCase):
    def test_windows_rate_mapping(self):
        self.assertEqual(_sapi_rate(180), 0)
        self.assertEqual(_sapi_rate(210), 2)
        self.assertEqual(_sapi_rate(1000), 10)
        self.assertEqual(_sapi_rate(0), -10)


if __name__ == "__main__":
    unittest.main()
