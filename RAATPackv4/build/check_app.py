"""Does the packaged program work, and does it calculate exactly what the project calculates? (plan tasks 51 and 52)

    python check_app.py dist/RAATPack4.app/Contents/MacOS/RAATPack4
    python check_app.py dist/RAATPack4/RAATPack4.exe
    python check_app.py dist/RAATPack4/RAATPack4.exe --window picture.png       also open its window, and on Windows keep a picture of it

Two mixes with every kind of test are calculated here, from the project, and saved as mix files. The packaged program opens them and
calculates everything again, and every number has to be the same to the last digit. It has its own empty data folder, so nobody's mixes are
touched, and it is not told about any Python on this computer.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
from raatpack4 import __version__  # noqa: E402
from raatpack4.library import examples, mixfile  # noqa: E402
from raatpack4.library.store import Library  # noqa: E402

WINDOWS = sys.platform.startswith("win")
NAME = "RAAT-Pack 4"
BEGINNINGS = {"xlsx": b"PK", "pdf": b"%PDF", "png": b"\x89PNG", "csv": b"\xef\xbb\xbf"}
FAILED = []


def check(what: str, ok: object, found: object = "") -> None:
    print(f"    {'ok ' if ok else 'NO '} {what}" + (f": {found}" if found and not ok else ""), flush=True)
    if not ok:
        FAILED.append(what)


def mix_files(folder: Path) -> dict:
    """The two example mixes, calculated from the project. They have all ten kinds of tests."""
    library = Library(folder)
    return {m["name"]: mixfile.pack(library, m["id"], "Check") for m in examples.add(library, "Check")}


def launch(program: Path, folder: Path, *options: str) -> subprocess.Popen:
    """Starts it with its own data folder. It only finds what every computer has, as after a double click, so no Python."""
    clean = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "VIRTUAL_ENV", "DYLD", "MPL"))}
    path = rf"{os.environ['SYSTEMROOT']}\System32;{os.environ['SYSTEMROOT']}" if WINDOWS else "/usr/bin:/bin:/usr/sbin:/sbin"
    return subprocess.Popen([str(program), *options], env=clean | {"RAATPACK4_DATA_DIR": str(folder), "PATH": path}, cwd=folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def written(folder: Path) -> str:
    log = folder / "logs" / "raatpack4.log"
    return log.read_text(encoding="utf-8") if log.exists() else "It wrote no log."


def started(program: Path, folder: Path):
    with socket.socket() as s:                           # a program without a console cannot say its address
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    running, since = launch(program, folder, "--no-window", "--port", str(port)), time.monotonic()
    page = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=120)
    while running.poll() is None and time.monotonic() - since < 120:
        try:
            if page.get("/api/health").json().get("version") == __version__:
                return running, page, time.monotonic() - since
        except httpx.HTTPError:
            time.sleep(0.05)
    running.kill()
    raise SystemExit("The packaged program did not start.\n" + written(folder))


# ---- what is on the screen, on Windows ----

if WINDOWS:
    from ctypes import wintypes
    USER = ctypes.windll.user32
    USER.SetProcessDPIAware()                            # or it hears sizes that were already divided
    EACH = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    USER.EnumWindows.argtypes = [EACH, wintypes.LPARAM]
    USER.EnumChildWindows.argtypes = [wintypes.HWND, EACH, wintypes.LPARAM]
    USER.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_void_p]
    USER.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    USER.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
    for one in (USER.IsWindowVisible, USER.IsWindowEnabled, USER.IsZoomed):
        one.argtypes = [wintypes.HWND]
    GDI = ctypes.windll.gdi32
    USER.GetDC.argtypes, USER.GetDC.restype = [wintypes.HWND], wintypes.HDC
    USER.ReleaseDC.argtypes, USER.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC], [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    USER.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
    GDI.CreateCompatibleDC.argtypes, GDI.CreateCompatibleDC.restype = [wintypes.HDC], wintypes.HDC
    GDI.CreateCompatibleBitmap.argtypes, GDI.CreateCompatibleBitmap.restype = [wintypes.HDC, ctypes.c_int, ctypes.c_int], wintypes.HBITMAP
    GDI.SelectObject.argtypes, GDI.SelectObject.restype = [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ
    GDI.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]


def words(handle: int) -> str:
    text = ctypes.create_unicode_buffer(512)
    USER.SendMessageW(handle, 0x0D, 512, text)           # WM_GETTEXT, which also reads the buttons of another program
    return text.value


def windows(title: str) -> list:
    """The windows with this title that can be seen: each one, and the number of its program."""
    found = []

    def each(handle, _):
        owner, says = wintypes.DWORD(), ctypes.create_unicode_buffer(512)
        USER.GetWindowTextW(wintypes.HWND(handle), says, 512)              # does not wait for a program that is busy
        if says.value == title and USER.IsWindowVisible(handle):
            USER.GetWindowThreadProcessId(handle, ctypes.byref(owner))
            found.append((handle, owner.value))
        return True
    USER.EnumWindows(EACH(each), 0)
    return found


def buttons(window: int) -> dict:
    """What can be read in a window: the words, and where they are."""
    found = {}

    def each(handle, _):
        if USER.IsWindowVisible(handle):
            found[words(handle).replace("&", "")] = handle
        return True
    USER.EnumChildWindows(window, EACH(each), 0)
    return found


def on_screen(process: int) -> None:
    """All of the window has to be on the screen and above the taskbar, or its title bar or its X cannot be reached."""
    window = next((handle for handle, owner in windows(NAME) if owner == process), None)
    free, at = wintypes.RECT(), wintypes.RECT()
    USER.SystemParametersInfoW(0x30, 0, ctypes.byref(free), 0)             # SPI_GETWORKAREA
    if window is not None:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(window), 9, ctypes.byref(at), ctypes.sizeof(at))      # DWMWA_EXTENDED_FRAME_BOUNDS
    fills = window is not None and bool(USER.IsZoomed(window))
    edge = 8 if fills else 0                             # Windows puts the borders of a window that fills the screen just outside it
    where = [at.left, at.top, at.right, at.bottom]
    check(f"all of its window is on the screen of {USER.GetSystemMetrics(0)} x {USER.GetSystemMetrics(1)}: {at.right - at.left} x {at.bottom - at.top}{', filling it' if fills else ''}",
          window is not None and at.right > at.left and at.left >= free.left - edge and at.top >= free.top - edge and at.right <= free.right + edge and at.bottom <= free.bottom + edge,
          [where, [free.left, free.top, free.right, free.bottom]])


def pictures(title: str, path: Path) -> None:
    """The whole screen, and beside it the window alone, for when something else covers it: Windows 11 on GitHub's computers first asks its owner
    some questions, over everything."""
    from PIL import Image, ImageGrab
    try:
        ImageGrab.grab().save(path)
        window, at, head = windows(title)[0][0], wintypes.RECT(), (ctypes.c_uint32 * 10)()
        USER.GetWindowRect(window, ctypes.byref(at))
        wide, high = at.right - at.left, at.bottom - at.top
        screen = USER.GetDC(None)
        copy = GDI.CreateCompatibleDC(screen)
        drawn = GDI.CreateCompatibleBitmap(screen, wide, high)
        before = GDI.SelectObject(copy, drawn)
        USER.PrintWindow(window, copy, 2)                # PW_RENDERFULLCONTENT
        GDI.SelectObject(copy, before)
        head[0], head[1], head[2], head[3] = 40, wide, -high & 0xFFFFFFFF, 1 | 32 << 16          # BITMAPINFOHEADER: from the top, 32 bits
        dots = ctypes.create_string_buffer(wide * high * 4)
        GDI.GetDIBits(copy, drawn, 0, high, dots, head, 0)
        USER.ReleaseDC(None, screen)
        Image.frombuffer("RGB", (wide, high), dots.raw, "raw", "BGRX", 0, 1).save(path.with_name(f"{path.stem}-alone.png"))
    except (OSError, IndexError) as e:
        print(f"        no picture could be taken: {e}")


# ---- the program ----

def window(program: Path, folder: Path, picture: Path) -> None:
    """Opens it as a person does. Its log then has to show that the screens are running inside the window and asked the program for something."""
    running, since = launch(program, folder, "--debug"), time.monotonic()
    while running.poll() is None and time.monotonic() - since < 120 and not (seen := re.search(r'"GET /api/(?!health).*" 200', written(folder))):
        time.sleep(0.2)
    seconds = time.monotonic() - since
    check(f"its window opens and shows the screens: {seconds:.1f} s", seen and "opens in the browser" not in written(folder), written(folder))
    if seen and WINDOWS:                                 # a Mac asks its owner before it lets a program take a picture
        time.sleep(3)
        on_screen(running.pid)
        pictures(NAME, picture)
        # Like the X of the window.
        subprocess.run(["taskkill", "/PID", str(running.pid)], check=False, capture_output=True)
        try:
            code = running.wait(timeout=30)
        except subprocess.TimeoutExpired:
            code = "it stayed open"
        check("closing the window ends it tidily", code == 0 and not (folder / "running.json").exists(), f"{code}\n{written(folder)}")
    if running.poll() is None:
        running.kill()
        running.wait()


def contents(program: Path) -> dict:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in program.parent.rglob("*") if p.is_file()}


def pythons_of_others(running: subprocess.Popen, program: Path) -> list:
    """What the program has loaded from a Python that is not its own."""
    asked = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-Process -Id {running.pid}).Modules.FileName"], capture_output=True, encoding="utf-8", errors="replace")
    loaded = [line.strip() for line in asked.stdout.splitlines() if line.strip()]
    if len(loaded) < 20:
        return ["Windows did not say what is loaded", asked.stderr[:300]]
    return [m for m in loaded if "python" in m.lower() and not m.lower().startswith(str(program.parent).lower())]


def whole(page: httpx.Client, given: dict) -> None:
    """Everything a person would come across, once."""
    start = page.get("/")
    script = next((part.split('"')[0] for part in start.text.split('src="')[1:]), "")
    check("the screens are there", start.status_code == 200 and script and page.get(script.lstrip(".")).status_code == 200)
    shipped = [p for p in (BACKEND / "data" / "templates").glob("*.xlsx") if not p.name.startswith("~$")]
    check(f"all {len(shipped)} file templates are there", len(page.get("/api/templates").json()["templates"]) == len(shipped))
    page.put("/api/person", json={"name": "Check"})

    tried: set = set()
    for name, data in given.items():
        opened = page.post("/api/mixes/open", files={"file": (f"{name}.raatmix", data)})
        check(f"{name} from the project opens", opened.status_code == 200, opened.text[:300])
        if opened.status_code != 200:
            continue
        mix = next(m["id"] for m in page.get("/api/mixes").json() if m["name"] == name)
        found = page.get(f"/api/mixes/{mix}/recheck").json()
        states = found["states"]
        check(f"{name}: all {found['values']:,} saved numbers of {found['results']} results are the same to the last digit", states["same"] == found["results"] > 0 == sum(states.values()) - states["same"], states)
        check(f"{name}: the {len(json.loads((BACKEND / 'raatpack4/engine/fingerprints.json').read_text())['files'])} calculation files are the approved ones, and the stored files are whole",
              found["changed_calculations"] == found["bad_files"] == [], [found["changed_calculations"], found["bad_files"]])
        runs = page.get(f"/api/mixes/{mix}/tests").json()
        for kind in dict.fromkeys(r["test"] for r in runs if r["test"] not in tried):
            tried.add(kind)
            one = next(r["id"] for r in runs if r["test"] == kind)
            for form in BEGINNINGS:
                report(page, f"{name}: {kind} report as {form}", f"/api/mixes/{mix}/reports/test", {"test": kind, "runs": [one], "format": form})
        for form in ("xlsx", "pdf"):
            report(page, f"{name}: report of the whole mix as {form}", f"/api/mixes/{mix}/reports/mix", {"format": form})

    # The program's own example files, read with its own templates.
    page.post("/api/mixes", json={"name": "Practice"})
    mix = next(m["id"] for m in page.get("/api/mixes").json() if m["name"] == "Practice")
    from raatpack4.library import example_plan
    e = next(e for e in example_plan.FILES if e.test == "ideal_ct")
    seen = page.post(f"/api/mixes/{mix}/tests/preview", data={"test": e.test, "template": "MTS_TWSX_stroke_mm_load_kN_-_IDEAL-CT_Bond"},
                     files={"files": (e.name, (BACKEND.parent / "example-data" / e.path).read_bytes())})
    check("a machine file is read, and known as example data", seen.status_code == 200 and '"example":true' in seen.text.replace(" ", ""), seen.text[:300])


def report(page: httpx.Client, what: str, path: str, body: dict) -> None:
    made = page.post(path, json=body)
    data = page.get(f"/api/reports/{made.json()['name']}").content if made.status_code == 200 else b""
    if not data.startswith(BEGINNINGS[body["format"]]):
        check(what, False, made.text[:300])
    else:
        REPORTS.append(what)


REPORTS: list = []

if __name__ == "__main__":
    asked = argparse.ArgumentParser(description="Does the packaged program work, and does it calculate exactly what the project calculates?")
    asked.add_argument("program", type=Path)
    asked.add_argument("--window", type=Path, metavar="PICTURE", help="also open its window, and on Windows keep a picture of the screen here")
    options = asked.parse_args()
    program = options.program.resolve()
    before = contents(program) if WINDOWS else {}        # on a Mac, the signature shows it
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as here:
        folders = [Path(here) / name for name in ("project", "app", "window")]
        [f.mkdir() for f in folders]
        given = mix_files(folders[0])
        for time_of_day in ("first", "second"):          # the first start also makes the list of fonts
            running, page, seconds = started(program, folders[1])
            check(f"it starts, {time_of_day} time: {seconds:.1f} s", True)
            if time_of_day == "first":
                whole(page, given)
                check(f"{len(REPORTS)} reports are made", REPORTS)
                if WINDOWS:
                    others = pythons_of_others(running, program)
                    check("it uses no other Python on this computer", not others, others)
            page.close()
            running.terminate()
            code = running.wait(timeout=30)
            if not WINDOWS:                              # there it is ended at once, without being told
                check("it stops tidily", code == 0 and not (folders[1] / "running.json").exists(), code)
        if options.window:
            window(program, folders[2], options.window)
    if WINDOWS:
        check(f"running it changed none of its {len(before)} files", contents(program) == before)
    print("\n" + ("These went wrong:\n    " + "\n    ".join(FAILED) if FAILED else "Everything is all right."))
    sys.exit(bool(FAILED))
