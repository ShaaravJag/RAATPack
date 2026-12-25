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


def window(program: Path, folder: Path, picture: Path) -> None:
    """Opens it as a person does. Its log then has to show that the screens are running inside the window and asked the program for something."""
    running, since = launch(program, folder, "--debug"), time.monotonic()
    while running.poll() is None and time.monotonic() - since < 120 and not (seen := re.search(r'"GET /api/(?!health).*" 200', written(folder))):
        time.sleep(0.2)
    seconds = time.monotonic() - since
    check(f"its window opens and shows the screens: {seconds:.1f} s", seen and "opens in the browser" not in written(folder), written(folder))
    if seen and WINDOWS:                                 # a Mac asks its owner before it lets a program take a picture
        from PIL import ImageGrab
        time.sleep(3)
        try:
            ImageGrab.grab().save(picture)
        except OSError as e:
            print(f"        no picture could be taken: {e}")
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
