"""Where version 4 keeps its data on this computer. Version 3 uses a different folder, so neither can touch the other's."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def data_folder() -> Path:
    """RAATPACK4_DATA_DIR if it is set, otherwise the usual place for this kind of computer."""
    if os.environ.get("RAATPACK4_DATA_DIR"):
        return Path(os.environ["RAATPACK4_DATA_DIR"])
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "RAATPack4"


TEMPLATES = Path(__file__).resolve().parents[1] / "data" / "templates"
SCREENS = Path(__file__).resolve().parents[2] / "frontend" / "dist"
