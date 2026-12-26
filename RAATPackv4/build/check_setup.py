"""Does the installer work the way a person uses it? For Windows (plan task 52).

    python check_setup.py RAATPack4-Setup.exe PICTURES [--screen 1366x768 --screen 1920x1080]

It clicks Install and Finish, looks at the program that opens then, lets check_app.py compare its numbers, installs once more over the open
program, and removes it. PICTURES is a folder for pictures of the screen. With --screen the resolution of the screen is changed.

This installs and removes the real program, so it stops if RAAT-Pack 4 has ever been used on this computer.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
import winreg
from ctypes import wintypes
from pathlib import Path

import httpx

import check_app
from check_app import NAME, check

SETUP = f"Setup - {NAME}"
APP = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "RAATPack4"
PROGRAM, DATA = APP / "RAATPack4.exe", Path(os.environ["APPDATA"]) / "RAATPack4"
LINKS = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs" / f"{NAME}.lnk"
INSTALLED = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
QUIET = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]


def installed() -> dict:
    """What Windows lists under Settings > Apps."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, INSTALLED) as every:
            for i in range(winreg.QueryInfoKey(every)[0]):
                with winreg.OpenKey(every, winreg.EnumKey(every, i)) as one:
                    says = {winreg.EnumValue(one, n)[0]: winreg.EnumValue(one, n)[1] for n in range(winreg.QueryInfoKey(one)[1])}
                if says.get("DisplayName") == NAME:
                    return says
    except FileNotFoundError:
        pass                                             # nothing was ever installed for this person alone
    return {}


def shell(command: str) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, encoding="utf-8", errors="replace").stdout.strip()


def click(title: str, button: str, seconds: float) -> bool:
    """Clicks a button of the installer once it is there and can be clicked."""
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        for window, _ in check_app.windows(title):
            part = check_app.buttons(window).get(button)
            if part and check_app.USER.IsWindowEnabled(part):
                check_app.USER.PostMessageW(part, 0xF5, 0, 0)              # BM_CLICK
                return True
        time.sleep(0.2)
    return False


def shows(title: str, button: str, seconds: float) -> bool:
    """Waits for a window, or for a button in it."""
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if any(not button or button in check_app.buttons(window) for window, _ in check_app.windows(title)):
            return True
        time.sleep(0.2)
    return False


