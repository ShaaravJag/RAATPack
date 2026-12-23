"""Shared test setup. Version 3 is imported beside version 4 so the two can be compared."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.v3_beside_v4 import V3_BACKEND, V4_BACKEND  # noqa: E402,F401  (must come before raatpack)

import pytest  # noqa: E402

from raatpack.config import samples as v3_samples  # noqa: E402
from raatpack4.engine.io.templates import TemplateLibrary  # noqa: E402


@pytest.fixture(scope="session")
def templates(tmp_path_factory):
    return TemplateLibrary(V4_BACKEND / "data" / "templates", tmp_path_factory.mktemp("templates"))


@pytest.fixture(scope="session")
def sample(templates):
    """sample("scb", 0) -> the arguments that run the first SCB sample file."""
    def pick(test, index=0):
        s = v3_samples.get(test)
        f = s.specimens()[index]
        return dict(test=test, path=s.file_path(f), inputs=dict(s.dimensions),
                    template=templates.get(s.template) if s.template else None)
    return pick
