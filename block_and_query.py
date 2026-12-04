import time
import os
import threading
import winsound
import psutil
import pyautogui
import keyboard
import win32gui
import win32process
import uiautomation as auto
from urllib.parse import urlparse
import pyttsx3
import win32api
import win32gui
import win32process
import win32api
import win32con
import pythoncom


def speak_text(text):
    """Speaks text aloud in a background thread with proper Windows COM initialization."""
    def _speak():
        pythoncom.CoInitialize()
        try:
            engine = pyttsx3.init()
            engine.setProperty('rate', 310) #can adjust to be faster as needed by updating the rate here
            engine.say(text)
            engine.runAndWait()
        finally:
            pythoncom.CoUninitialize()
            
    threading.Thread(target=_speak, daemon=True).start() #start speak process

#shorthand mapping for simplicty between .exe names and actual application names, non-exhaustive and should be updated as needed
APP_FRIENDLY_NAMES = {
    "chrome.exe": "Google Chrome",
    "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Firefox",
    "brave.exe": "Brave",
    "code.exe": "Visual Studio Code",
    "windowsterminal.exe": "Windows Terminal",
    "powershell.exe": "PowerShell",
    "cmd.exe": "Command Prompt",
    "explorer.exe": "File Explorer",
    "winword.exe": "Microsoft Word",
    "excel.exe": "Microsoft Excel",
    "spotify.exe": "Spotify",
    "discord.exe": "Discord",
    "slack.exe": "Slack",
    "whatsapp.exe": "WhatsApp",
    "whatsapp.root.exe": "WhatsApp"
}

def format_window_summary(hwnd, raw_title):
    """Formats a window as 'App Name - Brief Summary'."""
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        proc_name = psutil.Process(pid).name().lower()
    except Exception:
        proc_name = ""

    app_name = APP_FRIENDLY_NAMES.get(proc_name, proc_name.replace(".exe", "").title()) #turn .exe into shorthand for breif summary
    parts = [p.strip() for p in raw_title.split(" - ") if p.strip()]

    # Case 1: Web Browsers -> "Google Chrome - Site Name"
    if proc_name in BROWSERS:
        # Remove the browser name from the end (e.g., "Google Chrome")
        if len(parts) > 1 and parts[-1].lower() in ("google chrome", "microsoft edge", "mozilla firefox", "brave", "opera"):
            parts.pop()

        # If the tab has a site suffix like "Video Title - YouTube", grab just "YouTube"
        if len(parts) >= 2:
            site_name = parts[-1]
        elif parts:
            site_name = parts[0]
        else:
            return app_name

        # Shorten if a website puts a long sentence in the main title
        if len(site_name) > 30:
            site_name = site_name[:30].rsplit(" ", 1)[0] + "..."

        return f"{app_name} - {site_name}"

    # Case 2: Desktop Apps -> "Visual Studio Code - blocker.py"
    if parts:
        # Usually the first segment is the open document or file name
        brief = parts[0]
        if brief.lower() == app_name.lower():
            return app_name
        if len(brief) > 30:
            brief = brief[:30].rsplit(" ", 1)[0] + "..."
        return f"{app_name} - {brief}"

    return app_name

