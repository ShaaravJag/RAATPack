"""RAAT-Pack 4 as people open it: a program with its own window and nothing to install (SPEC M-7, plan tasks 51 and 52).

    RAATPack4                     normal use
    RAATPack4 --no-window         only the server; prints its address
    RAATPack4 --port 8766         this port, and not a free one
    RAATPack4 --new-instance      even if it is already open
    RAATPack4 --debug             more in the log

The server runs inside the program and only answers this computer. The window shows it with what the computer already has: WebKit on a Mac,
Edge WebView2 on Windows. If that fails, it opens in the browser. There is no console, so everything is also written to a log.

It is version 3's launcher, with these differences:
- The window comes first, and the program loads behind it.
- The port is taken before anything else. So a second copy also finds one that is still starting.
- A remembered port only counts if RAAT-Pack 4 answers on it. After a restart it can belong to another program.
- Text can be selected in the window, so numbers can be copied out of a table.
- Closing the window waits for a save that is under way.
"""
from __future__ import annotations

import argparse
import html
import http.client
import importlib
import json
import logging
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import uvicorn

from raatpack4 import __version__, config               # not relative: PyInstaller runs this file by itself
from raatpack4.library.errors import LibraryError

NAME = "RAAT-Pack 4"
LOG = logging.getLogger("raatpack4.desktop")
_STOP = threading.Event()
USUAL, SMALLEST = (1440, 920), (1000, 600)              # the window, wide and high


# ---- the log, and failures ----

def _ensure_streams() -> None:
    """A program without a console has no stdout and stderr, and whatever writes to them fails."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name, None) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def _writable_dir(folder: Path) -> bool:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _folders() -> List[Path]:
    """Where it may write: the data folder, or else the computer's folder for temporary files."""
    spare = Path(tempfile.gettempdir()) / "RAATPack4"
    try:
        return [config.data_folder(), spare]
    except Exception:                                    # not even a home folder
        return [spare]


def _log_path() -> Optional[Path]:
    """Never fails, because this is the first thing it does. Nothing if it cannot write anywhere."""
    return next((d / "logs" / "raatpack4.log" for d in _folders() if _writable_dir(d / "logs")), None)


def _setup_logging(debug: bool) -> Optional[Path]:
    path = _log_path()
    handlers: List[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if path is not None:
        handlers.append(logging.FileHandler(path, encoding="utf-8"))
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO, format="%(asctime)s  %(levelname)-7s %(name)s: %(message)s", handlers=handlers, force=True)
    logging.getLogger("matplotlib").setLevel(logging.WARNING)       # it names every font it cannot use
    return path


def _where(log: Optional[Path]) -> str:
    return f"Details are in this log:\n{log}" if log else "No log could be written."


def _show(text: str) -> None:
    """A message of the computer itself, for when there is no window."""
    title = f"{NAME} could not start"
    if sys.platform == "darwin":
        script = f'display dialog {json.dumps(text, ensure_ascii=False)} with title "{title}" buttons {{"OK"}} default button "OK" with icon stop'
        subprocess.run(["osascript", "-e", script], check=False, capture_output=True, timeout=120)
    elif sys.platform.startswith("win"):
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)
    else:
        print(text, file=sys.stderr)


def _fatal(problem: str, log: Optional[Path]) -> None:
    """The last thing that happens on a bad day, so it must not fail itself."""
    try:
        LOG.error(problem)
        _show(f"{problem}\n\n{_where(log)}")
    except Exception:
        LOG.error("the message could not be shown\n%s", traceback.format_exc())


def _pin_matplotlib_cache() -> None:
    """Keeps matplotlib's list of fonts in the data folder. Making it takes seconds, and PyInstaller throws it away at the end of each run.

    Has to come before matplotlib is loaded. Outside the packaged program, a folder that someone chose is left as it is.
    """
    if os.environ.get("MPLCONFIGDIR") and not getattr(sys, "frozen", False):
        return
    folder = next((d / "cache" / "matplotlib" for d in _folders() if _writable_dir(d / "cache" / "matplotlib")), None)
    if folder is not None:
        os.environ["MPLCONFIGDIR"] = str(folder)


