"""The library: one SQLite file on this computer that holds every mix.

Real mixes may be kept for years, so the layout below is never edited once people have saved with
it. A later change is added to the end of STEPS, and older libraries are brought up to date when
they are opened.
"""
from __future__ import annotations

import itertools
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from . import labels
from .errors import LibraryError, NotFound


def same_as(sample_type: str, number: str, tab: str) -> str:
    """What makes a sample unique within a mix: the lab uses a number again on another sheet."""
    return f"{labels.same(sample_type, number)}|{tab}"


STEPS = [
    """
    CREATE TABLE mix (
        id          TEXT PRIMARY KEY,
        name        TEXT NOT NULL,
        project     TEXT NOT NULL DEFAULT '',
        client      TEXT NOT NULL DEFAULT '',
        mix_type    TEXT NOT NULL DEFAULT '',
        binder      TEXT NOT NULL DEFAULT '',
        gmm         REAL,
        notes       TEXT NOT NULL DEFAULT '',
        created_at  TEXT NOT NULL,
        created_by  TEXT NOT NULL
    );

    -- What was done to a mix, by whom and when (SPEC A-3). Rows are only ever added.
    CREATE TABLE history (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        mix_id      TEXT NOT NULL REFERENCES mix(id) ON DELETE CASCADE,
        sample_id   TEXT,
        at          TEXT NOT NULL,
        person      TEXT NOT NULL,
        action      TEXT NOT NULL,
        field       TEXT,
        old         TEXT,
        new         TEXT
    );
    CREATE INDEX history_of_mix ON history(mix_id, id);

    -- Every pasted table, exactly as Excel gave it, so any saved number can be traced back.
    CREATE TABLE paste (
        id          TEXT PRIMARY KEY,
        mix_id      TEXT NOT NULL REFERENCES mix(id) ON DELETE CASCADE,
        text        TEXT NOT NULL,
        left_out    TEXT NOT NULL,          -- the rows the engineer chose to leave out
        at          TEXT NOT NULL,
        person      TEXT NOT NULL,
        program     TEXT NOT NULL
    );

    CREATE TABLE sample (
        id              TEXT PRIMARY KEY,
        mix_id          TEXT NOT NULL REFERENCES mix(id) ON DELETE CASCADE,
        position        INTEGER NOT NULL,
        kind            TEXT NOT NULL CHECK (kind IN ('compacted', 'cut')),
        type            TEXT NOT NULL,
        number          TEXT NOT NULL,
        same_as         TEXT NOT NULL,      -- type and number without spaces or capitals
        dry_g           REAL,
        in_water_g      REAL,
        surface_dry_g   REAL,
        water_temp_c    REAL,
        k               REAL,
        gmb             REAL,
        gmm             REAL,
        air_voids_pct   REAL,
        extra           TEXT NOT NULL DEFAULT '{}',
        cut_from        TEXT REFERENCES sample(id) ON DELETE SET NULL,
        paste_id        TEXT REFERENCES paste(id),
        paste_line      INTEGER,
        UNIQUE (mix_id, same_as)
    );
    """,
    # 2026-12-23: tabs. The only samples saved before this came from a 115 mm sheet, so that is where they go.
    """
    ALTER TABLE sample ADD COLUMN tab TEXT NOT NULL DEFAULT '115';
    UPDATE sample SET same_as = same_as || '|115';
    INSERT INTO history (mix_id, at, person, action, new)
        SELECT DISTINCT mix_id, strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'), 'RAAT-Pack 4', 'Put the earlier samples in a tab', '115 mm' FROM sample;
    """,
    # 2026-12-23: machine files and test results. These are new tables only, so nothing saved before is changed.
    """
    CREATE TABLE test_run (
        id          TEXT PRIMARY KEY,
        mix_id      TEXT NOT NULL REFERENCES mix(id) ON DELETE CASCADE,
        position    INTEGER NOT NULL,
        test        TEXT NOT NULL,
        file_name   TEXT NOT NULL,          -- as it was called when it was loaded
        file_sha256 TEXT NOT NULL,          -- its fingerprint, and its name in the folder of machine files
        at          TEXT NOT NULL,
        person      TEXT NOT NULL,
        removed_at  TEXT,                   -- a removed file is hidden, never deleted
        removed_by  TEXT
    );
    CREATE INDEX runs_of_mix ON test_run(mix_id, position);

    -- Every calculation, with everything needed to repeat it (SPEC A-1). The newest one of a run is its result.
    CREATE TABLE result (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id       TEXT NOT NULL REFERENCES test_run(id) ON DELETE CASCADE,
        at           TEXT NOT NULL,
        person       TEXT NOT NULL,
        changed      TEXT NOT NULL,         -- what is different from the result before it
        inputs       TEXT NOT NULL,         -- samples, air voids, dimensions, the whole template, picks and trim
        outcome      TEXT NOT NULL,         -- every value, at full precision
        error        TEXT NOT NULL,
        notes        TEXT NOT NULL,
        program      TEXT NOT NULL,
        calculations TEXT NOT NULL,         -- which locked calculations made it
        made_with    TEXT NOT NULL          -- the maths libraries and the kind of computer
    );
    CREATE INDEX results_of_run ON result(run_id, id);
    CREATE TRIGGER a_result_is_never_changed BEFORE UPDATE ON result
        BEGIN SELECT RAISE(ABORT, 'A saved result is never changed. A correction adds a new one.'); END;
    """,
    # 2026-12-23: results left out of the averages. This is a new table only, so nothing saved before is changed.
    """
    CREATE TABLE left_out (
        run_id      TEXT NOT NULL REFERENCES test_run(id) ON DELETE CASCADE,
        wheel       TEXT NOT NULL,          -- empty for a test with one result for each file
        reason      TEXT NOT NULL CHECK (trim(reason) <> ''),
        at          TEXT NOT NULL,
        person      TEXT NOT NULL,
        PRIMARY KEY (run_id, wheel)
    );
    """,
]

