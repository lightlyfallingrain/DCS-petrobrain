"""Renders `body-layer/config/sequences/<aircraft>/switch-reference.md`, a
human-readable reference of every control the generated raw dump
(`config/effectors-raw/<aircraft>.toml`) knows about, for someone writing or
editing a sequence file in `config/sequences/<aircraft>/*.md` -- user: *"build
a full list of switches that are available. Save to file so I can
reference it when building/modifying sequence files."*

Covers every aircraft in `AIRCRAFT_TYPES`; adding one is an entry there.

Same generator convention as `tools/generate_defaults.py`: a static
read of the two already-committed TOML files (never executes anything
-- there is nothing to execute here), check mode by default, `--write`
to regenerate, a GENERATED header naming the source DCS build and the
raw dump's own sha256 so the reference and the dump it was rendered
from can never silently diverge, and deterministic output (sorted by
device id, then seat, then element name) so a regeneration diffs
cleanly. There is no staleness test: the output depends on the
hand-edited `effectors.toml`, so such a test would fail on every sequence
edit. Instead the pre-commit hook
`.claude/scripts/switch-reference-regen.sh` reruns `--write` and stages
the result whenever a commit touches either source TOML.

Usage (from `body-layer/`):

    python tools/render_switch_reference.py            # check only, exit 1 if stale
    python tools/render_switch_reference.py --write    # regenerate every aircraft's switch-reference.md
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_BODY_LAYER_ROOT = Path(__file__).resolve().parent.parent
_CONFIG = _BODY_LAYER_ROOT / "config"

#: `generate_effector_registry.AIRCRAFT_MODULES`' names; the lower-cased form
#: names each aircraft's files.
AIRCRAFT_TYPES = ("Mi-24P", "Mi-8MT", "SA342")


def _raw_dump_path(aircraft: str) -> Path:
    return _CONFIG / "effectors-raw" / f"{aircraft.lower()}.toml"


def _curated_path(aircraft: str) -> Path:
    return _CONFIG / "sequences" / aircraft.lower() / "effectors.toml"


def _output_path(aircraft: str) -> Path:
    return _CONFIG / "sequences" / aircraft.lower() / "switch-reference.md"


#: Matches the raw dump's own `# Source: ..., DCS <build>` header comment
#: (`generate_effector_registry.py`'s own render), so this tool never
#: hard-codes a build string of its own.
_BUILD_RE = re.compile(r"^#\s*Source:.*,\s*DCS\s+(\S+)\s*$")


@dataclass(frozen=True, slots=True)
class _Element:
    name: str
    device: int
    device_name: str
    label: str
    shape: str
    seat: str
    seat_explicit: bool
    cmds: list[int]
    args: list[int]
    arg_values: list[float] | None
    #: One entry per `args`, same convention as the raw dump itself
    #: (`generate_effector_registry.py`'s "value ranges" section) --
    #: `None` for a dump without value ranges, in which case the rendered
    #: cell is blank rather than "unknown" (there was never a recon attempt
    #: to report on).
    values: list[dict[str, Any]] | None


#: Formats a float without a trailing `.0` when it is a whole number --
#: `0/1`, not `0.0/1.0` -- while an genuinely fractional value (`0.5`)
#: keeps its decimal.
def _fmt_num(value: float) -> str:
    if value == int(value):
        return str(int(value))
    return str(value)


#: Above this many discrete values, the cell shows a count
#: (`"0.0-1.0 (11 steps)"`) instead of spelling every one out -- short
#: lists (two or three positions, the overwhelming majority of switches)
#: are more readable spelled out in full.
_DISCRETE_SPELL_OUT_MAX = 6


def _format_value_range(vr: dict[str, Any]) -> str:
    kind = vr.get("kind")
    if kind == "discrete":
        values = sorted(float(v) for v in vr.get("values", []))
        momentary = " momentary" if vr.get("momentary") else ""
        relative = " relative" if vr.get("relative") else ""
        if len(values) > _DISCRETE_SPELL_OUT_MAX:
            return (
                f"{_fmt_num(values[0])} to {_fmt_num(values[-1])} "
                f"({len(values)} steps){momentary}{relative}"
            )
        return "/".join(_fmt_num(v) for v in values) + momentary + relative
    if kind == "continuous":
        lo, hi = vr.get("min"), vr.get("max")
        if not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)):
            return "unknown: malformed continuous value range (no min/max)"
        gain = vr.get("gain")
        # `to`, not `-`, as the range separator: `-1-1 continuous` reads
        # as a typo or a single number, not a range from -1 to 1, and a
        # negative lower bound is real here (`COLLECTIVE-CORR-PTR`).
        cell = f"{_fmt_num(float(lo))} to {_fmt_num(float(hi))} continuous"
        if isinstance(gain, (int, float)):
            cell += f" (gain {_fmt_num(float(gain))})"
        return cell
    if kind == "none":
        return "—"
    if kind == "unknown":
        return f"unknown: {vr.get('reason', '')}"
    return ""


def _format_values_cell(values: list[dict[str, Any]] | None) -> str:
    if not values:
        return ""
    if len(values) == 1:
        return _format_value_range(values[0])
    return "; ".join(
        f"action {i}: {_format_value_range(vr)}" for i, vr in enumerate(values)
    )


def _read_build(raw_dump_text: str) -> str:
    for line in raw_dump_text.splitlines():
        match = _BUILD_RE.match(line.strip())
        if match is not None:
            return match.group(1)
    return "<unknown>"


def _load_elements(raw_doc: dict[str, Any]) -> list[_Element]:
    elements_table = raw_doc.get("elements", {})
    elements: list[_Element] = []
    for name, entry in elements_table.items():
        elements.append(
            _Element(
                name=name,
                device=entry["device"],
                device_name=entry["device_name"],
                label=entry["label"],
                shape=entry["shape"],
                seat=entry["seat"],
                seat_explicit=entry["seat_explicit"],
                cmds=entry["cmds"],
                args=entry["args"],
                arg_values=entry.get("arg_values"),
                values=entry.get("values"),
            )
        )
    return elements


def _curated_by_source_element(curated_doc: dict[str, Any]) -> dict[str, list[str]]:
    """`source_element` -> every curated friendly name that resolves to
    it, in declaration order. More than one name can resolve to the same
    element (e.g. different `index` positions), so this is a list, not a
    single name."""
    by_source: dict[str, list[str]] = {}
    for friendly_name, entry in curated_doc.get("effectors", {}).items():
        source_element = entry.get("source_element")
        if isinstance(source_element, str):
            by_source.setdefault(source_element, []).append(friendly_name)
    return by_source


def _element_name_cell(name: str) -> str:
    """Renders an element name so a leading space -- real in this dump,
    `clickabledata.lua`'s own `" CONTROL-COVER-PRIORITY-PTR"` -- stays
    visible rather than being swallowed by markdown/terminal whitespace
    collapsing."""
    if name.startswith(" "):
        return f"`{name}`  _(leading space)_"
    return f"`{name}`"


def _seat_cell(element: _Element) -> str:
    qualifier = "explicit" if element.seat_explicit else "defaulted"
    return f"{element.seat} ({qualifier})"


def render_markdown(
    elements: list[_Element],
    curated_by_source: dict[str, list[str]],
    *,
    build: str,
    raw_dump_sha256: str,
    aircraft: str = "Mi-24P",
) -> str:
    key = aircraft.lower()
    lines = [
        f"# {aircraft} switch reference",
        "",
        "GENERATED by `body-layer/tools/render_switch_reference.py`. DO NOT HAND-EDIT.",
        f"Source: `config/effectors-raw/{key}.toml` (sha256 `{raw_dump_sha256}`), DCS {build}.",
        "Regenerate with: `python tools/render_switch_reference.py --write`",
        "",
        "**To add a new effector:** copy the element name from a row below exactly --",
        "including a leading space, when a row shows one -- into",
        f"`config/sequences/{key}/effectors.toml` as that entry's `source_element`.",
        "",
        "The **Curated as** column names the friendly name(s)",
        f"`config/sequences/{key}/effectors.toml` already exposes for that control, if any --",
        "blank means it is not yet in the curated registry and a sequence file",
        "cannot reference it until it is.",
        "",
        "**Values** is what the control can be set to. `0/1` or `-1/0/1` is a short",
        "discrete list, spelled out in full; `0.0 to 1.0 (11 steps)` is a longer",
        "discrete list, shown as a count instead; `0.0 to 1.0 continuous` (optionally",
        "`(gain 0.1)`) is a continuous axis; `momentary` marks a spring-back/BTN",
        "control rather than a latching one; `relative` marks a wheel/knob whose",
        "step is added to the current position on each click (e.g. a frequency",
        "wheel) rather than a position it can be set to directly. A control with",
        "several independent actions (a lever with a button riding on it) shows",
        "one `action N: ...` per action; `—` marks an action with no settable",
        "value at all (a NULL-class placeholder). `unknown: <reason>` means this",
        "generator could not determine the range from ED's own source and is not",
        "guessing -- a blank cell means the raw dump predates this column entirely",
        "(regenerate it). Values are computed by `generate_effector_registry.py`,",
        "not by this tool.",
        "",
        "For the triggers a sequence file's own `run-on-trigger` header cell may",
        "name, see `config/sequences/triggers.md` (generated separately, from code",
        "rather than from this dump).",
        "",
    ]

    if not any(e.seat_explicit for e in elements):
        lines += [
            "**Seat:** this module does not say which seat a control belongs to, so every",
            "row reads `pilot (defaulted)`. Use the label to tell the sides apart.",
            "",
        ]

    by_device: dict[int, list[_Element]] = {}
    device_names: dict[int, str] = {}
    for element in elements:
        by_device.setdefault(element.device, []).append(element)
        device_names[element.device] = element.device_name

    for device in sorted(by_device):
        device_elements = by_device[device]
        lines.append(f"## Device {device} -- {device_names[device]}")
        lines.append("")
        for seat in sorted({e.seat for e in device_elements}):
            lines.append(f"### {seat.capitalize()} seat")
            lines.append("")
            lines.append(
                "| Element | Label | Seat | Shape | Cmds | Args | Arg values | "
                "Values | Curated as |"
            )
            lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
            seat_elements = sorted(
                (e for e in device_elements if e.seat == seat), key=lambda e: e.name
            )
            for element in seat_elements:
                curated_names = ", ".join(
                    f"`{n}`" for n in curated_by_source.get(element.name, [])
                )
                arg_values_cell = (
                    str(element.arg_values) if element.arg_values is not None else ""
                )
                lines.append(
                    "| "
                    + " | ".join(
                        [
                            _element_name_cell(element.name),
                            element.label,
                            _seat_cell(element),
                            element.shape,
                            str(element.cmds),
                            str(element.args),
                            arg_values_cell,
                            _format_values_cell(element.values),
                            curated_names,
                        ]
                    )
                    + " |"
                )
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _render(aircraft: str) -> str:
    raw_dump_text = _raw_dump_path(aircraft).read_text(encoding="utf-8")
    raw_doc = tomllib.loads(raw_dump_text)
    curated_doc = tomllib.loads(_curated_path(aircraft).read_text(encoding="utf-8"))

    elements = _load_elements(raw_doc)
    curated_by_source = _curated_by_source_element(curated_doc)
    build = _read_build(raw_dump_text)
    raw_dump_sha256 = hashlib.sha256(raw_dump_text.encode("utf-8")).hexdigest()

    return render_markdown(
        elements,
        curated_by_source,
        build=build,
        raw_dump_sha256=raw_dump_sha256,
        aircraft=aircraft,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="write each switch-reference.md; without this, only check staleness",
    )
    args = parser.parse_args()

    stale = False
    for aircraft in AIRCRAFT_TYPES:
        rendered = _render(aircraft)
        output = _output_path(aircraft)
        if args.write:
            output.write_text(rendered, encoding="utf-8")
            print(f"wrote {output}")
            continue
        current = output.read_text(encoding="utf-8") if output.exists() else ""
        if current != rendered:
            print(
                f"{output} is stale -- run with --write to regenerate",
                file=sys.stderr,
            )
            stale = True
        else:
            print(f"{output} is up to date")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