def _list_fonts() -> None:
    """Makes that list before the first report needs it, because a Mac takes about ten seconds to name its fonts. After that it is only read."""
    try:
        import matplotlib.font_manager  # noqa: F401
    except Exception:
        LOG.warning("the list of fonts could not be made\n%s", traceback.format_exc())


# ---- one copy at a time ----

def _lock_path() -> Path:
    return config.data_folder() / "running.json"


def _answers(port: int, timeout: float = 0.5) -> Optional[bool]:
    """True if RAAT-Pack 4 is on this port, and False if nothing or another program is. None if something is there that says nothing yet."""
    ask = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        ask.connect()
    except OSError:
        return False
    try:
        ask.request("GET", "/api/health")
        return json.loads(ask.getresponse().read()).get("app") == NAME
    except TimeoutError:
        return None
    except (OSError, http.client.HTTPException, ValueError, AttributeError):
        return False
    finally:
        ask.close()


def _existing_instance() -> Optional[str]:
    """The address of a copy that is already open. What a crash left behind is cleaned up, so it never stops a start."""
    try:
        lock = _lock_path()
        note = json.loads(lock.read_text(encoding="utf-8"))
        port, process = int(note["port"]), note["pid"]
    except Exception:
        return None
    if process == os.getpid():
        return None
    if _answers(port) is not False:
        return f"http://127.0.0.1:{port}/"
    lock.unlink(missing_ok=True)
    return None


def _claim_instance(port: int) -> None:
    try:
        _lock_path().parent.mkdir(parents=True, exist_ok=True)
        _lock_path().write_text(json.dumps({"pid": os.getpid(), "port": port}), encoding="utf-8")
    except Exception as e:
        LOG.warning("could not note that this copy is open: %s", e)


def _release_instance() -> None:
    try:
        if json.loads(_lock_path().read_text(encoding="utf-8"))["pid"] == os.getpid():
            _lock_path().unlink()
    except Exception:
        pass                                             # no note, or not ours


# ---- the server ----

def _listen(port: int) -> socket.socket:
    """Takes a port, 0 for any free one. From here on nothing else can have it."""
    s = socket.socket()
    try:
        if not sys.platform.startswith("win"):           # there it would let two programs have the same port
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", port))
        s.listen(128)
        return s
    except OSError:
        s.close()
        raise


class Program:
    """RAAT-Pack 4 itself, running in the background of this process."""

    def __init__(self, port: int, debug: bool):
        self.debug = debug
        self.listening = _listen(port)
        self.port = self.listening.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}/"
        self.server: Optional[uvicorn.Server] = None
        self.thread: Optional[threading.Thread] = None
        self._problem: Optional[str] = None
        self._starting = threading.Lock()

    def start(self) -> str:
        """Loads it and waits until it answers. Gives back what went wrong, or nothing. Asked again, it says the same."""
        with self._starting:
            if self._problem is None:
                try:
                    self._problem = self._start()
                except LibraryError as e:
                    self._problem = str(e)
                except Exception:
                    LOG.error("could not start\n%s", traceback.format_exc())
                    self._problem = "Something in the program itself went wrong."
            return self._problem

    def _start(self) -> str:
        folder = config.data_folder()
        if not _writable_dir(folder):
            return f"RAAT-Pack cannot write to its data folder:\n{folder}\n\nYour mixes and reports are kept there."
        _pin_matplotlib_cache()
        from raatpack4.api.app import app                # slow: this is what loads the calculations
        from raatpack4.library.store import Library
        LOG.info("version %s, data folder %s", __version__, folder)
        Library(folder)                                  # says in words if the saved mixes cannot be opened
        # log_config=None: uvicorn would write to a console that is not there. Now everything goes to our log.
        self.server = uvicorn.Server(uvicorn.Config(app, log_config=None, log_level="debug" if self.debug else "warning"))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.listening]}, daemon=True, name="raatpack4-server")
        self.thread.start()
        until = time.monotonic() + 90
        while self.thread.is_alive() and time.monotonic() < until:
            if _answers(self.port):
                LOG.info("open at %s", self.url)
                threading.Thread(target=_list_fonts, daemon=True, name="raatpack4-fonts").start()
                return ""
            time.sleep(0.05)
        return "The part of the program that does the work did not start."

    def stop(self) -> None:
        """Waits for what is under way, such as a save."""
        if self.server is not None and self.thread is not None:
            self.server.should_exit = True
            self.thread.join(timeout=10)
        self.listening.close()