WAIT = 30                                   # seconds that one save waits for another
DETAILS = ("name", "project", "client", "mix_type", "binder", "gmm", "notes")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex


class Library:
    def __init__(self, folder: Path, layout: Optional[int] = None):
        """layout: an earlier layout, only for an older mix file. It is put into a library as it was, which is then brought up to date (mixfile.py)."""
        steps = STEPS[:layout]
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder
        self.file = folder / "mixes.db"
        with self._connect() as db:
            done = db.execute("PRAGMA user_version").fetchone()[0]
            if done > len(steps):
                raise LibraryError("These mixes were saved by a newer RAAT-Pack 4. Install the newer version to open them.")
            if 0 < done < len(steps):
                self._keep_a_copy(db, done)
            for number, step in enumerate(steps[done:], start=done + 1):
                db.executescript(f"BEGIN IMMEDIATE; {step} PRAGMA user_version = {number}; COMMIT;")

    def _keep_a_copy(self, db: sqlite3.Connection, layout: int) -> None:
        """Before an existing library is brought up to date, it is copied as it was. An earlier copy is never overwritten."""
        names = (f"mixes before update from layout {layout}{'' if n == 1 else f' ({n})'}.db" for n in itertools.count(1))
        to = next(p for p in map(self.file.with_name, names) if not p.exists())
        copy = sqlite3.connect(to)
        try:
            db.backup(copy)
        finally:
            copy.close()

    @contextmanager
    def open(self) -> Iterator[sqlite3.Connection]:
        """A connection for reading. It cannot write, so nothing is ever saved without waiting its turn in save()."""
        with self._connect() as db:
            db.execute("PRAGMA query_only = ON")
            yield db

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.file, timeout=WAIT)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    @contextmanager
    def save(self) -> Iterator[sqlite3.Connection]:
        """A connection whose changes are all saved together, or not at all if something fails.

        One save at a time, from the first thing it reads until it is done. Otherwise two saves at the same moment could both start from
        the same values, and the second would undo the first.
        """
        with self._connect() as db:
            try:
                db.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as e:
                if "locked" not in str(e):
                    raise
                raise LibraryError("Something else is still being saved. Wait a moment and try again.") from None
            yield db

    # ---- mixes ----

    def create_mix(self, person: str, details: Dict[str, Any], mix_id: str = "") -> Dict[str, Any]:
        """mix_id: only for the example mixes, which have the same one on every computer."""
        values = {**{k: "" for k in DETAILS}, "gmm": None, **_checked(details)}
        if not values["name"]:
            raise LibraryError("Give the mix a name.")
        mix_id, at = mix_id or new_id(), now()
        with self.save() as db:
            db.execute(f"INSERT INTO mix (id, {', '.join(DETAILS)}, created_at, created_by) VALUES (?{', ?' * 9})",
                       [mix_id, *(values[k] for k in DETAILS), at, person])
            record(db, mix_id, person, "Created the mix", at=at)
        return self.mix(mix_id)

    def mixes(self) -> List[Dict[str, Any]]:
        """Every mix, the most recently changed first."""
        with self.open() as db:
            return [dict(r) for r in db.execute(
                "SELECT mix.*, (SELECT COUNT(*) FROM sample WHERE mix_id = mix.id) AS samples, (SELECT at FROM history WHERE mix_id = mix.id ORDER BY id DESC LIMIT 1) AS changed_at "
                "FROM mix ORDER BY (SELECT MAX(id) FROM history WHERE mix_id = mix.id) DESC")]

    def mix(self, mix_id: str) -> Dict[str, Any]:
        with self.open() as db:
            return _mix(db, mix_id)

    def change_mix(self, mix_id: str, person: str, details: Dict[str, Any]) -> Dict[str, Any]:
        """Change some details. Each one that really changes is written in the history."""
        values = _checked(details)
        if values.get("name") == "":
            raise LibraryError("Give the mix a name.")
        with self.save() as db:
            before = _mix(db, mix_id)
            for field, value in values.items():
                if value != before[field]:
                    db.execute(f"UPDATE mix SET {field} = ? WHERE id = ?", [value, mix_id])
                    record(db, mix_id, person, "Changed a mix detail", field=field, old=before[field], new=value)
            return _mix(db, mix_id)

    def history(self, mix_id: str) -> List[Dict[str, Any]]:
        with self.open() as db:
            _mix(db, mix_id)
            return [dict(r) for r in db.execute("SELECT * FROM history WHERE mix_id = ? ORDER BY id", [mix_id])]


