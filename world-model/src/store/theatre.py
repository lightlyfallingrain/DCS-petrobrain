"""A theatre's identity in a store: the name check every path-building
caller runs first, and the fitted projection an unregistered terrain's
store carries (WM-M17).

The projection lives in the store's `meta` table under `PROJECTION_KEY`
(JSON of `dcs_coords.projections.TmercParams`), written when the store is
created. Registered theatres' stores have none: `THEATRE_PROJECTIONS`
holds theirs, and `dcs_coords` never lets a store's override it.

The same table records, per DCS terrain file the gatherer stored
(`towns.lua`, `beacons.lua`), the `ETag` it stored, so a mission
start re-reads only a changed file.
"""

import json
import re
import sqlite3

from dcs_coords import has_projection, register_projection
from dcs_coords.projections import TmercParams, params_from_mapping, params_to_mapping

#: DCS terrain folder / mission theatre names: plain identifiers. Checked
#: before a theatre string from DCS or HTTP reaches a path or a sqlite URI.
THEATRE_NAME_RE = re.compile(r"[A-Za-z0-9_]{1,64}")

PROJECTION_KEY = "projection"


def is_theatre_name(theatre: object) -> bool:
    return isinstance(theatre, str) and THEATRE_NAME_RE.fullmatch(theatre) is not None


def projection_to_json(params: TmercParams) -> str:
    return json.dumps(params_to_mapping(params), sort_keys=True)


def projection_from_json(text: str) -> TmercParams:
    """`ValueError` unless `text` is a valid projection
    (`dcs_coords.projections.params_from_mapping`)."""
    loaded = json.loads(text)
    return params_from_mapping(loaded if isinstance(loaded, dict) else {})


def write_projection(conn: sqlite3.Connection, params: TmercParams) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
        (PROJECTION_KEY, projection_to_json(params)),
    )
    conn.commit()


def load_projection(conn: sqlite3.Connection) -> TmercParams | None:
    """The store's fitted projection; `None` when it has none.
    `ValueError` when the stored one is malformed."""
    row = conn.execute(
        "SELECT value FROM meta WHERE key = ?", (PROJECTION_KEY,)
    ).fetchone()
    return None if row is None else projection_from_json(str(row[0]))


def register_store_projection(conn: sqlite3.Connection, theatre: str) -> bool:
    """Make `theatre` convertible in this process from its store; whether
    it now is. A registered theatre is already; otherwise the store's
    fitted projection is registered. `ValueError` on a malformed one."""
    if not has_projection(theatre):
        params = load_projection(conn)
        if params is not None:
            register_projection(theatre, params)
    return has_projection(theatre)


def adopt_theatre_name(conn: sqlite3.Connection, theatre: str) -> bool:
    """Name the store's region `theatre` when it names the same terrain in
    another case (a store made from the terrain folder name, a mission
    naming it otherwise); True when renamed. The store path is the
    lower-case name, so both already share it."""
    row = conn.execute("SELECT name, theatre FROM region").fetchone()
    if row is None or row[1] == theatre or str(row[1]).casefold() != theatre.casefold():
        return False
    conn.execute("UPDATE region SET theatre = ? WHERE name = ?", (theatre, row[0]))
    conn.commit()
    return True


def _file_key(name: str) -> str:
    return f"dcs_file:{name}"


def file_version(conn: sqlite3.Connection, name: str) -> str | None:
    """The `ETag` of the DCS terrain file `name` whose contents the
    store holds; `None` when never stored, or stored without one."""
    row = conn.execute(
        "SELECT value FROM meta WHERE key = ?", (_file_key(name),)
    ).fetchone()
    return None if row is None or row[0] == "" else str(row[0])


def set_file_version(conn: sqlite3.Connection, name: str, version: str | None) -> None:
    """Record that the store holds DCS terrain file `name` as of `version`."""
    conn.execute(
        "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
        (_file_key(name), version or ""),
    )
    conn.commit()
