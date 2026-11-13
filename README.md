# Classroom AV Assistant: local prototype

A Python prototype of the accessible, always-on AV and window management assistant for
Prof. Venky's classroom (EECS 495). This is the **local laptop stage** from the design doc:
screen identification, routing windows to screens by location, and preventative blocking. It
does not yet connect to the real AV control hardware. The six classroom displays are simulated
on a visual dashboard so sighted viewers can follow what is happening.

Works best on **macOS**: speech uses the built-in `say` command, chimes use `afplay`.

- [Setup](#setup)
- [Run it](#run-it)
- [Shortcuts](#shortcuts)
- [Understanding the dashboard](#understanding-the-dashboard)
- [Demo walkthrough](#demo-walkthrough)
- [How it maps to the design doc](#how-it-maps-to-the-design-doc)

## Setup

You need Python 3.10 or newer (`python3 --version`).

```bash
git clone <this repo's URL>
cd <repo folder>
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

The only dependency is `pynput`, which makes shortcuts work in any app. Without it the demo
still runs, but shortcuts only work while the dashboard page is focused.

**One-time macOS permission (for shortcuts in any app):** open System Settings → Privacy &
Security, and turn on your Terminal app under both **Accessibility** and **Input Monitoring**.
Then quit Terminal fully (Cmd+Q) and reopen it.

## Run it

```bash
python3 run_demo.py
```

The dashboard opens in your browser at http://127.0.0.1:8765 and you'll hear *"Classroom
assistant ready."* `run_demo.py` switches to the `.venv` automatically.

- **Keep the Terminal window open.** Closing it or pressing Ctrl+C stops the assistant, and the dashboard then shows connection errors.
- The dashboard header says either **"Shortcuts work in any app"** (green) or **"Shortcuts only work while this page is focused"**. The second one means the macOS permission above isn't on yet.
- Run the tests with `python3 -m unittest -v`.

| Option | What it does |
|---|---|
| `--live` | (macOS) Also watch the **real** frontmost window. Open Gmail in Chrome and the simulated screens go dark with a chime. |
| `--mute` | Print messages instead of speaking. |
| `--voice Samantha --rate 190` | Choose the macOS voice and speed. |
| `--modifier ctrl+shift` | Use Control+Shift instead of Control+Option (see the conflict audit below). |
| `--debug-keys` | Print every Control/Option key combo the program sees. Useful if shortcuts don't respond. |
| `--no-global` | Only accept shortcuts while the dashboard page is focused. |
| `--port 8766` | Use a different port, e.g. if you see "Address already in use". |

## Shortcuts

Every shortcut is **Control + Option + key** on a Mac (Control + Alt on Windows), with all three keys held together.
Not Command: Cmd+Option+I opens Chrome DevTools instead.

| Key | Action | Doc item |
|---|---|---|
| **I** | Identify: says what every screen is showing, grouped ("Screens 1 through 6: PowerPoint…") | 1. Identify application for all screens |
| **1–6** | Send the active window to a screen by location (1–2 center main screens, 3–6 wall TVs) | 2. Send current window to screen X |
| **W** (add Shift to go back) | Switch window and say its name | 3. Switch window |
| **B** | Block: turn **output off** on every screen showing the active window. Press again to unblock | 4. Block active window |
| **U** | Undo last action (switch, send, block, block-list edits) | 5. Undo |
| **R** | Repeat the last spoken message | 6. Repeat last audio message |
| **A** | Add the active window's app or site to the block list on the fly | 7. Add to block list |
| **D** | Delete the active window's app or site from the block list | 8. Remove from block list |
| **H** | Help mode: press any key to hear what it does without doing it. H or Esc leaves | 9. Help |
| Q | Query: active window and which screens show it | extra |
| S | Scan open windows and recommend sensitive ones to block | extra (Venky's scan idea) |
| 0 | Put every screen back to mirroring the laptop | extra |

## Understanding the dashboard

The real tool is entirely audio and keyboard. The dashboard exists so an audience can see what
the professor hears.

- **Spoken feedback (top):** everything the assistant says out loud, written down. The newest message is in the big box and older ones are listed below.
- **Classroom displays:** a bird's-eye map of the room, with the front of the room at the top.

  ```
              FRONT OF ROOM
     [3]     [1]      [2]     [4]
    left    main     main    right
    wall    screen   screen  wall
    TV      (left)   (right) TV
             ( Podium laptop )
     [5]   |||| student seats ||||   [6]
            BACK OF ROOM
  ```

  The number on each screen is also its shortcut key. Each tile shows what that screen displays right now:
  - **White box with an app name:** the screen is on and showing that window.
  - **Black "OUTPUT OFF":** the screen is turned off to hide something private. The red text says why.
  - **MIRROR** tag: the screen copies whatever is in front on the laptop. All screens start this way, like Venky's room.
  - **PINNED** tag (blue): a specific window was sent here, and it stays even when the laptop switches apps.
- **Instructor laptop: open windows:** a pretend version of the apps open on the laptop. **ACTIVE** marks the one in front. The buttons below (📧 Gmail, 💼 Slack…) simulate opening an app.
- **Shortcuts:** every key. You can also click a row instead of pressing the keys.
- **Block list:** apps that are always kept off the screens.
- The key combo you press pops up big at the bottom of the page, so an audience can follow along.

## Demo walkthrough

About 5 minutes. **Every step uses Control + Option + the key shown**: "press W" means Control + Option + W.

### Before you start

1. Run `python3 run_demo.py` and keep Terminal open.
2. Check that the header shows the green **"Shortcuts work in any app"** tag.
3. Turn the volume up, connect to the projector, and make the browser full screen (Control + Cmd + F).
4. If you rehearsed, restart (Control + C in Terminal, then run it again) so the demo starts fresh with **help mode off**.

### 1. Introduce it (30 sec)

> "Professor Venky is visually impaired and teaches in a room with 6 screens. This assistant
> lets him control them by keyboard and tells him out loud what's happening. It also hides
> private apps automatically. The dashboard is so you can see what he hears."

Point at the room map (screens 1–2 front, TVs 3–6 on the walls) and the spoken-feedback box at the top.

### 2. Help mode (30 sec)

- Press **H**. It says "Help mode on…" and a blue banner appears.
- Press **B**, then **I**. It *describes* each key instead of doing it.
- Press **Esc**. It says "Help mode off." ⚠️ Don't skip this, or the next steps only describe instead of act.

> "A new user can explore the keyboard safely before doing anything."

### 3. Identify the screens (20 sec)

- Press **I**. It reads out what every screen shows.

> "He knows what's on every screen without seeing them."

### 4. Send a window to one screen (45 sec)

- Press **W** until it says *Visual Studio Code*.
- Press **3**. The left front TV shows the code with a blue **PINNED** tag.
- Press **W** to get back to PowerPoint. The other screens follow, but screen 3 keeps the code.
- Press **I** to hear the split.

> "The number keys send a window to a screen by its location in the room. That was Venky's request."

### 5. Automatic blocking (45 sec)

- Click **📧 Gmail** in the laptop panel. You'll hear a chime and an alert, and the screens show **OUTPUT OFF**.

> "Gmail is on the block list, so the screens turn off automatically. We turn the screen off
> instead of minimizing the window, so nothing private behind it is revealed."

### 6. Suggest and block on the spot (45 sec)

- Click **💼 Slack**. A soft chime plays: "Possibly sensitive window…"
- Press **A**. Slack is added to the block list and those screens go off.

> "He hears a quiet warning and decides in the moment. He can add or remove apps from the
> block list mid-lecture."

### 7. Undo and repeat (20 sec)

- Press **U** to undo adding Slack.
- Press **R** to hear the last message again.

### 8. Optional extras

- Press **S** to scan every open window and name the risky ones.
- Click into another app and press **Q**. It still answers, so it really runs in the background.
- Restart with `python3 run_demo.py --live` and open Gmail in real Chrome. The dashboard screens go dark. Rehearse this first.

### 9. Wrap up (30 sec)

> "Everything here came from class feedback and Professor Venky's: no lesson plan to upload,
> screens named by location, blocking that turns screens off, and a block list he can change
> mid-lecture. Next step is connecting it to the room's real AV system."

### Likely questions

- **"Do the shortcuts conflict with existing ones?"** On a Mac, VoiceOver also uses Control + Option. We found that conflict and can switch to Control + Shift (`--modifier ctrl+shift`). We still need to confirm the choice with Venky.
- **"Is this real or fake?"** The assistant, shortcuts, voice and blocking logic are real code. Only the 6 classroom screens are simulated.

### Troubleshooting

| Problem | Fix |
|---|---|
| It *describes* instead of doing things | Help mode is on. Press **Esc** or Control + Option + H. |
| Nothing happens when you press keys | Hold Control **and** Option, not Command. Check Terminal is still open. Try `--debug-keys`. |
| Shortcuts only work on the dashboard | Turn on the macOS permission in [Setup](#setup), then fully quit and reopen Terminal. |
| Page shows connection errors | The program stopped. Run `python3 run_demo.py` again and refresh. |
| "Address already in use" | The demo is already running in another window. Close it or use `--port 8766`. |
| No sound | Check the volume and the Mac's output device. |

## How it maps to the design doc

- **Screens by location, not number.** Keys 1–2 are the center main screens and 3–6 are the wall TVs. By default all six mirror the laptop, which matches Venky's room.
- **Blocking turns the display output off.** The assistant never minimizes a window, so nothing sensitive behind it is revealed.
- **Always-on background blocker, no lesson plan.** The default block list is Gmail, Google Chat, Google Sheets and WhatsApp. Matching windows are kept off every screen automatically.
- **Discreet chime plus spoken title.** When a possibly sensitive window opens (Slack, Calendar, "grades", "inbox"…), it plays a soft chime, reads the title, and suggests pressing A.
- **Dynamic block list.** A and D change it on the fly. Every change can be undone.
- **Help mode** lets the user explore the keyboard safely.
- **Mnemonic Control + Option + letter shortcuts** that work in any app, like a background service.
- **Visual front end** for demos. It uses real buttons and labels and an `aria-live` region, so it works with VoiceOver.

## Shortcut conflict audit (notes so far)

- **macOS VoiceOver uses Control+Option as its "VO" key**, so VO+letter commands (VO+H help menu,
  VO+A read all, VO+B, VO+U rotor, VO+W, …) conflict directly with Control+Option+letter.
  For a blind user running VoiceOver this is the most important conflict. Options:
  `--modifier ctrl+shift`, Control+Option+Cmd, or VoiceOver's "lock VO keys" setting. **Confirm with Prof. Venky.**
- On Windows, Ctrl+Alt behaves like AltGr on some international keyboards. NVDA and JAWS use Insert or Caps Lock as their modifier, so they don't conflict.
- A few Control+Option+digit combos may be taken by other tools on some setups. Check this on the classroom laptop.

## Project layout

```
run_demo.py            start here (options, demo windows, starts everything)
assistant/core.py      all the logic: screens, block list, shortcuts, undo (unit tested)
assistant/speech.py    chime + speech via macOS say/afplay
assistant/hotkeys.py   global shortcuts (work in any app) via pynput
assistant/live.py      optional: watch the real frontmost macOS window
assistant/server.py    small local web server + live updates
web/                   the visual dashboard (HTML/CSS/JS)
tests/test_core.py     unit tests
```

The modules can be developed in parallel, as the doc suggests. To reach the hardware stage,
replace the simulated "output off / pinned" screen state with calls to the room's AV controller
(e.g. a Crestron or Extron API). This doesn't touch `core.py`'s shortcut logic.
