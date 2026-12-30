"""Process entrypoint for `WorldModelAPIServer` -- either `python -m api
--db <theatre>.sqlite --theatre <name>` (single-theatre mode) or
`python -m api --world-model-dir <dir>` (multi-theatre mode): every
request's own `theatre` query param then picks
`<dir>/<theatre.lower()>-full.sqlite`, opened lazily and read-only
(`api.server`'s own module docstring has the two guards this applies).

`--theatre` is a required, hand-typed flag in single-theatre mode rather
than something read back from the store: the store itself does not
self-report which theatre it was built for as a queryable string the same
way `--theatre` needs to match for `describe_position`'s coordinate
transform, so this stays explicit (the same risk exists in
`describe_position`'s own signature). Multi-theatre mode needs no such flag -- the name, region and projection
checks inside `WorldModelAPIServer`/`_TheatreConnectionCache` are what each
request's own `theatre` is checked against. An unregistered terrain's store
must carry its fitted projection (WM-M17) in either mode.
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
from pathlib import Path

from api.server import DEFAULT_HOST, DEFAULT_PORT, WorldModelAPIServer
from store.schema import open_store_read_only
from store.theatre import register_store_projection


def main() -> None:
    parser = argparse.ArgumentParser(description="World-model read-only HTTP API")
    parser.add_argument(
        "--db", type=Path, default=None, help="path to the theatre's .sqlite store"
    )
    parser.add_argument(
        "--theatre",
        default=None,
        help="theatre name this store was built for (e.g. 'Syria')",
    )
    parser.add_argument(
        "--world-model-dir",
        type=Path,
        default=None,
        help=(
            "multi-theatre mode: directory holding <theatre>-full.sqlite "
            "per theatre, resolved per request from its own 'theatre' "
            "query param. Mutually exclusive with --db/--theatre."
        ),
    )
    parser.add_argument(
        "--probe-db", type=Path, default=None, help="optional probe-store .sqlite path"
    )
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)

    single_theatre_given = args.db is not None or args.theatre is not None
    if single_theatre_given and args.world_model_dir is not None:
        parser.error("give --db/--theatre or --world-model-dir, never both")
    if not single_theatre_given and args.world_model_dir is None:
        parser.error("give --db and --theatre, or --world-model-dir")
    if single_theatre_given and (args.db is None or args.theatre is None):
        parser.error("--db and --theatre must be given together")

    if args.world_model_dir is not None:
        server = WorldModelAPIServer(
            world_model_dir=args.world_model_dir,
            host=args.host,
            port=args.port,
            probe_db_path=args.probe_db,
        )
        server.open()
        try:
            server.serve_forever()
        finally:
            server.close()
        return

    # `check_same_thread=False`: see `api.server`'s module docstring --
    # `WorldModelAPIServer` uses a single-threaded `HTTPServer`, but a
    # caller may still run `serve_forever()` on a thread other than the
    # one that opened this connection (as `world-model/tests/test_api.py`
    # does).
    # Read-only and version-checked, so a mistyped `--db` fails instead of
    # creating an empty store read-write and starting cleanly.
    try:
        conn = open_store_read_only(args.db, check_same_thread=False)
    except (sqlite3.Error, ValueError) as exc:
        parser.error(f"cannot open world-model store {args.db}: {exc}")
    try:
        convertible = register_store_projection(conn, args.theatre)
    except ValueError as exc:
        parser.error(f"world-model store {args.db} has an unusable projection: {exc}")
    if not convertible:
        parser.error(f"theatre {args.theatre!r} has no projection in {args.db}")
    server = WorldModelAPIServer(
        conn,
        args.theatre,
        host=args.host,
        port=args.port,
        probe_db_path=args.probe_db,
    )
    server.open()
    try:
        server.serve_forever()
    finally:
        server.close()
        conn.close()


if __name__ == "__main__":
    main()
