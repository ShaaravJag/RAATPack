"""Make version 3 importable next to version 4, so the two can be compared.

Version 3's data folder is pointed at a throwaway location first, so nothing here touches the data
of an installed copy. Import this before importing raatpack.
"""
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
V3_BACKEND = REPO / "RAATPackv3" / "backend"
V4_BACKEND = REPO / "RAATPackv4" / "backend"

os.environ["RAATPACK_DATA_DIR"] = tempfile.mkdtemp(prefix="raatpack-v3-")
sys.path.append(str(V3_BACKEND))     # last, because version 3 has a "scripts" folder too