def running() -> dict:
    try:
        return json.loads((DATA / "running.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def answers(seconds: float) -> dict:
    """What the installed program says once it is open."""
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        try:
            return httpx.get(f"http://127.0.0.1:{running()['port']}/api/health", timeout=5).json()
        except (KeyError, httpx.HTTPError):
            time.sleep(0.2)
    return {}


class Mode(ctypes.Structure):                            # DEVMODEW
    _fields_ = [("name", wintypes.WCHAR * 32), ("versions", wintypes.WORD * 2), ("size", wintypes.WORD), ("extra", wintypes.WORD), ("fields", wintypes.DWORD),
                ("place", wintypes.DWORD * 4), ("print", ctypes.c_short * 5), ("form", wintypes.WCHAR * 32), ("pixels", wintypes.WORD), ("bits", wintypes.DWORD),
                ("wide", wintypes.DWORD), ("high", wintypes.DWORD), ("flags", wintypes.DWORD), ("hertz", wintypes.DWORD), ("rest", wintypes.DWORD * 8)]


def resolution(wide: int, high: int) -> bool:
    """Changes the resolution of the screen. False if this screen cannot be that size."""
    mode = Mode(size=ctypes.sizeof(Mode))
    check_app.USER.EnumDisplaySettingsW(None, -1, ctypes.byref(mode))
    mode.wide, mode.high, mode.fields = wide, high, 0x180000                # DM_PELSWIDTH | DM_PELSHEIGHT
    done = check_app.USER.ChangeDisplaySettingsW(ctypes.byref(mode), 0) == 0
    time.sleep(3)
    return done


if __name__ == "__main__":
    asked = argparse.ArgumentParser(description="Does the installer work the way a person uses it?")
    asked.add_argument("setup", type=Path)
    asked.add_argument("pictures", type=Path)
    asked.add_argument("--screen", action="append", default=[], help="also open the program at this resolution, such as 1366x768")
    options = asked.parse_args()
    if APP.exists() or DATA.exists() or installed():
        sys.exit(f"STOPPED: {NAME} was already used on this computer. This check would remove it.")
    options.pictures.mkdir(parents=True, exist_ok=True)

    def picture(title: str, name: str) -> None:
        check_app.pictures(title, options.pictures / f"{name}.png")

    print("The installer, with its buttons")
    subprocess.Popen([str(options.setup.resolve())])
    check("it opens, and Install is the first thing it asks", shows(SETUP, "Install", 60))
    check("it needs no administrator password", b'level="asInvoker"' in options.setup.read_bytes())
    time.sleep(2)
    picture(SETUP, "1-install")
    since = time.monotonic()
    click(SETUP, "Install", 20)
    done = shows(SETUP, "Finish", 300)
    check(f"it installs: {time.monotonic() - since:.0f} s", done and PROGRAM.exists())
    time.sleep(1)
    picture(SETUP, "2-finish")
    check("Finish can be clicked", click(SETUP, "Finish", 20))
    says = installed()
    check(f"Windows lists it: {says.get('DisplayName')} {says.get('DisplayVersion')}, {says.get('Publisher')}", says.get("DisplayVersion") == check_app.__version__, says)
    desktop = Path(shell("[Environment]::GetFolderPath('Desktop')")) / f"{NAME}.lnk"
    for where, link in {"the desktop": desktop, "the Start menu": LINKS}.items():
        target = shell(f"(New-Object -ComObject WScript.Shell).CreateShortcut('{link}').TargetPath") if link.exists() else "there is none"
        check(f"its icon on {where} opens it", target.lower() == str(PROGRAM).lower(), target)
    check("no file of it is marked as from the internet", not shell(f"Get-ChildItem '{APP}' -Recurse -File | Get-Item -Stream Zone.Identifier -ErrorAction SilentlyContinue"))

    print("The program that opens after Finish")
    check("it opens by itself", answers(120).get("app") == NAME, check_app.written(DATA))
    check("its window is there", shows(NAME, "", 60))
    time.sleep(4)
    picture(NAME, "3-first-screen")
    check_app.on_screen(running().get("pid", 0))

    print("Installing once more, over the open program")
    left_over = APP / "_internal" / "of an older version.py"
    left_over.write_text("", encoding="utf-8")
    before = check_app.contents(PROGRAM)
    code = subprocess.run([str(options.setup.resolve()), *QUIET], timeout=300).returncode
    check("the open program is closed, and the new one installed", code == 0 and not check_app.windows(NAME), code)
    ours = [{p: said for p, said in found.items() if not p.name.startswith("unins")} for found in (before, check_app.contents(PROGRAM))]
    check("nothing of the older version stays", ours[0].pop(left_over) and ours[0] == ours[1], sorted(map(str, ours[0].keys() ^ ours[1].keys()))[:5])

    print("The installed program")
    screens = [tuple(map(int, s.split("x"))) for s in options.screen]
    code = subprocess.run([sys.executable, "-B", "-W", "ignore", str(Path(check_app.__file__)), str(PROGRAM), "--window", str(options.pictures / "4-window.png")]).returncode
    check("check_app.py found nothing wrong", code == 0)
    for wide, high in screens:
        if not resolution(wide, high):
            print(f"        this screen cannot be {wide} x {high}")
            continue
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            check_app.window(PROGRAM, Path(folder), options.pictures / f"5-on-{wide}x{high}.png")

    print("Removing it")
    kept = {p.name for p in DATA.iterdir()}
    code = subprocess.run([str(APP / "unins000.exe"), *QUIET], timeout=120).returncode
    until = time.monotonic() + 30                        # it goes on for a moment as a copy of itself
    while APP.exists() and time.monotonic() < until:
        time.sleep(0.5)
    check("the program, its icons and its entry are gone", code == 0 and not APP.exists() and not desktop.exists() and not LINKS.exists() and not installed(), [code, [str(p) for p in APP.rglob("*")][:5]])
    check("the mixes stay", kept and {p.name for p in DATA.iterdir()} == kept and (DATA / "mixes.db").exists(), kept)

    print("\n" + ("These went wrong:\n    " + "\n    ".join(check_app.FAILED) if check_app.FAILED else "Everything is all right."))
    sys.exit(bool(check_app.FAILED))
