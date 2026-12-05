---
name: world-model-venv-needs-full-runtime-deps
description: world-model/.venv must install the real runtime deps (pyproj, pillow, osmium, numpy, scipy), not just ruff/mypy/pytest -- mypy --strict needs them to resolve imports across the whole src tree
type: project
---

When `world-model/.venv` doesn't exist yet and you need to run its checks, `pip install
"ruff==..." "mypy==..." "pytest==..."` alone is not enough -- `mypy src` type-checks the whole
package, including modules (`build/`, `osm/`, `terrain/`) that import `pyproj`/`pillow`/`osmium`/
`numpy`/`scipy` even if the files you touched don't. Missing any of them produces import-not-found
errors unrelated to your change.

**How to apply:** reinstall with `pip install -e . "ruff==<pin>" "mypy==<pin>" "pytest==<pin>"
"pytest-xdist==<pin>"` (the `-e .` pulls every dependency declared in `pyproject.toml`'s
`[project.dependencies]`), not a bare tool-only install. This install took well under a minute in
practice (osmium/scipy/numpy all ship prebuilt wheels for macOS arm64) -- not a reason to skip it or
work around missing imports with `# type: ignore`. Only `scipy.*` has a project-wide
`ignore_missing_imports` override (scipy-stubs' PEP 695 syntax, see `pyproject.toml`'s own comment);
every other dependency is expected to resolve for real.
