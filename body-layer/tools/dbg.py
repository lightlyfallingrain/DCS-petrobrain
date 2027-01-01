#!/usr/bin/env python3
"""`dbg` -- drive and read the debug API from the Mac (testing aid; DCS
World video game add-on, nothing here controls real hardware).

Needs the processes started with their debug flags: the collector with
`--debug-api` and `Scripts\\aircraft_layer_debug_api.flag` on Windows;
body-layer with `--debug-api`; audio-adapter with `--debug-api`.

Addresses: the collector is `DCS_COLLECTOR_IP` and audio-adapter
`AUDIO_ADAPTER_IP`, from the environment or else from the repo's
`run-scripts/petrobrain.env` (never a literal IP); body-layer is loopback.

    PYTHONPATH=src:../world-model/src:../dcs-coords/src .venv/bin/python tools/dbg.py <command>

Normal command path (Petrovich hears it as a spoken command):
    say "you have controls"          say "heading two seven zero"
    state                            said [--since N]

Aircraft layer:
    trace [--last S | --since T] [--fields a,b] [--every K] [--json]
    acks [--since N]
    pulse AXIS OFFSET HOLD_S [--min-agl M]   AXIS: pitch roll pedals collective
    hold AXIS VALUE HOLD_S [--ramp R] [--min-agl M]   absolute value, law ignored
    freeze AXES HOLD_S [--min-agl M]  hold e.g. pitch,roll,pedals where written now
    release                          end every hold and the pulse
    set KEY VALUE                    reset
    tele                             desired

Direct to the aircraft layer, ONLY with body-layer stopped (both would
number flight commands and clash): run `direct-serve` in the background --
it resets the channel, keeps the lease alive and listens on 127.0.0.1:7804
-- then send `direct take`, `direct set heading_deg=270 alt_m=300
alt_ref=agl ias_kmh=200`, `direct release`. No terrain relay: the law's
look-ahead sees no ground in this mode.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

COLLECTOR_PORT = 7791
ADAPTER_PORT = 7795
BODY_URL = "http://127.0.0.1:7803"
DIRECT_PORT = 7804
TRACE_DEFAULT_FIELDS = (
    "mode,ias,h_m,bank,pitch,psidot,v_u,u_c,out_pitch,out_roll,out_pedals,"
    "out_collective,rot42,eng40,dbg_axis,dbg_off,dbg_hold"
)


def _env_ip(name: str) -> str:
    value = os.environ.get(name)
    if value:
        return value
    env_file = Path(
        os.environ.get(
            "PETROBRAIN_ENV",
            Path(__file__).resolve().parents[2] / "run-scripts" / "petrobrain.env",
        )
    )
    if env_file.is_file():
        # The file refers to its own earlier lines (`AUDIO_ADAPTER_IP=$MAC_IP`),
        # so expand against what it has set so far, then the environment.
        seen: dict[str, str] = {}
        for line in env_file.read_text().splitlines():
            line = line.strip().removeprefix("export ").strip()
            key, sep, raw = line.partition("=")
            if not sep or line.startswith("#"):
                continue
            value = raw.strip().strip('"').strip("'")
            for ref, ref_value in sorted(seen.items(), key=lambda kv: -len(kv[0])):
                value = value.replace("${" + ref + "}", ref_value).replace(
                    "$" + ref, ref_value
                )
            seen[key.strip()] = os.path.expandvars(value)
        if seen.get(name):
            return seen[name]
    sys.exit(f"{name} not set and not found in {env_file}")


def _collector() -> str:
    return f"http://{_env_ip('DCS_COLLECTOR_IP')}:{COLLECTOR_PORT}"


def _adapter() -> str:
    return f"http://{_env_ip('AUDIO_ADAPTER_IP')}:{ADAPTER_PORT}"


def _call(url: str, body: object = None, timeout: float = 5.0) -> Any:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="GET" if body is None else "POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        sys.exit(f"{exc.code} from {url}: {exc.read().decode('utf-8', 'replace')}")
    except urllib.error.URLError as exc:
        sys.exit(f"cannot reach {url}: {exc.reason}")
    except TimeoutError as exc:  # urllib leaves a late answer unwrapped
        sys.exit(f"cannot reach {url}: {exc}")


def _print(value: object) -> None:
    print(json.dumps(value, indent=1))


def _fmt(value: object) -> str:
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def _cmd_trace(args: argparse.Namespace) -> None:
    fields = args.fields or TRACE_DEFAULT_FIELDS
    query = [f"fields={fields}" if fields != "all" else "", f"every={args.every}"]
    since = args.since
    if since is None and args.last is not None:
        newest = _call(f"{_collector()}/debug/trace?limit=1")
        if newest["newest_t"] is not None:
            since = newest["newest_t"] - args.last
    if since is not None:
        query.append(f"since={since}")
    body = _call(f"{_collector()}/debug/trace?" + "&".join(q for q in query if q))
    if args.json:
        _print(body)
        return
    rows = body["rows"]
    if not rows:
        print(f"no rows (held {body['held']})")
        return
    columns = ["t"] + [k for k in rows[0] if k != "t"]
    print(" ".join(columns))
    for row in rows:
        print(" ".join(_fmt(row.get(c)) for c in columns))


def _parse_fields(pairs: list[str]) -> dict[str, object]:
    fields: dict[str, object] = {}
    for pair in pairs:
        key, sep, raw = pair.partition("=")
        if not sep:
            sys.exit(f"expected key=value, got {pair!r}")
        try:
            fields[key] = int(raw)
        except ValueError:
            try:
                fields[key] = float(raw)
            except ValueError:
                fields[key] = raw
    return fields


class _Direct:
    """The direct-mode state: one epoch, one seq counter, the lease."""

    def __init__(self, collector: str) -> None:
        from belief.crew_console import ON_GROUND_AGL_THRESHOLD_M
        from belief.flight_control import flight_control_limits

        self.collector = collector
        self.limits = flight_control_limits(ON_GROUND_AGL_THRESHOLD_M)
        self.epoch = int(time.time() * 1000)
        self.seq = 0
        self.lock = threading.Lock()

    def t_sim(self) -> float:
        tele = _call(f"{self.collector}/telemetry/latest")
        if tele is None:
            raise RuntimeError("no telemetry yet")
        return float(tele["dcs_model_time_s"])

    def send(self, kind: str, fields: dict[str, object]) -> dict[str, object]:
        with self.lock:
            self.seq += 1
            body: dict[str, object] = {
                "epoch": self.epoch,
                "seq": self.seq,
                "until": self.t_sim() + 1.5,
                "kind": kind,
            }
            body.update(fields)
            _call(f"{self.collector}/command/flight", body)
            return body

    def keep_lease(self) -> None:
        while True:
            try:
                _call(
                    f"{self.collector}/command/flight_lease",
                    {"epoch": self.epoch, "limits": self.limits, "terrain": ""},
                )
            except SystemExit as exc:
                print(f"lease: {exc}", file=sys.stderr)
            time.sleep(0.2)


def _cmd_direct_serve(_: argparse.Namespace) -> None:
    direct = _Direct(_collector())
    _call(f"{direct.collector}/command/reset", {"epoch": direct.epoch})
    threading.Thread(target=direct.keep_lease, daemon=True).start()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0") or "0")
            out: dict[str, object]
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
                sent = direct.send(str(data["kind"]), dict(data.get("fields", {})))
                status, out = 200, {"sent": sent}
            except Exception as exc:  # noqa: BLE001 -- report, keep serving
                status, out = 400, {"error": repr(exc)}
            payload = json.dumps(out).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            pass

    print(f"direct mode: epoch {direct.epoch}, listening on 127.0.0.1:{DIRECT_PORT}")
    sys.stdout.flush()
    ThreadingHTTPServer(("127.0.0.1", DIRECT_PORT), Handler).serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("say")
    p.add_argument("text", nargs="+")
    sub.add_parser("state")
    p = sub.add_parser("said")
    p.add_argument("--since", type=int, default=0)
    p = sub.add_parser("trace")
    p.add_argument("--since", type=float)
    p.add_argument("--last", type=float, default=10.0, help="seconds back (default 10)")
    p.add_argument("--fields", help="comma-separated, or 'all'")
    p.add_argument("--every", type=int, default=1)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("acks")
    p.add_argument("--since", type=int, default=0)
    p = sub.add_parser("pulse")
    p.add_argument("axis", choices=("pitch", "roll", "pedals", "collective"))
    p.add_argument("offset", type=float)
    p.add_argument("hold_s", type=float)
    p.add_argument("--min-agl", type=float)
    p = sub.add_parser("hold")
    p.add_argument("axis", choices=("pitch", "roll", "pedals", "collective"))
    p.add_argument("value", type=float)
    p.add_argument("hold_s", type=float)
    p.add_argument("--ramp", type=float, default=0.0)
    p.add_argument("--min-agl", type=float)
    p = sub.add_parser("freeze")
    p.add_argument("axes", help="comma-separated, e.g. pitch,roll,pedals")
    p.add_argument("hold_s", type=float)
    p.add_argument("--min-agl", type=float)
    sub.add_parser("release")
    p = sub.add_parser("set")
    p.add_argument("key")
    p.add_argument("value", type=float)
    sub.add_parser("reset")
    sub.add_parser("tele")
    sub.add_parser("desired")
    sub.add_parser("direct-serve")
    p = sub.add_parser("direct")
    p.add_argument("kind", choices=("take", "release", "set"))
    p.add_argument("fields", nargs="*", help="key=value, e.g. heading_deg=270")
    args = parser.parse_args()

    if args.cmd == "say":
        _print(_call(f"{_adapter()}/debug/say", {"text": " ".join(args.text)}))
    elif args.cmd == "state":
        _print(_call(f"{BODY_URL}/debug/state"))
    elif args.cmd == "said":
        for entry in _call(f"{BODY_URL}/debug/said?since={args.since}")["said"]:
            print(f"{entry['n']:>4}  t={_fmt(entry['t_sim'])}  {entry['text']}")
    elif args.cmd == "trace":
        _cmd_trace(args)
    elif args.cmd == "acks":
        for ack in _call(f"{_collector()}/debug/acks?since={args.since}")["acks"]:
            print(f"{ack['n']:>4}  {ack['text']}")
    elif args.cmd == "pulse":
        body: dict[str, object] = {
            "axis": args.axis,
            "offset": args.offset,
            "hold_s": args.hold_s,
        }
        if args.min_agl is not None:
            body["min_agl_m"] = args.min_agl
        _print(_call(f"{_collector()}/debug/pulse", body))
    elif args.cmd == "hold":
        body = {
            "axis": args.axis,
            "value": args.value,
            "hold_s": args.hold_s,
            "ramp_s": args.ramp,
        }
        if args.min_agl is not None:
            body["min_agl_m"] = args.min_agl
        _print(_call(f"{_collector()}/debug/hold", body))
    elif args.cmd == "freeze":
        rows = _call(f"{_collector()}/debug/trace?limit=1")["rows"]
        if not rows:
            sys.exit("no trace rows to read the written values from")
        for axis in args.axes.split(","):
            value = rows[-1].get(f"out_{axis}")
            if not isinstance(value, float):
                sys.exit(f"no written value for {axis}: is he flying?")
            body = {"axis": axis, "value": value, "hold_s": args.hold_s}
            if args.min_agl is not None:
                body["min_agl_m"] = args.min_agl
            _call(f"{_collector()}/debug/hold", body)
            print(f"{axis} held at {value:+.3f} for {args.hold_s} s")
    elif args.cmd == "release":
        _print(_call(f"{_collector()}/debug/release", {}))
    elif args.cmd == "set":
        _print(
            _call(
                f"{_collector()}/debug/profile", {"key": args.key, "value": args.value}
            )
        )
    elif args.cmd == "reset":
        _print(_call(f"{_collector()}/debug/profile", {"reset": True}))
    elif args.cmd == "tele":
        _print(_call(f"{_collector()}/telemetry/latest"))
    elif args.cmd == "desired":
        _print(_call(f"{_collector()}/flight_desired/latest"))
    elif args.cmd == "direct-serve":
        _cmd_direct_serve(args)
    elif args.cmd == "direct":
        _print(
            _call(
                f"http://127.0.0.1:{DIRECT_PORT}/",
                {"kind": args.kind, "fields": _parse_fields(args.fields)},
            )
        )


if __name__ == "__main__":
    main()