def describe_open_screens():
    """Finds only the frontmost (top) visible window on each screen and reads it aloud."""
    laptop_top = None
    external_top = None

    ignored_titles = {
        "Program Manager", "Settings", "Windows Input Experience",
        "OmApSvcBroker", "Realtek Audio Console", "Microsoft Text Input Application"
    } #safegaurd to avoid reading open background process

    def enum_windows_callback(hwnd, _):
        nonlocal laptop_top, external_top

        # Stop scanning early once we've found the top window for both screens
        if laptop_top and external_top:
            return False

        if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
            return True
            
        ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if ex_style & win32con.WS_EX_TOOLWINDOW:
            return True

        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        if (right - left) <= 0 or (bottom - top) <= 0:
            return True

        title = win32gui.GetWindowText(hwnd).strip()
        if not title or title in ignored_titles:
            return True

        summary_label = format_window_summary(hwnd, title)

        monitor = win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST)
        monitor_info = win32api.GetMonitorInfo(monitor)
        is_primary = bool(monitor_info.get("Flags", 0) & win32con.MONITORINFOF_PRIMARY)

        # Since EnumWindows goes top-to-bottom, the first match per screen is the frontmost window
        if is_primary and laptop_top is None:
            laptop_top = summary_label
        elif not is_primary and external_top is None:
            external_top = summary_label

        return True

    try:
        win32gui.EnumWindows(enum_windows_callback, None)
    except Exception:
        # EnumWindows raises an error when a callback returns False to stop early; safe to ignore
        pass

    speech_parts = []
    if laptop_top:
        speech_parts.append(f"Laptop screen: {laptop_top}.")
    else:
        speech_parts.append("Laptop has no active windows.")

    if external_top:
        speech_parts.append(f"External monitor: {external_top}.") #can be updated to be classroom display etc
    else:
        speech_parts.append("External monitor has no active window.")

    summary = " ".join(speech_parts)
    print(f"[SCREEN READOUT] {summary}") #visual print for us to debug
    speak_text(summary)

#shorthand mappings for simplicity
GOOGLE_APP_NAMES = {
    "docs.google.com/document": "Google Docs",
    "docs.google.com/spreadsheets": "Google Sheets",
    "docs.google.com/presentation": "Google Slides",
    "docs.google.com/forms": "Google Forms",
    "docs.google.com": "Google Docs Home",
    "calendar.google.com": "Google Calendar",
    "drive.google.com": "Google Drive",
    "mail.google.com": "Gmail",
    "meet.google.com": "Google Meet",
    "chat.google.com": "Google Chat",
    "slack.com" : "Slack"
}

def format_friendly_app_name(exe_name):
    """Converts an executable name like 'whatsapp.root.exe' into a clean spoken name."""
    clean = exe_name.lower().strip()
    if clean in APP_FRIENDLY_NAMES:
        return APP_FRIENDLY_NAMES[clean]
    
    # Strip '.root.exe' or '.exe' without stripping 'app' from words like 'whatsapp'
    base = clean.removesuffix(".root.exe").removesuffix(".exe")
    return base.replace(".", " ").title()


def read_blocklist_aloud():
    """Reads all currently blocked apps and websites aloud in a natural format."""
    apps = blocklist.get("apps", [])
    sites = blocklist.get("sites", [])

    if not apps and not sites:
        summary = "Your blocklist is currently empty."
        print(f"[BLOCKLIST READOUT] {summary}")
        speak_text(summary)
        return

    speech_parts = []

    if apps:
        friendly_apps = [format_friendly_app_name(app) for app in apps]
        speech_parts.append("Blocked apps: " + ", ".join(friendly_apps) + ".")
    else:
        speech_parts.append("No blocked apps.")

    if sites:
        friendly_sites = [GOOGLE_APP_NAMES.get(site, site) for site in sites]
        speech_parts.append("Blocked websites: " + ", ".join(friendly_sites) + ".")
    else:
        speech_parts.append("No blocked websites.")

    summary = " ".join(speech_parts)
    print(f"[BLOCKLIST READOUT] {summary}")
    speak_text(summary)


pyautogui.FAILSAFE = False

#blocking directories
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BLOCKLIST_FILE = os.path.join(SCRIPT_DIR, "blocklist.txt")
HISTORY_FILE = os.path.join(SCRIPT_DIR, "history.txt")
BROWSERS = ["chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"]

last_chime_time = 0 #track how frequently we chime so no double chimes

