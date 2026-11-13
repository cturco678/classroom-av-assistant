"""End-to-end startup check: run the real program, press shortcuts, read the state.

    python tests/smoke.py            (used by the GitHub check on Mac and Windows)

Exercises the real speech engine, the global hotkey listener and live mode
on whatever OS it runs on, so a Windows-only crash shows up here.
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8799
BASE = f"http://127.0.0.1:{PORT}"


def get_state():
    with urllib.request.urlopen(f"{BASE}/api/state", timeout=5) as r:
        return json.load(r)


def press(key):
    req = urllib.request.Request(f"{BASE}/api/key", data=json.dumps({"key": key}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(req, timeout=5).read()


def main():
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "run_demo.py"), "--no-browser", "--live", "--port", str(PORT)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace",
    )
    try:
        for _ in range(60):
            try:
                state = get_state()
                break
            except OSError:
                if proc.poll() is not None:
                    raise SystemExit("program exited during startup")
                time.sleep(0.5)
        else:
            raise SystemExit("server never came up")

        press("I")
        time.sleep(0.5)
        last = get_state()["last_message"]
        assert last.startswith("All screens"), last

        press("W")
        press("3")
        time.sleep(0.5)
        state = get_state()
        assert any(s["pinned"] for s in state["screens"]), "screen 3 should be pinned"

        press("H")
        press("B")
        press("H")
        time.sleep(2)  # let speech, hotkeys and live mode run for a moment
        assert proc.poll() is None, "program crashed"
        print("SMOKE TEST PASSED:", get_state()["last_message"])
    finally:
        proc.terminate()
        try:
            out, _ = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, _ = proc.communicate()
        print("---- program output ----")
        print(out)
        if "Traceback" in out:
            raise SystemExit("program printed an error (see above)")


if __name__ == "__main__":
    main()
