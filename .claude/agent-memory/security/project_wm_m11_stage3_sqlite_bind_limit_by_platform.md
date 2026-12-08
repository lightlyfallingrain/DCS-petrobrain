---
name: project-wm-m11-stage3-sqlite-bind-limit-by-platform
description: SQLITE_LIMIT_VARIABLE_NUMBER research for this project's actual deployment targets (python.org Windows/macOS installer, Debian/Ubuntu WSL) -- narrows WM-B10's open "needs checking on the Windows Python" item without closing it
metadata:
  type: project
---

`WM-B10` (open) and [[project_world_model_full_audit_2026_10_05]] both note `SQLITE_LIMIT_VARIABLE_NUMBER`
is 250,000 on the dev machine measured here but the stock default is version-dependent (999 pre-3.32,
32,766 from 3.32 on), and that this "cannot be ruled out by measuring here" -- it needs checking on
the actual Windows Python this project runs against. 2026-12-08 re-check narrowed, but did not close,
that gap:

- **This project's deployment targets** (`world-model/RUN.md`): native Windows or WSL, both running
  `python.org`-distributed Python >=3.11 (`pyproject.toml`'s `requires-python`), or Homebrew/python.org
  on macOS for the dev side.
- **python.org's own installer history** (checked via web search of python-checkins/bpo threads):
  the Windows installer moved to SQLite 3.33.0 in Oct 2020 (bpo-41557), then monotonically newer
  (3.34, 3.35, 3.36, 3.38, 3.39, 3.44, 3.45, 3.49.1 by 2025) -- **every python.org Windows/macOS
  installer release since Oct 2020 bundles SQLite >=3.32**, and Python 3.11 itself didn't ship
  until Oct 2022, so **no python.org-installed 3.11+ interpreter can have the pre-3.32 999 default**.
  No evidence found that python.org's installer patches `SQLITE_MAX_VARIABLE_NUMBER` itself (unlike
  Debian, below), so the plausible floor on native Windows/macOS is the **upstream 3.32+ default,
  32,766** -- not confirmed by running on the actual Windows box, so `WM-B10`'s own check item
  stands.
- **Debian/Ubuntu's own patch** (checked via web search, Debian bug #717900): Debian has shipped
  `sqlite3` built with `SQLITE_MAX_VARIABLE_NUMBER=250000` since the **3.8.0.1-1 upload (2013)**,
  independent of the upstream default's own history, and Ubuntu resyncs from Debian. This explains
  the 250,000 measured on this WSL (Ubuntu-based) dev box and the "250,000 on the dev Mac" note in
  `WM-B10` is very likely the same kind of distro/Homebrew patch, not an upstream default --
  confirmed directly on this machine: `sqlite3.connect(':memory:').getlimit(9) == 250000`, matching
  `PRAGMA compile_options`'s `MAX_VARIABLE_NUMBER=250000`.
- **Fedora/RHEL does not set the flag** (per the same search), so it would keep whatever the
  upstream default is -- not a deployment target named in `RUN.md`, so not weighed further here.

**Net**: treat **32,766** as the realistic worst-case floor for this project's supported platforms
(native Windows/macOS via python.org), and 250,000 for WSL/Ubuntu. Do not assume higher than 32,766
when rating a bind-list risk unless the actual Windows deployment box has been checked with
`python -c "import sqlite3; print(sqlite3.connect(':memory:').getlimit(9))"` -- `WM-B10` already
names this exact command and it is still outstanding.
