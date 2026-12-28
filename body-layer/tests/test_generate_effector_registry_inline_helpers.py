"""`tools/generate_effector_registry.py` on a module that declares its own
helpers in `clickabledata.lua` (the Mi-8, BL-21). DCS World video game add-on.

The Lua here is synthetic, in the shapes the installed module uses."""

from __future__ import annotations

import importlib.util
import sys
import tomllib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

_BODY_LAYER_ROOT = Path(__file__).resolve().parent.parent

_COMMAND_DEFS = """
Keys = {
    PlaneGear = 68,
}
start_command = 3000
device_commands = {}
for cmd_num = 1,130 do
    device_commands["Button_"..cmd_num] = start_command + cmd_num
end

cb_start_cmd = device_commands.Button_31
cb_end_cmd = cb_start_cmd + 63
"""

_HELPERS = """
function default_button(hint_,device_,command_,arg_,arg_val_,arg_lim_, turn_box_)
end
function default_1_position_tumb(hint_, device_, command_, arg_, arg_val_, arg_lim_, turn_box_)
end
function default_2_position_tumb(hint_, device_, command_, arg_, turn_box_)
end
function default_3_position_tumb(hint_,device_,command_,arg_,cycled_,inversed_, arg_value_, arg_limit_, turn_box_)
end
function default_axis_limited(hint_,device_,command_,arg_, default_, gain_,updatable_,relative_, arg_lim_, attach_left_, attach_right_, turn_box_)
end
function multiposition_switch_limited(hint_,device_,command_,arg_,count_,delta_,inversed_,min_, turn_box_)
end
function default_button_axis(hint_, device_,command_1, command_2, arg_1, arg_2, limit_1, limit_2, attach_left_, attach_right_, turn_box_)
end
function springloaded_3_pos_tumb(hint_, device_, command1_, command2_, arg_, val1_, val2_, val3_, turn_box_)
end
function radio_wheel_arc(hint_,device_,command_,arg_,arg_value_,arg_lim_,speed_, turn_box_)
end
function radio_wheel_double(hint_,device_,command1_,command2_,arg1_, arg2_, arg_value_, slave1_, slave2_, turn_box_)
end
elements = {}
"""

_DEVICES = {"SPU_7": 36, "ELEC": 1}