#.txt modification
def save_blocklist(data):
    with open(BLOCKLIST_FILE, "w", encoding="utf-8") as f:
        f.write("[APPS]\n")
        for app in data["apps"]:
            f.write(f"{app}\n")
        
        f.write("\n[SITES]\n")
        for site in data["sites"]:
            f.write(f"{site}\n")

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        for item in data["history"]:
            f.write(f"{item}\n")

#loads exisiting blocklist, otherwise creates default
def load_blocklist():
    data = {"apps": [], "sites": [], "history": []}

    if os.path.exists(BLOCKLIST_FILE):
        current_section = None
        with open(BLOCKLIST_FILE, "r", encoding="utf-8") as f:
            for line in f:
                clean = line.strip().lower()
                if not clean or clean.startswith("#"):
                    continue
                if clean == "[apps]":
                    current_section = "apps"
                elif clean == "[sites]":
                    current_section = "sites"
                elif current_section in ("apps", "sites"):
                    data[current_section].append(clean)
    else:
        # Use docs.google.com/spreadsheets instead of sheets.google.com
        data["apps"] = ["whatsapp.root.exe", "discord.exe"]
        data["sites"] = ["mail.google.com", "docs.google.com/spreadsheets", "chat.google.com", "slack.com"]
        save_blocklist(data)

    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data["history"] = [line.strip().lower() for line in f if line.strip()]

    return data

blocklist = load_blocklist()


#Audio chimes for different actions
def _play_block_tones(): 
    # Descending tone chime (600 Hz -> 400 Hz) = Blocked
    winsound.Beep(440, 350)
    
def _play_undo_tones():
    # Rising tone chime (400 Hz -> 550 Hz -> 700 Hz) = Removed / Unblocked
    winsound.Beep(578, 350)

def _play_empty_tones():
    # Low double-thud (250 Hz -> 250 Hz) = Nothing left in history to undo
    winsound.Beep(250, 120)
    time.sleep(0.03)
    winsound.Beep(250, 120)

def _play_add_tones():
    winsound.Beep(2314,250)

def play_block_chime():
    global last_chime_time
    current_time = time.time()
    if current_time - last_chime_time > 1.5: #avoid double playing chime
        threading.Thread(target=_play_block_tones, daemon=True).start()
        last_chime_time = current_time

def play_undo_chime():
    threading.Thread(target=_play_undo_tones, daemon=True).start()

def play_empty_chime():
    threading.Thread(target=_play_empty_tones, daemon=True).start()

def play_add_chime():
    threading.Thread(target=_play_add_tones, daemon=True).start()

#Window and process helpers
def get_active_process_name():
    try:
        hwnd = win32gui.GetForegroundWindow()
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        process = psutil.Process(pid)
        return process.name().lower()
    except Exception:
        return None

def get_browser_url():
    try:
        window = auto.GetForegroundControl()
        address_bar = window.EditControl(foundIndex=1)
        if address_bar.Exists(0, 0):
            url = address_bar.GetValuePattern().Value
            if url:
                return url.lower()
    except Exception:
        pass
    return None

def extract_base_domain(url):
    """
    - Standard sites (e.g., https://slack.com/messages) -> 'slack.com'
    - Google subdomains (e.g., https://mail.google.com/mail/u/0) -> 'mail.google.com'
    - Google Docs suite (e.g., https://docs.google.com/spreadsheets/d/123) -> 'docs.google.com/spreadsheets'
    """
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    parsed = urlparse(url)
    host = parsed.netloc.split(":")[0].lower()
    path_parts = [p for p in parsed.path.lower().split("/") if p]

    # Special handling for Google ecosystem apps
    if host == "google.com" or host.endswith(".google.com"):
        if host == "docs.google.com" and path_parts:
            # Handle optional account index paths like /spreadsheets/u/0/... or /u/0/spreadsheets/...
            for app_type in ("document", "spreadsheets", "presentation", "forms"):
                if app_type in path_parts[:3]:
                    return f"docs.google.com/{app_type}"
        return host

    # Standard behavior for all other websites
    parts = host.split(".")
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return host

