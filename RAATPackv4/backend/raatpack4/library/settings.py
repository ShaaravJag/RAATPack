"""The settings of this copy of RAAT-Pack: version 3's, the limits for notes, and the lab's usual test conditions (SPEC 5.3, 5.5, A-7).

A limit only decides when something is pointed out. No setting ever changes a saved result.
"""
from __future__ import annotations

import json
import math
import threading
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

from ..added.air_voids import ALLOWANCE_PCT
from . import catalog, conditions, files
from .errors import LibraryError

DEFAULTS: Dict[str, Any] = {
    "institution": "Rutgers Asphalt Pavement Laboratory", "export_format": "xlsx", "theme": "system",      # as in version 3
    "cov_pct": 15.0,                        # scatter above this is pointed out (version 3's limit)
    "cov_by_test": {},                      # another limit for some of the tests
    "air_voids_apart_pct": 0.5,             # percentage points from the average of the group
    "weights_allowance_pct": ALLOWANCE_PCT, # percentage points between a pasted air void and what the weights give
    "usual": {},                            # for each test, the conditions and sizes that are filled in when files are loaded
}
CHOICES = {"export_format": ("xlsx", "pdf", "csv"), "theme": ("system", "light", "dark")}
LIMITS = {"cov_pct": "The COV limit", "air_voids_apart_pct": "The air void limit", "weights_allowance_pct": "The allowance for pasted air voids"}
PICTURES: Dict[str, Tuple[bytes, str]] = {"png": (b"\x89PNG\r\n\x1a\n", "image/png"), "jpg": (b"\xff\xd8\xff", "image/jpeg")}
LARGEST_LOGO = 5_000_000
IN_USE = "Nothing was changed, because another program is using the settings file. Try again in a moment."
_one_at_a_time = threading.Lock()           # so two windows saving at the same moment never undo each other


def read(folder: Path) -> Dict[str, Any]:
    """Every setting. One that is missing, or that someone broke by hand in the file, has its starting value."""
    try:
        return _read(folder)
    except OSError:
        return dict(DEFAULTS)


def _read(folder: Path) -> Dict[str, Any]:
    """An OSError if the file is there but cannot be read now. That is not the same as having no settings: saving would then lose them all."""
    try:
        saved = json.loads(files.patiently(lambda: (folder / "settings.json").read_text(encoding="utf-8")))
    except (FileNotFoundError, ValueError):
        saved = {}
    out = dict(DEFAULTS)
    for key, value in (saved.items() if isinstance(saved, dict) else ()):
        try:
            out.update(_checked({key: value}))
        except (LibraryError, TypeError, AttributeError, ValueError):
            pass
    return out


def change(folder: Path, values: Mapping[str, Any]) -> Dict[str, Any]:
    """Change only what is given. For `cov_by_test` and `usual` that is each test given, and the other tests stay as they are."""
    with _one_at_a_time:
        new = _checked(values)
        try:
            now = _read(folder)
        except OSError:
            raise LibraryError(IN_USE) from None
        for key in ("cov_by_test", "usual"):
            if key in new:
                new[key] = {test: v for test, v in {**now[key], **new[key]}.items() if v}
        after = {**now, **new}
        _write(folder / "settings.json", json.dumps(after, indent=2, ensure_ascii=False).encode("utf-8"))
        return after


def _checked(values: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in values.items():
        if key == "institution":
            out[key] = " ".join(str(value or "").split())
        elif key in CHOICES:
            if value not in CHOICES[key]:
                raise LibraryError(f"Choose one of these: {', '.join(CHOICES[key])}.")
            out[key] = value
        elif key in LIMITS:
            out[key] = _limit(LIMITS[key], value)
        elif key == "cov_by_test":
            out[key] = {test: None if v is None else _limit(f"The COV limit for {catalog.get(test).name}", v) for test, v in value.items()}
        elif key == "usual":
            out[key] = {test: _usual(test, v or {}) for test, v in value.items()}
        else:
            raise LibraryError("There is no such setting.")
    return out


def _limit(name: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not (math.isfinite(value) and 0 < value <= 100):
        raise LibraryError(f"{name} should be a number above 0, and not more than 100.")
    return float(value)


def _usual(test: str, values: Mapping[str, Optional[float]]) -> Dict[str, float]:
    sizes = {f.key: f.label for f in catalog.dimensions(test)}
    try:
        out = conditions.checked(test, {k: v for k, v in values.items() if k not in sizes})
    except LibraryError as e:
        raise LibraryError(f"{catalog.get(test).name}: {e}") from None
    for key, label in sizes.items():
        value = values.get(key)
        if value is not None:
            if not (math.isfinite(value) and value > 0):
                raise LibraryError(f"{catalog.get(test).name}: {label} should be a number above zero.")
            out[key] = value
    return out


# ---- the logo ----

def logo(folder: Path) -> Optional[Tuple[Path, str]]:
    """The logo for reports and what kind of picture it is, or None."""
    return next(((folder / f"logo.{end}", kind) for end, (_, kind) in PICTURES.items() if (folder / f"logo.{end}").exists()), None)


def set_logo(folder: Path, data: Optional[bytes]) -> None:
    """Keep a picture as the logo, or take it away with None. The first bytes say what it really is, whatever its name."""
    end = None
    if data is not None:
        end = next((e for e, (start, _) in PICTURES.items() if data.startswith(start)), None)
        if end is None:
            raise LibraryError("The logo should be a PNG or JPG picture.")
        if len(data) > LARGEST_LOGO:
            raise LibraryError("The logo should be smaller than 5 MB.")
    with _one_at_a_time:
        if end:
            _write(folder / f"logo.{end}", data)
        for other in PICTURES:
            if other != end:
                (folder / f"logo.{other}").unlink(missing_ok=True)


def _write(path: Path, data: bytes) -> None:
    try:
        files.write_whole(path, data)
    except PermissionError:
        raise LibraryError(IN_USE) from None