@pytest.fixture(scope="module")
def gen() -> ModuleType:
    path = _BODY_LAYER_ROOT / "tools" / "generate_effector_registry.py"
    spec = importlib.util.spec_from_file_location("generate_effector_registry", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["generate_effector_registry"] = module
    spec.loader.exec_module(module)
    return module


def _scan(gen: ModuleType, calls: str, helpers: str = _HELPERS) -> tuple[Any, Any]:
    command_defs = gen.parse_command_defs(_COMMAND_DEFS)
    _, handled, unhandled, _, _ = gen.scan_clickabledata(
        helpers + calls, _DEVICES, command_defs, helpers + calls
    )
    return handled, unhandled


def _one(gen: ModuleType, call: str) -> Any:
    handled, unhandled = _scan(gen, f'elements["X"] = {call}\n')
    assert not unhandled, unhandled
    return handled["X"]


def test_command_loop_counts_from_the_named_start(gen: ModuleType) -> None:
    tables = gen.parse_command_defs(_COMMAND_DEFS)
    assert len(tables["device_commands"]) == 130
    assert tables["device_commands"]["Button_1"] == 3001
    assert tables["device_commands"]["Button_130"] == 3130


@pytest.mark.parametrize(
    "start", ["", "start_command = 3000\nstart_command = 4000\n"], ids=["none", "two"]
)
def test_command_loop_without_one_literal_start_is_fatal(
    gen: ModuleType, start: str
) -> None:
    text = _COMMAND_DEFS.replace("start_command = 3000\n", start)
    with pytest.raises(gen.CommandDefsParseError, match="start_command"):
        gen.parse_command_defs(text)


def test_offset_command_name_resolves(gen: ModuleType) -> None:
    base = _one(
        gen, 'default_2_position_tumb(_("CB"), devices.ELEC, cb_start_cmd, 590)'
    )
    fifth = _one(
        gen, 'default_2_position_tumb(_("CB"), devices.ELEC, cb_start_cmd + 5, 595)'
    )
    assert (base.cmd_ids, fifth.cmd_ids) == ([3031], [3036])
    assert fifth.cmd_symbols == ["cb_start_cmd + 5"]


def test_unknown_command_name_is_unhandled(gen: ModuleType) -> None:
    handled, unhandled = _scan(
        gen,
        'elements["X"] = default_2_position_tumb(_("CB"), devices.ELEC, other + 5, 595)\n',
    )
    assert not handled
    assert "other + 5" in unhandled[0].reason


def test_trailing_parameter_is_not_read_as_a_seat(gen: ModuleType) -> None:
    """The fifth argument is a crew number on the Mi-24P, a turn box here."""
    el = _one(
        gen,
        'default_2_position_tumb(_("Net"), devices.SPU_7, device_commands.Button_7, 551, {-90,0,0})',
    )
    assert (el.seat, el.seat_explicit, el.args) == ("pilot", False, [551])


@pytest.mark.parametrize(
    ("call", "values"),
    [
        (
            "default_3_position_tumb(H, D, C, 437, false, false, 0.5, {0,1})",
            (0, 0.5, 1),
        ),
        (
            "default_3_position_tumb(H, D, C, 541, false, nil, nil, nil, {0})",
            (-1, 0, 1),
        ),
        ("default_1_position_tumb(H, D, C, 331, 0.3, {0.3, 0.3})", (0.3,)),
        ("default_1_position_tumb(H, D, C, 127, nil, nil, {0})", (0, 1)),
        # `inversed_` swaps the click direction, never the positions.
        ("multiposition_switch_limited(H, D, C, 839, 3, 0.1, true)", (0, 0.1, 0.2)),
        ("default_button(H, D, C, 5, 0.2, {0, 0.2})", (0, 0.2)),
        ("springloaded_3_pos_tumb(H, D, C, C, 169, nil, nil, nil)", (-1, 0, 1)),
        (
            "radio_wheel_arc(H, D, C, 675, {-0.05,0.05},{0.0,0.2},0.5)",
            (0, 0.05, 0.1, 0.15, 0.2),
        ),
        # A top limit off the step grid is still where the control stops.
        (
            "default_3_position_tumb(H, D, C, 9, nil, nil, 0.2, {0,0.5})",
            (0, 0.2, 0.4, 0.5),
        ),
    ],
)
def test_discrete_values(gen: ModuleType, call: str, values: tuple[float, ...]) -> None:
    call = (
        call.replace("C,", "device_commands.Button_1,")
        .replace("D,", "devices.ELEC,")
        .replace("H,", '_("Hint"),')
    )
    (vr,) = _one(gen, call).value_ranges
    assert vr.values == values
    assert not vr.relative


def test_limited_axis_reads_its_limits_by_name(gen: ModuleType) -> None:
    el = _one(
        gen,
        'default_axis_limited(_("Throttle"), devices.ELEC, device_commands.Button_71, 0, '
        "0.0, 0.2, true, true, {-1, 1}, nil, nil, {0,0,90})",
    )
    (vr,) = el.value_ranges
    assert (vr.kind, vr.min, vr.max, vr.gain) == ("continuous", -1.0, 1.0, 0.2)


def test_button_axis_has_two_commands_and_two_args(gen: ModuleType) -> None:
    el = _one(
        gen,
        'default_button_axis(_("Lamp"), devices.ELEC, device_commands.Button_3, '
        "device_commands.Button_19, 134, 868, 1.0, 0.2, nil, nil, {0})",
    )
    assert (el.cmd_ids, el.args) == ([3003, 3019], [134, 868])
    button, axis = el.value_ranges
    assert (button.values, button.momentary) == ((0.0, 1.0), True)
    assert (axis.kind, axis.max) == ("continuous", 0.2)
    assert el.helper_args == ("1.0", "0.2", "nil", "nil", "{0}")


def test_double_wheel_is_a_stepped_wheel_and_a_lever(gen: ModuleType) -> None:
    el = _one(
        gen,
        'radio_wheel_double(_("Freq"), devices.ELEC, device_commands.Button_5, '
        "device_commands.Button_6, 748, 749, {-0.1, 0.1, 0.1})",
    )
    assert el.args == [748, 749]
    wheel, lever = el.value_ranges
    assert wheel.relative and len(wheel.values) == 11
    assert lever.kind == "continuous"


def test_moved_parameter_still_resolves_and_removed_one_is_unknown(
    gen: ModuleType,
) -> None:
    call = (
        'elements["X"] = default_axis_limited(_("K"), devices.ELEC, '
        "device_commands.Button_1, 7, {-1, 1}, 0.2)\n"
    )
    moved, _ = _scan(
        gen,
        call,
        "function default_axis_limited(hint_,device_,command_,arg_,arg_lim_,gain_)\nend\n",
    )
    assert moved["X"].value_ranges[0].min == -1.0
    removed, _ = _scan(
        gen,
        call,
        "function default_axis_limited(hint_,device_,command_,arg_,limits_,gain_)\nend\n",
    )
    assert removed["X"].value_ranges[0].kind == "unknown"


def test_undeclared_helper_is_unhandled(gen: ModuleType) -> None:
    handled, unhandled = _scan(
        gen,
        'elements["X"] = stick_button(_("B"), devices.ELEC, device_commands.Button_1, 5)\n',
    )
    assert not handled
    assert "unrecognised helper call" in unhandled[0].reason


def test_command_line_writes_the_named_aircraft(
    gen: ModuleType, tmp_path: Path
) -> None:
    (tmp_path / "devices.lua").write_text('devices["SPU_7"] = counter()\n')
    (tmp_path / "command_defs.lua").write_text(_COMMAND_DEFS)
    (tmp_path / "clickabledata.lua").write_text(
        _HELPERS + 'elements["N"] = default_2_position_tumb(_("Net"), devices.SPU_7, '
        "device_commands.Button_7, 551)\n"
    )
    out = tmp_path / "out.toml"
    argv = ["--aircraft", "Mi-8MT", "--scripts-dir", str(tmp_path), "--write"]
    assert gen.main([*argv, "--output", str(out), "--dcs-build", "1.2.3.4"]) == 0
    text = out.read_text(encoding="utf-8")
    assert "Source: Mods/aircraft/Mi-8MTV2/Cockpit/Scripts, DCS 1.2.3.4" in text
    assert "generate_effector_registry.py --aircraft Mi-8MT --write" in text
    assert tomllib.loads(text)["elements"]["N"]["cmds"] == [3007]


def test_default_output_is_named_for_the_dcs_type(gen: ModuleType) -> None:
    assert gen.MI_8MT.out_path.name == "mi-8mt.toml"
    assert gen.MI_24P.out_path.name == "mi-24p.toml"


def test_shipped_mi8_table_has_the_talk_triggers() -> None:
    path = _BODY_LAYER_ROOT / "config" / "effectors-raw" / "mi-8mt.toml"
    elements = tomllib.loads(path.read_text(encoding="utf-8"))["elements"]
    for name, arg in (("PTR-ARMS-L", 182), ("PTR-ARMS-R", 225)):
        assert elements[name]["device_name"] == "SPU_7"
        assert elements[name]["args"] == [arg, arg]
        assert elements[name]["arg_values"] == [1.0, 0.5]