def record(db: sqlite3.Connection, mix_id: str, person: str, action: str, *, sample_id: Optional[str] = None,
           field: Optional[str] = None, old: Any = None, new: Any = None, at: Optional[str] = None) -> None:
    """Add a line to a mix's history, in the same step as the change itself."""
    if not person:
        raise LibraryError("Enter your name first, so the record shows who made the change.")
    text = [None if v is None else repr(v) if isinstance(v, float) else str(v) for v in (old, new)]
    db.execute("INSERT INTO history (mix_id, sample_id, at, person, action, field, old, new) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               [mix_id, sample_id, at or now(), person, action, field, *text])


def _mix(db: sqlite3.Connection, mix_id: str) -> Dict[str, Any]:
    row = db.execute("SELECT * FROM mix WHERE id = ?", [mix_id]).fetchone()
    if row is None:
        raise NotFound("This mix is not on this computer.")
    return dict(row)


def _checked(details: Dict[str, Any]) -> Dict[str, Any]:
    """The details as they will be stored. Column names come only from DETAILS."""
    out: Dict[str, Any] = {}
    for field in DETAILS:
        if field in details:
            value = details[field]
            out[field] = value if field == "gmm" else (value or "").strip()
    gmm = out.get("gmm")
    if gmm is not None and not 1 < gmm < 5:
        raise LibraryError("The maximum specific gravity (Gmm) should be a number such as 2.512.")
    return out
