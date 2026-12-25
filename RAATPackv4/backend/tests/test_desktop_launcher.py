"""The program as people open it: its own window, without a console (plan tasks 51 and 52).

Without a console a failure is invisible: the icon bounces once and nothing happens. Version 3's launcher tests are all here, for version
4's launcher. The packaged program itself is tried by build/check_app.py.
"""
import http.server
import json
import logging
import os
import runpy
import socketserver
import subprocess
import sys
import threading
import time
import types
import urllib.request
from pathlib import Path

import pytest

from raatpack4 import __version__, config, desktop
from raatpack4.library.store import Library


LIST_FONTS = desktop._list_fonts


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    """Every test has its own data folder, and leaves the logging and the signals as they were."""
    monkeypatch.setenv("RAATPACK4_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(desktop, "_install_signal_handlers", lambda: None)
    monkeypatch.setattr(desktop, "_list_fonts", lambda: None)
    monkeypatch.setattr(desktop, "_show", lambda text: pytest.fail(f"a message nobody expected: {text}"))
    monkeypatch.setenv("MPLCONFIGDIR", os.environ.get("MPLCONFIGDIR", str(tmp_path / "matplotlib")))
    root = logging.getLogger()
    before = root.handlers[:], root.level
    desktop._STOP.clear()
    yield tmp_path / "data"
    desktop._STOP.clear()
    for handler in set(root.handlers) - set(before[0]):
        handler.close()
    root.handlers[:], root.level = before


@pytest.fixture
def no_folder(monkeypatch, tmp_path):
    """A data folder that cannot be made, on any computer: a file is in its place."""
    (tmp_path / "file").write_text("in the way")
    monkeypatch.setenv("RAATPACK4_DATA_DIR", str(tmp_path / "file" / "data"))


@pytest.fixture
def shown(monkeypatch):
    said = []
    monkeypatch.setattr(desktop, "_show", said.append)
    return said


# ---- the log must never be what stops the program ----

def test_the_log_goes_elsewhere_when_the_data_folder_cannot_be_written(no_folder):
    p = desktop._log_path()
    assert p.parent.is_dir() and os.access(p.parent, os.W_OK) and "RAATPack4" in str(p)


def test_the_log_is_in_version_4s_own_folder(folder):
    assert desktop._log_path() == folder / "logs" / "raatpack4.log"


def test_logging_survives_having_nowhere_to_write(monkeypatch):
    monkeypatch.setattr(desktop, "_log_path", lambda: None)
    assert desktop._setup_logging(False) is None
    desktop.LOG.info("still works")


def test_a_program_without_a_console_can_still_write_to_it(monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    desktop._ensure_streams()
    print("nobody sees this")
    print("or this", file=sys.stderr)


# ---- a failure is always shown ----

def test_a_failure_is_shown_with_the_place_of_the_log(shown):
    desktop._fatal("something broke", Path("x.log"))
    desktop._fatal("something broke", None)
    assert "something broke" in shown[0] and "x.log" in shown[0] and "No log could be written" in shown[1]


def test_showing_a_failure_never_fails_itself(monkeypatch):
    """In a packaged program sys.stderr is None, so even the last resort can go wrong."""
    def broken(text):
        raise OSError
    monkeypatch.setattr(desktop, "_show", broken)
    monkeypatch.setattr(sys, "stderr", None)
    desktop._fatal("something broke", None)


@pytest.mark.skipif(sys.platform != "darwin", reason="the message on a Mac")
def test_quotes_in_a_message_do_not_break_the_one_on_a_mac(monkeypatch):
    monkeypatch.undo()
    asked = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: asked.append(a[0]))
    desktop._show('he said "no" \\ and left')
    assert asked[0][0] == "osascript" and asked[0][-1].count("display dialog") == 1 and '\\"no\\"' in asked[0][-1]


# ---- one copy at a time ----

def remembered(folder, **record):
    folder.mkdir(exist_ok=True)
    (folder / "running.json").write_text(json.dumps({"pid": os.getpid() + 1, **record}))
    return folder / "running.json"


@pytest.fixture
def answering():
    """A program that answers every request with the given words."""
    servers = []

    def start(words):
        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(words)

            def log_message(self, *args):
                pass
        servers.append(socketserver.ThreadingTCPServer(("127.0.0.1", 0), Answer))
        threading.Thread(target=servers[-1].serve_forever, daemon=True).start()
        return servers[-1].server_address[1]
    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def test_nothing_is_running_when_nothing_was_remembered():
    assert desktop._existing_instance() is None


def test_a_copy_that_is_open_is_found(folder, answering):
    port = answering(json.dumps({"ok": True, "app": "RAAT-Pack 4"}).encode())
    lock = remembered(folder, port=port)
    assert desktop._existing_instance() == f"http://127.0.0.1:{port}/" and lock.exists()


def test_a_copy_that_is_still_starting_is_found(folder):
    """It has its port from the first moment, but does not answer yet. Someone who clicks twice gets one program."""
    with desktop._listen(0) as busy:
        port = busy.getsockname()[1]
        lock = remembered(folder, port=port)
        assert desktop._existing_instance() == f"http://127.0.0.1:{port}/" and lock.exists()


@pytest.mark.parametrize("words", [b'{"ok": true, "version": "3.0.0"}', b"<html>something else</html>", b"[1]"])
def test_another_program_on_the_remembered_port_is_not_taken_for_this_one(folder, answering, words):
    """After a crash or a restart of the computer, the port can belong to anything, also to version 3."""
    lock = remembered(folder, port=answering(words))
    assert desktop._existing_instance() is None and not lock.exists()


def test_what_a_crash_left_behind_is_ignored_and_cleaned_up(folder):
    with desktop._listen(0) as s:
        dead = s.getsockname()[1]
    lock = remembered(folder, port=dead)
    assert desktop._existing_instance() is None and not lock.exists()


@pytest.mark.parametrize("text", ["this is not json", "[1, 2]", '{"pid": 1}', ""])
def test_a_damaged_note_does_not_stop_a_start(folder, text):
    folder.mkdir()
    (folder / "running.json").write_text(text)
    assert desktop._existing_instance() is None


def test_its_own_note_is_not_mistaken_for_another_copy(folder):
    remembered(folder, pid=os.getpid(), port=1)
    assert desktop._existing_instance() is None


def test_a_copy_is_remembered_and_forgotten(folder):
    desktop._claim_instance(4321)
    note = json.loads((folder / "running.json").read_text())
    assert (note["port"], note["pid"]) == (4321, os.getpid())
    desktop._release_instance()
    assert not (folder / "running.json").exists()


def test_the_note_of_another_copy_is_left_alone(folder):
    lock = remembered(folder, port=1234)
    desktop._release_instance()
    assert lock.exists()


# ---- stopping ----

def test_it_stops_when_it_is_told_to():
    alive = threading.Event()
    t = threading.Thread(target=lambda: alive.wait(10), daemon=True)
    t.start()
    done = threading.Event()
    threading.Thread(target=lambda: (desktop._serve_until_interrupted(t), done.set()), daemon=True).start()
    desktop._STOP.set()
    assert done.wait(5)
    alive.set()


def test_it_stops_when_the_server_has_stopped():
    t = threading.Thread(target=lambda: None, daemon=True)
    t.start()
    t.join()
    desktop._serve_until_interrupted(t)


# ---- the first thing people see ----

def test_the_first_page_needs_nothing_from_the_server():
    assert "<html" in desktop.SPLASH and "RAAT-Pack 4" in desktop.SPLASH
    assert not any(part in desktop.SPLASH for part in ("http://", "https://", "/api/", "/assets/"))


def test_the_page_for_a_failure_says_what_and_where_the_log_is():
    page = desktop._failed_html("Saved by <a newer> one.", Path("logs") / "raatpack4.log")
    assert "could not start" in page and "Saved by &lt;a newer&gt; one." in page and "raatpack4.log" in page
    assert "No log could be written" in desktop._failed_html("x", None)


# ---- matplotlib's list of fonts takes seconds to make, so it is kept ----

def test_the_packaged_program_keeps_its_list_of_fonts(monkeypatch, folder):
    """PyInstaller points MPLCONFIGDIR at a new folder each time and throws it away at the end."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("MPLCONFIGDIR", "thrown away")
    desktop._pin_matplotlib_cache()
    assert os.environ["MPLCONFIGDIR"] == str(folder / "cache" / "matplotlib") and (folder / "cache" / "matplotlib").is_dir()


def test_the_list_is_made_early_and_nobody_waits_for_it(monkeypatch):
    begun, enough = threading.Event(), threading.Event()
    monkeypatch.setattr(desktop, "_list_fonts", lambda: (begun.set(), enough.wait(30)))
    program = desktop.Program(0, debug=False)
    try:
        assert program.start() == "" and begun.wait(5) and not enough.is_set()
        assert desktop._answers(program.port) is True
    finally:
        enough.set()
        program.stop()


def test_a_list_that_cannot_be_made_stops_nothing(monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "matplotlib.font_manager", None)
    LIST_FONTS()
    assert "the list of fonts could not be made" in caplog.text


def test_a_folder_that_was_chosen_on_purpose_is_used(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setenv("MPLCONFIGDIR", "chosen by hand")
    desktop._pin_matplotlib_cache()
    assert os.environ["MPLCONFIGDIR"] == "chosen by hand"


def test_without_a_choice_the_data_folder_is_used(monkeypatch, folder):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delenv("MPLCONFIGDIR")
    desktop._pin_matplotlib_cache()
    assert os.environ["MPLCONFIGDIR"] == str(folder / "cache" / "matplotlib")


# ---- the whole start ----

class Window:
    """Stands in for the window: it opens, waits for the page of the program, and is closed."""

    def __init__(self):
        self.events = types.SimpleNamespace(closing=self)
        self.options, self.pages, self.close = {}, [], []

    def __iadd__(self, what):
        self.close.append(what)
        return self

    def load_url(self, url):
        with urllib.request.urlopen(url + "api/health", timeout=5) as answer:
            self.pages.append(json.load(answer))

    def load_html(self, html):
        self.pages.append(html)


@pytest.fixture
def window(monkeypatch):
    w = Window()

    def create_window(title, **options):
        w.options = {"title": title, **options}
        return w

    def start(ready, *args):
        ready(*args)
        [close() for close in w.close]
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(settings={"ALLOW_DOWNLOADS": False}, create_window=create_window, start=start))
    monkeypatch.setitem(sys.modules, "webview.platforms.winforms", types.SimpleNamespace(renderer="edgechromium"))
    return w


def test_the_window_opens_the_program_and_tidies_up_after_it(window, folder):
    assert desktop.main([]) == 0
    assert window.pages == [{"ok": True, "app": "RAAT-Pack 4", "version": __version__}]
    assert (folder / "mixes.db").exists() and not (folder / "running.json").exists()
    assert not [t for t in threading.enumerate() if t.name == "raatpack4-server"]


def test_a_window_does_not_ignore_being_told_to_stop(monkeypatch, window):
    """Python hears a signal only after the window has closed. Without a listener of its own, the computer simply ends the program."""
    monkeypatch.setattr(desktop, "_install_signal_handlers", lambda: pytest.fail("nobody would hear it"))
    assert desktop.main([]) == 0


def test_numbers_can_be_copied_and_reports_saved_from_the_window(window):
    """Both are off unless they are asked for."""
    desktop.main([])
    assert window.options["title"] == "RAAT-Pack 4" and window.options["html"] == desktop.SPLASH and window.options["text_select"] is True
    assert sys.modules["webview"].settings["ALLOW_DOWNLOADS"] is True


# What is left of a screen above a taskbar of 48, after the enlarging that Windows is set to.
SCREENS = {"1366 x 768": (1366, 720), "1920 x 1080 at 125%": (1536, 816), "1920 x 1080 at 150%": (1280, 672), "1024 x 768": (1024, 720), "2880 x 1800 at 200%": (1440, 852),
           "1920 x 1080": (1920, 1032), "just enough": (1440, 920)}


@pytest.mark.parametrize("windows", [True, False], ids=["Windows", "Mac"])
@pytest.mark.parametrize("room", SCREENS.values(), ids=SCREENS)
def test_the_window_never_reaches_beyond_the_screen(room, windows):
    size = desktop._place((0, 0, *room), windows)
    assert all(least <= opens <= free for least, opens, free in zip(size["min_size"], (size["width"], size["height"]), room))
    enough = room[0] >= 1440 and room[1] >= 920
    assert ((size["width"], size["height"]) == (1440, 920)) is enough
    assert size["maximized"] is (windows and not enough)               # a Mac has no such thing, there it is only made smaller


def test_a_screen_that_is_not_known_does_not_stop_the_window(monkeypatch, window):
    monkeypatch.setattr(desktop, "_room", lambda: None)
    desktop.main([])
    assert (window.options["width"], window.options["height"]) == (1440, 920) and len(window.pages) == 1
    assert not {"x", "y", "maximized"} & window.options.keys()


@pytest.mark.parametrize("room", [(0, 0, 1920, 1032), (0, 0, 1366, 720), (62, 0, 1858, 1080), (0, 48, 1536, 816), (0, 0, 1440, 920)],
                         ids=["a taskbar below", "a small screen", "a taskbar at the left", "a taskbar above", "just enough"])
def test_the_window_is_in_the_middle_of_what_is_free(room):
    """Windows once put it 130 from the top of a screen of 1920 x 1080, and then its last lines were behind the taskbar."""
    left, top, most, highest = room
    at = desktop._place(room, True)
    before, after = (at["x"] - left, at["y"] - top), (left + most - at["x"] - at["width"], top + highest - at["y"] - at["height"])
    assert all(0 <= b <= a <= b + 1 for b, a in zip(before, after))
    assert not {"x", "y"} & desktop._place(room, False).keys(), "a Mac finds the middle by itself"


def test_a_window_that_cannot_ask_for_the_screen_still_opens(monkeypatch):
    monkeypatch.setitem(sys.modules, "AppKit", None)
    monkeypatch.setattr(sys, "platform", "darwin")
    assert desktop._room() is None


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="asks Windows")
def test_windows_says_how_much_room_there_is():
    left, top, wide, high = desktop._room()
    assert 0 <= left < 1000 and 0 <= top < 1000 and 640 <= wide <= 16000 and 400 <= high <= 16000


def test_mixes_of_a_newer_version_are_left_alone_and_the_window_says_why(window, folder):
    library = Library(folder)
    with library.save() as db:
        db.execute("PRAGMA user_version = 99")
    before = (folder / "mixes.db").read_bytes()
    desktop.main([])
    assert len(window.pages) == 1 and "saved by a newer RAAT-Pack 4" in window.pages[0]
    assert (folder / "mixes.db").read_bytes() == before


def test_a_data_folder_that_cannot_be_written_is_said_in_the_window(window, no_folder):
    desktop.main([])
    assert len(window.pages) == 1 and "cannot write to its data folder" in window.pages[0]


def test_without_a_window_it_opens_in_the_browser(monkeypatch, folder):
    monkeypatch.setitem(sys.modules, "webview", None)                  # not there, or broken
    opened, listening = [], []
    monkeypatch.setattr(desktop, "_install_signal_handlers", lambda: listening.append(True))

    def visit(url):
        with urllib.request.urlopen(url + "api/health", timeout=5) as answer:
            opened.append(json.load(answer)["app"])
        desktop._STOP.set()
    monkeypatch.setattr(desktop.webbrowser, "open", visit)
    assert desktop.main([]) == 0 and opened == ["RAAT-Pack 4"] and listening == [True]


@pytest.mark.parametrize("library", [types.SimpleNamespace(renderer="mshtml"), None], ids=["only Internet Explorer", "nothing"])
def test_windows_without_edge_does_not_get_an_empty_window(monkeypatch, window, library):
    monkeypatch.setitem(sys.modules, "webview.platforms.winforms", library)
    monkeypatch.setattr(sys, "platform", "win32")
    assert desktop._open_native_window(None, None) is False and not window.options


def test_without_a_window_a_failure_is_a_message(monkeypatch, no_folder, shown):
    assert desktop.main(["--no-window"]) == 1
    assert len(shown) == 1 and "cannot write to its data folder" in shown[0]


def test_a_port_that_is_taken_is_said(shown):
    with desktop._listen(0) as taken:
        port = taken.getsockname()[1]
        assert desktop.main(["--no-window", "--port", str(port)]) == 1
    assert f"Port {port}" in shown[0]


def test_a_second_copy_shows_the_first_one(monkeypatch, folder, answering, capsys):
    port = answering(json.dumps({"app": "RAAT-Pack 4"}).encode())
    remembered(folder, port=port)
    opened = []
    monkeypatch.setattr(desktop.webbrowser, "open", opened.append)
    assert desktop.main([]) == 0 and opened == [f"http://127.0.0.1:{port}/"]
    assert desktop.main(["--no-window"]) == 0 and capsys.readouterr().out.strip() == opened[0]
    assert not (folder / "mixes.db").exists()


def test_a_save_that_is_under_way_is_finished_before_it_closes(monkeypatch):
    """The window can be closed at any moment."""
    from raatpack4.api.app import app
    begun, finished = threading.Event(), []

    @app.get("/slow-save-for-a-test")
    def slow():
        begun.set()
        time.sleep(0.6)
        finished.append(True)
        return {}
    app.router.routes.insert(0, app.router.routes.pop())
    try:
        program = desktop.Program(0, debug=False)
        assert program.start() == "" == program.start()                # asked twice, started once
        asked = threading.Thread(target=lambda: urllib.request.urlopen(program.url + "slow-save-for-a-test", timeout=5).read())
        asked.start()
        assert begun.wait(5)
        program.stop()
        assert finished == [True]
        asked.join(5)
    finally:
        app.router.routes.pop(0)


# ---- where the packaged program finds its files ----

def test_the_packaged_program_has_its_files_beside_the_calculations(monkeypatch):
    backend = Path(config.__file__).resolve().parents[1]
    assert (config.SCREENS, config.EXAMPLES) == (backend.parent / "frontend" / "dist", backend.parent / "example-data")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    packed = runpy.run_path(config.__file__)
    assert (packed["SCREENS"], packed["EXAMPLES"]) == (backend / "frontend" / "dist", backend / "example-data")
    assert (packed["TEMPLATES"], packed["EXAMPLE_FILES"]) == (config.TEMPLATES, config.EXAMPLE_FILES)
