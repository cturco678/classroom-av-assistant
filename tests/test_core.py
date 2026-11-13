import unittest

from assistant.core import Assistant, format_screens


class Rec:
    def __init__(self):
        self.msgs = []

    def __call__(self, text, sound):
        self.msgs.append((text, sound))

    @property
    def last(self):
        return self.msgs[-1][0]


def make():
    r = Rec()
    a = Assistant(speak=r)
    a.open_window("Visual Studio Code", "demo.py", announce=False)
    a.open_window("Microsoft PowerPoint", "Lecture 12.pptx", announce=False)
    return a, r


class CoreTests(unittest.TestCase):
    def test_all_screens_mirror_active_by_default(self):
        a, _ = make()
        self.assertTrue(all(a.screen_state(s)["state"] == "on" for s in a.screens))
        self.assertEqual(a.screens_showing(a.active), [1, 2, 3, 4, 5, 6])

    def test_auto_block_turns_output_off_and_chimes(self):
        a, r = make()
        a.open_window("Google Chrome", "Inbox - Gmail", site="Gmail")
        self.assertTrue(all(a.screen_state(s)["state"] == "off" for s in a.screens))
        self.assertEqual(r.msgs[-1][1], "block")
        self.assertIn("Gmail", r.last)

    def test_risky_window_recommends_without_blocking(self):
        a, r = make()
        a.open_window("Slack", "Slack - #staff", focus=False)
        self.assertEqual(r.msgs[-1][1], "warn")
        self.assertIn("Slack", r.last)
        self.assertIn("A to add", r.last)

    def test_send_to_screen_pins_and_undo(self):
        a, r = make()
        ppt = a.active
        a.handle_key("W")  # -> VS Code
        a.handle_key("3")
        self.assertEqual(a.displayed(a.screens[2]).app, "Visual Studio Code")
        a.handle_key("W")  # -> PowerPoint; screen 3 stays on VS Code
        self.assertEqual(a.active.id, ppt.id)
        self.assertEqual(a.displayed(a.screens[2]).app, "Visual Studio Code")
        self.assertEqual(a.displayed(a.screens[0]).id, ppt.id)
        a.handle_key("U")  # undo switch
        a.handle_key("U")  # undo send
        self.assertIsNone(a.screens[2].pinned_window)
        self.assertIn("Undid", r.last)

    def test_manual_block_toggle(self):
        a, _ = make()
        a.handle_key("B")
        self.assertEqual(a.screen_state(a.screens[0])["reason"], "manual")
        a.handle_key("B")
        self.assertEqual(a.screen_state(a.screens[0])["state"], "on")

    def test_add_and_remove_blocklist_on_the_fly(self):
        a, r = make()
        a.handle_key("A")
        self.assertIn("Microsoft PowerPoint", a.blocklist)
        self.assertEqual(a.screen_state(a.screens[0])["state"], "off")
        a.handle_key("D")
        self.assertNotIn("Microsoft PowerPoint", a.blocklist)
        self.assertEqual(a.screen_state(a.screens[0])["state"], "on")

    def test_browser_block_key_uses_site(self):
        a, _ = make()
        a.open_window("Google Chrome", "My Bank - Accounts - Chase", announce=False)
        self.assertEqual(a.active.block_key(), "Chase")

    def test_help_mode_describes_instead_of_acting(self):
        a, r = make()
        a.handle_key("H")
        a.handle_key("B")
        self.assertFalse(a.manual_blocked)
        self.assertIn("Block", r.last)
        a.handle_key("ESC")
        self.assertFalse(a.help_mode)

    def test_repeat(self):
        a, r = make()
        a.handle_key("Q")
        q = r.last
        a.handle_key("R")
        self.assertEqual(r.last, q)

    def test_identify_groups_screens(self):
        a, r = make()
        a.handle_key("W")
        a.handle_key("1")
        a.handle_key("W")
        a.handle_key("I")
        self.assertIn("Screen 1: Visual Studio Code", r.last)
        self.assertIn("Screens 2 through 6: Microsoft PowerPoint", r.last)

    def test_closing_pinned_window_unpins(self):
        a, _ = make()
        a.handle_key("4")
        a.close_window(a.active_id)
        self.assertIsNone(a.screens[3].pinned_window)

    def test_format_screens(self):
        self.assertEqual(format_screens([1]), "Screen 1")
        self.assertEqual(format_screens([1, 2]), "Screens 1 and 2")
        self.assertEqual(format_screens([3, 4, 5, 6]), "Screens 3 through 6")
        self.assertEqual(format_screens([1, 3, 5]), "Screens 1, 3 and 5")


if __name__ == "__main__":
    unittest.main()
