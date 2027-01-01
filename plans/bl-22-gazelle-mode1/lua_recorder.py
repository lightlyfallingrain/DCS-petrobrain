"""Identity check for the Mode 1 mechanism commits (DCS World video game add-on, BL-22).

A pytest plugin that records, for every Lua run of every test, the ordered log of `LoSetCommand`
writes, cockpit argument reads, clickable writes and `flight_law_one` outputs (numbers as %.17g).
Run it on both revisions, each in its own tree, then compare the tests they share:

    cd aircraft-layer
    REC_OUT=base.json PYTHONPATH=<this dir>:src .venv/bin/python -m pytest -q -p lua_recorder \\
        tests/test_flight_*.py tests/test_mi8_bench_lua.py tests/test_debug_api_lua.py
    python3 <this dir>/lua_recorder.py base.json new.json
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile

_PRELUDE = r"""
do
  local F = io.open(%(log)r, "wb")
  local function n(v)
    if type(v) == "number" then return string.format("%%.17g", v) end
    return tostring(v)
  end
  local function dump(v)
    if type(v) ~= "table" then return n(v) end
    local out = {}
    for k, x in pairs(v) do out[#out + 1] = tostring(k) .. "=" .. dump(x) end
    table.sort(out)
    return "{" .. table.concat(out, ",") .. "}"
  end
  local function wrap_device(id, d)
    if type(d) ~= "table" then return d end
    return setmetatable({
      get_argument_value = d.get_argument_value and function(_, a)
        F:write("R ", n(a), "\n")
        return d.get_argument_value(d, a)
      end,
      performClickableAction = d.performClickableAction and function(_, c, x, ...)
        F:write("C ", n(id), " ", n(c), " ", n(x), "\n")
        return d.performClickableAction(d, c, x, ...)
      end,
    }, { __index = d })
  end
  setmetatable(_G, { __newindex = function(t, k, v)
    if k == "LoSetCommand" and type(v) == "function" then
      rawset(t, k, function(c, x, ...)
        F:write("W ", n(c), " ", n(x), "\n")
        return v(c, x, ...)
      end)
    elseif k == "GetDevice" and type(v) == "function" then
      rawset(t, k, function(id) return wrap_device(id, v(id)) end)
    else
      rawset(t, k, v)
    end
  end })
  local real = dofile
  dofile = function(p)
    local m = real(p)
    if type(p) == "string" and p:match("flight_law_one%%.lua$") and type(m) == "table" then
      local outputs = m.outputs
      m.outputs = function(...)
        local r = { outputs(...) }
        F:write("L ", dump(r), "\n")
        return unpack(r)
      end
    end
    return m
  end
end
"""

_RUNS = {}
_run = subprocess.run


def _recorded_run(args, *rest, **kwargs):
    is_lua_file = (
        isinstance(args, list)
        and len(args) == 2
        and "lua" in os.path.basename(args[0])
        and str(args[1]).endswith(".lua")
    )
    if not is_lua_file:
        return _run(args, *rest, **kwargs)
    with tempfile.TemporaryDirectory() as tmp:
        log, script = os.path.join(tmp, "log"), os.path.join(tmp, "run.lua")
        with open(args[1], encoding="utf-8") as src, open(script, "w", encoding="utf-8") as out:
            # One line, so an error still names the test's own line numbers.
            out.write((_PRELUDE % {"log": log}).replace("\n", " ") + src.read())
        result = _run([args[0], script], *rest, **kwargs)
        with open(log, "rb") as handle:
            data = handle.read()
    test = os.environ.get("PYTEST_CURRENT_TEST", "?").split(" (")[0]
    kinds = [sum(line.startswith(k) for line in data.splitlines()) for k in (b"W", b"L", b"R", b"C")]
    _RUNS.setdefault(test, []).append([hashlib.sha256(data).hexdigest(), *kinds])
    return result


def pytest_configure(config):
    subprocess.run = _recorded_run


def pytest_sessionfinish(session):
    with open(os.environ["REC_OUT"], "w", encoding="utf-8") as out:
        json.dump(_RUNS, out)


def main(base_path, new_path):
    with open(base_path, encoding="utf-8") as b, open(new_path, encoding="utf-8") as n:
        base, new = json.load(b), json.load(n)
    shared = base.keys() & new.keys()
    differing = sorted(t for t in shared if base[t] != new[t])
    writes, laws, reads, clicks = (
        sum(run[i] for t in shared for run in base[t]) for i in range(1, 5)
    )
    print(f"tests: base {len(base)}, new {len(new)}, shared {len(shared)}")
    print(f"only in base: {sorted(base.keys() - new.keys())}")
    print(f"{writes} axis writes, {laws} law outputs, {reads} reads, {clicks} switch writes")
    print(f"differing tests: {len(differing)}")
    print("\n".join(differing))
    return 1 if differing else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
