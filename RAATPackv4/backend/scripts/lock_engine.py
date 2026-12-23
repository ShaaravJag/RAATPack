"""Record the fingerprint of every calculation file after an approved change.

    python -m scripts.lock_engine F-1        (or several: F-2 F-6)

The change has to be written up in docs/calculation-decisions.md first, under the given ID.
tests/engine/test_locked.py fails whenever a file no longer matches its fingerprint.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Dict, List

BACKEND = Path(__file__).resolve().parents[1]
FINGERPRINTS = BACKEND / "raatpack4" / "engine" / "fingerprints.json"
DECISIONS = BACKEND.parent / "docs" / "calculation-decisions.md"


def locked_files(backend: Path = BACKEND) -> List[Path]:
    """The calculations, the templates that convert units, and the exact library versions."""
    return sorted([*(backend / "raatpack4" / "engine").rglob("*.py"),
                   *(p for p in (backend / "data" / "templates").glob("*.xlsx") if not p.name.startswith("~$")),
                   backend / "requirements.lock"])


def fingerprints(backend: Path = BACKEND) -> Dict[str, str]:
    return {p.relative_to(backend).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in locked_files(backend)}


def changes(backend: Path = BACKEND) -> List[str]:
    """What no longer matches the recorded fingerprints, one line per file."""
    recorded = json.loads(FINGERPRINTS.read_text(encoding="utf-8"))["files"]
    now = fingerprints(backend)
    return ([f"{f} was changed" for f in sorted(recorded.keys() & now.keys()) if recorded[f] != now[f]]
            + [f"{f} is missing" for f in sorted(recorded.keys() - now.keys())]
            + [f"{f} is new" for f in sorted(now.keys() - recorded.keys())])


def main(argv: List[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    log = DECISIONS.read_text(encoding="utf-8")
    for decision in argv:
        if not re.search(rf"^### {re.escape(decision)}$", log, re.M):
            print(f"There is no entry for {decision} in {DECISIONS.name}. Write it up first.")
            return 1
    decision = ", ".join(argv)
    changed = changes() if FINGERPRINTS.exists() else ["first lock"]
    FINGERPRINTS.write_text(json.dumps({"locked_for": decision, "files": fingerprints()}, indent=2) + "\n",
                            encoding="utf-8", newline="\n")
    print("\n".join(changed or ["Nothing had changed."]))
    print(f"Locked for {decision}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