def kill_app_by_name(target_name):
    for proc in psutil.process_iter(['name']):
        try:
            if proc.info['name'].lower() == target_name:
                proc.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

#Hotkey functions
def block_current_window():
    proc_name = get_active_process_name()
    if not proc_name:
        return

    if proc_name in ["cmd.exe", "windowsterminal.exe", "powershell.exe", "explorer.exe"]:
        print("Safety block prevented: Cannot block system/terminal windows.")
        return

    # Case 1: Web browser -> Extract base domain & close tab
    if proc_name in BROWSERS:
        url = get_browser_url()
        if url:
            domain = extract_base_domain(url)
            if domain and domain not in blocklist["sites"]:
                blocklist["sites"].append(domain)
                blocklist["history"].append(f"site:{domain}")
                save_blocklist(blocklist)
                print(f"[HOTKEY] Added domain to blocklist: '{domain}'")
                play_add_chime()
                pyautogui.hotkey('ctrl', 'w')
        else:
            print("Could not read URL from browser address bar.")

    # Case 2: Desktop app -> Add .exe & kill app
    else:
        if proc_name not in blocklist["apps"]:
            blocklist["apps"].append(proc_name)
            blocklist["history"].append(f"app:{proc_name}")
            save_blocklist(blocklist)
            print(f"[HOTKEY] Added app to blocklist: '{proc_name}'")
            play_add_chime()
            kill_app_by_name(proc_name)

def undo_last_block():
    if not blocklist["history"]:
        print("[UNDO] No recently added items to remove.")
        play_empty_chime()
        return

    # Pop the most recently added item from history
    last_entry = blocklist["history"].pop()
    item_type, item_name = last_entry.split(":", 1)

    if item_type == "site" and item_name in blocklist["sites"]:
        blocklist["sites"].remove(item_name)
        print(f"[UNDO] Removed website from blocklist: '{item_name}'")
    elif item_type == "app" and item_name in blocklist["apps"]:
        blocklist["apps"].remove(item_name)
        print(f"[UNDO] Removed app from blocklist: '{item_name}'")

    save_blocklist(blocklist)
    play_undo_chime()

# --- Background Monitor ---

def check_and_block():
    # 1. Check running desktop applications
    killed_apps = set()
    for proc in psutil.process_iter(['name']):
        try:
            proc_name = proc.info['name'].lower()
            if proc_name in blocklist["apps"]:
                proc.kill()
                killed_apps.add(proc_name)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    for app_name in killed_apps:
        print(f"Blocked app: {app_name}")
        play_block_chime()

    # 2. Check active browser URL
    proc_name = get_active_process_name()
    if proc_name in BROWSERS:
        url = get_browser_url()
        if url:
            current_site = extract_base_domain(url)
            if current_site in blocklist["sites"]:
                print(f"Blocked site detected: {current_site}")
                play_block_chime()
                pyautogui.hotkey('ctrl', 'w')
                time.sleep(0.5)

if __name__ == "__main__":
    auto.UIAutomationInitializerInThread()
    
    keyboard.add_hotkey('shift+windows+a', block_current_window)
    keyboard.add_hotkey('shift+windows+u', undo_last_block)
    keyboard.add_hotkey('shift+windows+q', describe_open_screens)
    keyboard.add_hotkey('shift+windows+l', read_blocklist_aloud)
    
    print("Blocker is running!")
    print(f"Blocklist saved at: {BLOCKLIST_FILE}")
    print("  [Shift + Alt + A] -> Block & close active app or website")
    print("  [Shift + Alt + U] -> Undo last add to the blocklist")
    print("  [Shift + Alt + Q] -> Query laptop and monitor screens for active applications")
    print("  [Shift + Alt + L] -> List all items currently on the blocklist")
    print("  [Ctrl + C]        -> Stop script")

    
    while True:
        check_and_block()
        time.sleep(0.5)
