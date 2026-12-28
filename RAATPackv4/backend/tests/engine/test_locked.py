"""The calculation files are locked (SPEC C-4).

If this fails, a calculation file is not the one that was approved. Undo the change, or write it up
in docs/calculation-decisions.md, have it approved, and run `python -m scripts.lock_engine <ID>`.
"""
import shutil

import pytest

from scripts import lock_engine


def test_every_calculation_file_is_the_approved_one():
    assert lock_engine.changes() == []


@pytest.fixture
def copy_of_backend(tmp_path):
    for p in lock_engine.locked_files():
        to = tmp_path / p.relative_to(lock_engine.BACKEND)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, to)
    assert lock_engine.changes(tmp_path) == []
    return tmp_path


@pytest.mark.parametrize("name", [p.relative_to(lock_engine.BACKEND).as_posix() for p in lock_engine.locked_files()])
def test_changing_one_character_is_noticed_and_named(copy_of_backend, name):
    p = copy_of_backend / name
    data = bytearray(p.read_bytes())
    if data:
        data[len(data) // 2] ^= 1
    else:
        data = b"#"             # an empty __init__.py
    p.write_bytes(bytes(data))
    assert lock_engine.changes(copy_of_backend) == [f"{name} was changed"]


def test_added_and_removed_files_are_noticed(copy_of_backend):
    engine = copy_of_backend / "raatpack4" / "engine"
    (engine / "equations" / "extra.py").write_text("x = 1\n")
    (engine / "equations" / "apa.py").unlink()
    assert lock_engine.changes(copy_of_backend) == ["raatpack4/engine/equations/apa.py is missing",
                                                    "raatpack4/engine/equations/extra.py is new"]


def test_locking_needs_a_written_decision(capsys):
    before = lock_engine.FINGERPRINTS.read_bytes()
    assert lock_engine.main(["F-999"]) == 1
    assert "Write it up first" in capsys.readouterr().out
    assert lock_engine.FINGERPRINTS.read_bytes() == before
