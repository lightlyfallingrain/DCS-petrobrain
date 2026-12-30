"""`tools/check_rules.py` -- the rule checker (`[[BL-17]]`, "Rule checker,
without flying"). Runs the tool as a subprocess, the same way
`test_render_triggers.py` runs its tool. The wording check needs
audio-adapter's venv; these tests point `--adapter-python` at a missing
path so they cover the load and dry-run checks on their own."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_BODY_LAYER_ROOT = Path(__file__).resolve().parent.parent
_TOOL = _BODY_LAYER_ROOT / "tools" / "check_rules.py"


def _check(rules_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(_TOOL),
            str(rules_dir),
            "--adapter-python",
            str(rules_dir / "no-such-python"),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_the_shipped_rules_check_clean() -> None:
    result = _check(_BODY_LAYER_ROOT / "config" / "rules")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "wording not checked" in result.stderr


def test_the_adapter_rules_fixture_is_current(tmp_path: Path) -> None:
    """audio-adapter's tests and tools read the shipped rules from its
    fixture; a rule edit must refresh it (the command in the message)."""
    fixture = (
        _BODY_LAYER_ROOT.parent
        / "audio-adapter"
        / "tests"
        / "fixtures"
        / "shipped_rules.json"
    )
    dumped = tmp_path / "rules.json"
    result = subprocess.run(
        [
            sys.executable,
            str(_TOOL),
            "--adapter-python",
            str(tmp_path / "no-such-python"),
            "--dump-rules",
            str(dumped),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
        cwd=_BODY_LAYER_ROOT,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert dumped.read_text() == fixture.read_text(), (
        "stale fixture: run `.venv/bin/python tools/check_rules.py --dump-rules "
        "../audio-adapter/tests/fixtures/shipped_rules.json` in body-layer"
    )


def test_each_kind_of_mistake_is_reported(tmp_path: Path) -> None:
    (tmp_path / "bad.lua").write_text(
        'when.speech("typo", "zap", "flight_control", function(s)\n'
        "  flight.increment_headng(10)\n"
        "end)\n"
        'when.speech("wrong_type", "zip", "flight_control", function(s)\n'
        '  local r = flight.increment_heading("ten")\n'
        "end)\n"
        'when.speech("bad_category", "zop", "flying", function(s) end)\n'
        'when.speech("no_switch", "zup", "always", function(s)\n'
        '  effector.write("no_such_switch", "on")\n'
        "end)\n",
        encoding="utf-8",
    )
    (tmp_path / "syntax.lua").write_text(
        'when.speech("x", "y", "always", function(s) say("x" end)\n',
        encoding="utf-8",
    )
    result = _check(tmp_path)
    assert result.returncode == 1
    out = result.stdout
    assert "syntax.lua:" in out and "')' expected" in out
    assert "rule 'typo'" in out and "increment_headng" in out and ":2:" in out
    assert "rule 'wrong_type': bad call to increment_heading()" in out
    assert "rule 'bad_category': when.speech: unknown category 'flying'" in out
    assert "rule 'no_switch': effector.write('no_such_switch', 'on')" in out


def test_trigger_rule_mistakes_are_reported(tmp_path: Path) -> None:
    # A bad binding, a bad row, and a branch that only fails in mode 2.
    (tmp_path / "triggers.lua").write_text(
        'when.trigger("no-such-trigger", "any", function() end)\n'
        'when.trigger("seat-pilot", "any", function()\n'
        "  local t = effector.sequence()\n"
        '  t.row("no_such_switch", "on")\n'
        "end)\n"
        'when.trigger("seat-copilot", "any", function()\n'
        '  effector.write("no_such_switch", "on")\n'
        "end)\n"
        'when.trigger("controls-to-player", "any", function()\n'
        "  if param.flight_mode() == 2 then\n"
        "    local x = nil + 1\n"
        "  end\n"
        "end)\n",
        encoding="utf-8",
    )
    result = _check(tmp_path)
    assert result.returncode == 1
    out = result.stdout
    assert "when.trigger: unknown trigger 'no-such-trigger'" in out
    assert "trigger 'seat-pilot'" in out and "no_such_switch" in out and ":4:" in out
    assert "trigger 'controls-to-player'" in out and "Petrovich mode 2" in out
    assert "trigger 'seat-copilot': effector.write('no_such_switch', 'on')" in out


def test_rules_are_dry_run_per_aircraft(tmp_path: Path) -> None:
    """BL-18: a rule for every aircraft that writes a Mi-24P switch is
    reported for the unconfigured aircraft; the same rule filtered to the
    Mi-24P is clean; a misspelt aircraft is a load error."""
    (tmp_path / "triggers.lua").write_text(
        'when.trigger("seat-pilot", "any", function()\n'
        '  effector.write("p_spuu_power", "on")\n'
        "end)\n"
        'when.trigger("seat-copilot", "any", function()\n'
        '  effector.write("p_spuu_power", "on")\n'
        'end, { aircraft = { "Mi-24P" } })\n'
        'when.trigger("controls-to-player", "any", function()\n'
        'end, { aircraft = { "Mi24P" } })\n',
        encoding="utf-8",
    )
    result = _check(tmp_path)
    assert result.returncode == 1
    out = result.stdout
    assert (
        "trigger 'seat-pilot': effector.write('p_spuu_power', 'on'): "
        "unknown effector 'p_spuu_power' (an unconfigured aircraft)" in out
    )
    assert "seat-copilot" not in out
    assert "unknown aircraft Mi24P" in out


def test_custom_trigger_calls_are_checked_during_dry_runs(tmp_path: Path) -> None:
    (tmp_path / "custom.lua").write_text(
        """
trigger.register("known")
when.speech("probe", "probe", "always", function(s)
    trigger.fire("known")
end)
when.trigger("known", "any", function()
    trigger.fire("misspelt")
end)
""",
        encoding="utf-8",
    )
    result = _check(tmp_path)
    assert result.returncode == 1
    assert (
        "trigger 'known': trigger.fire: unknown custom trigger 'misspelt'"
        in result.stdout
    )
    assert "rule 'probe'" not in result.stdout
