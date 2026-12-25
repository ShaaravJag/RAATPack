# -*- mode: python ; coding: utf-8 -*-
"""What goes into the program, for Windows and for the Mac. Used by build_windows.ps1 and build_mac.sh, which also make the screens and check
the result. One list for both, so a part cannot be forgotten on one of them.

The calculation files are kept as the readable files they are, and the program runs from them. PyInstaller would normally pack them away.
Then a recheck could not compare them with their approved fingerprints, and nobody could look at what calculated a report.
"""
import shutil
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

HERE = Path(SPECPATH).resolve()
BACKEND, SCREENS, EXAMPLES = HERE.parent / "backend", HERE / "build" / "screens", HERE.parent / "example-data"
VERSION = next(line.split('"')[1] for line in (BACKEND / "raatpack4" / "__init__.py").read_text(encoding="utf-8").splitlines() if line.startswith("__version__"))
NUMBER = VERSION.split(".dev")[0]                       # a Mac only accepts numbers
MAC, WINDOWS = sys.platform == "darwin", sys.platform == "win32"
WHO = "Rutgers Asphalt Pavement Laboratory"


def every(folder, into):
    """The files of a folder, without the hidden ones that Finder and Excel leave behind."""
    found = [(str(p), str(Path(into) / p.parent.relative_to(folder))) for p in sorted(folder.rglob("*")) if p.is_file() and not p.name.startswith((".", "~$"))]
    if not found:
        raise SystemExit(f"There is nothing in {folder}. Use build_mac.sh or build_windows.ps1, which make the screens first.")
    return found


def windows_details():
    """What Windows shows under Properties > Details, and as the name in the Task Manager."""
    from PyInstaller.utils.win32.versioninfo import FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo
    four = (*map(int, NUMBER.split(".")), 0)
    says = {"CompanyName": WHO, "FileDescription": "RAAT-Pack 4", "FileVersion": VERSION, "InternalName": "RAATPack4", "OriginalFilename": "RAATPack4.exe",
            "ProductName": "RAAT-Pack 4", "ProductVersion": VERSION}
    english = StringTable("040904B0", [StringStruct(name, text) for name, text in says.items()])
    return VSVersionInfo(ffi=FixedFileInfo(filevers=four, prodvers=four), kids=[StringFileInfo([english]), VarFileInfo([VarStruct("Translation", [0x0409, 1200])])])


a = Analysis(
    [str(BACKEND / "raatpack4" / "desktop.py")],
    pathex=[str(BACKEND)],
    datas=[*every(BACKEND / "data", "data"), *every(SCREENS, "frontend/dist"), *every(EXAMPLES, "example-data"),
           (str(BACKEND / "requirements.lock"), "."), (str(BACKEND / "raatpack4" / "engine" / "fingerprints.json"), "raatpack4/engine")],
    hiddenimports=[*collect_submodules("raatpack4"), *(["webview.platforms.cocoa"] if MAC else ["webview.platforms.winforms", "webview.platforms.edgechromium", "clr"])],
    module_collection_mode={"raatpack4.engine": "py"},
    excludes=["tkinter", "pytest", "_pytest", "IPython", "PyQt5", "PyQt6", "PySide2", "PySide6"],
)
exe = EXE(
    PYZ(a.pure), a.scripts,
    # Files are read as UTF-8 on every computer. Windows would otherwise use its own letters, and could read a machine file differently than a Mac.
    [("X utf8", None, "OPTION")],
    exclude_binaries=True, name="RAATPack4", console=False, upx=False,
    icon=None if MAC else str(HERE / "icon.ico"), version=windows_details() if WINDOWS else None,
)
files = COLLECT(exe, a.binaries, a.datas, upx=False, name="RAATPack4")

if MAC:
    app = BUNDLE(
        files,
        name="RAATPack4.app",
        icon=str(HERE / "icon.icns"),
        bundle_identifier="edu.rutgers.cait.raatpack4",      # version 3 is ...raatpack, so a Mac keeps them apart
        version=NUMBER,
        info_plist={
            "CFBundleName": "RAAT-Pack 4",
            "CFBundleDisplayName": "RAAT-Pack 4",
            "CFBundleShortVersionString": NUMBER,
            "CFBundleVersion": NUMBER,
            "NSHumanReadableCopyright": WHO,
            "LSMinimumSystemVersion": "14.0",                # what NumPy and SciPy need. build_mac.sh checks it.
            "LSApplicationCategoryType": "public.app-category.productivity",
            "NSHighResolutionCapable": True,
            "LSAppNapIsDisabled": True,                      # or a calculation takes several times longer while the window is behind another
            "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        },
    )
else:
    # Beside the program, not in its folder of parts, because Windows only looks there.
    for name in ("RAATPack4.exe.config", "READ ME FIRST.txt"):
        shutil.copy(HERE / "windows" / name, Path(DISTPATH) / "RAATPack4" / name)