def _install_signal_handlers() -> None:
    def stop(number, frame):
        LOG.info("told to stop (signal %s)", number)
        _STOP.set()
    for name in ("SIGTERM", "SIGINT", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)


def _serve_until_interrupted(thread: threading.Thread) -> None:
    """In short steps, because waiting for a thread without an end cannot be interrupted on Windows."""
    while thread.is_alive() and not _STOP.is_set():
        _STOP.wait(0.5)


# ---- the window ----

_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>RAAT-Pack 4</title><style>
 html,body{height:100%;margin:0}
 body{background:#F7F8F6;color:#191C1B;display:flex;align-items:center;justify-content:center;font:15px/1.5 -apple-system,"Segoe UI","Helvetica Neue",Arial,sans-serif}
 @media (prefers-color-scheme:dark){body{background:#191D1B;color:#E7EAE6}}
 main{text-align:center;max-width:620px;padding:0 30px}
 b.m{display:flex;align-items:center;justify-content:center;width:64px;height:64px;border-radius:14px;background:#CC0033;color:#fff;margin:0 auto 18px;font-size:25px}
 h1{font-size:1.05rem;margin:0 0 6px;font-weight:600}
 p{margin:0 0 10px;opacity:.75;font-size:.9rem;white-space:pre-line;overflow-wrap:anywhere}
 .bar{margin:20px auto 0;width:190px;height:3px;border-radius:2px;background:rgba(128,128,128,.25);overflow:hidden}
 .bar i{display:block;width:40%;height:100%;background:#CC0033;animation:go 1.1s ease-in-out infinite}
 @keyframes go{0%{transform:translateX(-100%)}100%{transform:translateX(250%)}}
</style></head><body><main><b class="m">RA</b>"""
SPLASH = _PAGE + '<h1>Starting RAAT-Pack 4</h1><div class="bar"><i></i></div></main></body></html>'


def _failed_html(problem: str, log: Optional[Path]) -> str:
    return (_PAGE + f"<h1>RAAT-Pack 4 could not start</h1><p>{html.escape(problem)}</p><p>Close this window and open RAAT-Pack 4 again. If this keeps "
            f"happening, send the log to whoever looks after the program.</p><p>{html.escape(_where(log))}</p></main></body></html>")


def _only_internet_explorer() -> bool:
    """Without Edge WebView2, the window library shows pages with Internet Explorer. Our screens would stay empty there."""
    return sys.platform.startswith("win") and importlib.import_module("webview.platforms.winforms").renderer != "edgechromium"


def _room() -> Optional[Tuple[int, int, int, int]]:
    """The free part of the main screen, without the taskbar or the Dock: its left, its top, how wide and how high. Measured as the window is, so before any enlarging
    that is set for the screen: on a laptop with 1920 x 1080 at 125%, a window of 1536 x 816 fills it. Nothing if the computer does not say."""
    try:
        if sys.platform.startswith("win"):
            import ctypes
            free, user = (ctypes.c_long * 4)(), ctypes.windll.user32
            user.SetProcessDPIAware()                    # the window library does it too, but later. Before it, Windows does not say the real size
            if not user.SystemParametersInfoW(0x30, 0, free, 0):          # SPI_GETWORKAREA
                return None
            enlarged = user.GetDpiForSystem() / 96
            return int(free[0] / enlarged), int(free[1] / enlarged), int((free[2] - free[0]) / enlarged), int((free[3] - free[1]) / enlarged)
        if sys.platform == "darwin":
            from AppKit import NSScreen
            free = NSScreen.mainScreen().visibleFrame().size
            return 0, 0, int(free.width), int(free.height) - 28       # there the title bar comes on top, and the window finds the middle by itself
    except Exception:
        LOG.warning("the size of the screen is not known\n%s", traceback.format_exc())
    return None


def _place(room: Optional[Tuple[int, int, int, int]], windows: bool) -> Dict[str, Any]:
    """The window as it opens. It never reaches beyond the screen, or behind the taskbar. On Windows it fills a screen that is too small for the usual size, as other
    programs do on a laptop, and the size here is what it gets when someone makes it smaller."""
    wide, high = USUAL
    if room is None:
        return {"width": wide, "height": high, "min_size": SMALLEST}
    left, top, most, highest = room
    fills = most < wide or highest < high
    if fills:
        wide, high = (int(most * .9), int(highest * .9)) if windows else (min(wide, most), min(high, highest))
    # In the middle. The window library asks Windows for that too late, and then Windows chooses a place that can reach behind the taskbar.
    middle = {"x": left + (most - wide) // 2, "y": top + (highest - high) // 2} if windows else {}
    return {**middle, "width": wide, "height": high, "min_size": (min(SMALLEST[0], wide), min(SMALLEST[1], high)), "maximized": fills and windows}


def _open_native_window(program: Program, log: Optional[Path]) -> bool:
    """Shows the window until it is closed. False if this computer cannot make one."""
    try:
        import webview
        if _only_internet_explorer():
            LOG.warning("no window (Edge WebView2 is not on this computer), so it opens in the browser")
            return False
    except Exception:
        LOG.warning("no window, so it opens in the browser\n%s", traceback.format_exc())
        return False

    def ready(window) -> None:
        problem = program.start()
        window.load_html(_failed_html(problem, log)) if problem else window.load_url(program.url)

    def closing() -> None:
        # Quitting from the Dock or the menu ends the process at once, so nothing after webview.start() would run.
        LOG.info("closing")
        program.stop()
        _release_instance()

    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
        window = webview.create_window(NAME, html=SPLASH, text_select=True, **_place(_room(), sys.platform.startswith("win")))
        window.events.closing += closing
        webview.start(ready, window)
        return True
    except Exception:
        LOG.warning("the window failed, so it opens in the browser\n%s", traceback.format_exc())
        return False


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="RAATPack4", description=f"{NAME}, version {__version__}")
    parser.add_argument("--port", type=int, default=0, help="use this port, and not a free one")
    parser.add_argument("--no-window", action="store_true", help="only start the server, and print its address")
    parser.add_argument("--new-instance", action="store_true", help="start even if it is already open")
    parser.add_argument("--debug", action="store_true", help="write more in the log")
    args = parser.parse_args(argv)

    _ensure_streams()
    log = _setup_logging(args.debug)
    LOG.info("%s is starting (packaged: %s, Python %s)", NAME, getattr(sys, "frozen", False), sys.version.split()[0])

    open_already = None if args.new_instance else _existing_instance()
    if open_already:
        LOG.info("already open at %s", open_already)
        print(open_already, flush=True) if args.no_window else webbrowser.open(open_already)
        return 0
    try:
        program = Program(args.port, args.debug)
    except OSError:
        _fatal(f"Port {args.port} is used by another program.", log)
        return 1
    _claim_instance(program.port)
    try:
        if not args.no_window and _open_native_window(program, log):
            return 0
        # Not with a window: Python would only hear the signal after the window closes, so the program would seem to ignore it.
        _install_signal_handlers()
        problem = program.start()
        if problem:
            _fatal(problem, log)
            return 1
        print(program.url, flush=True) if args.no_window else webbrowser.open(program.url)
        _serve_until_interrupted(program.thread)
        return 0
    finally:
        program.stop()
        _release_instance()
        LOG.info("stopped")


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        LOG.error("stopped unexpectedly\n%s", traceback.format_exc())
        _fatal(f"{NAME} stopped unexpectedly.", _log_path())
        code = 1
    sys.exit(code)
