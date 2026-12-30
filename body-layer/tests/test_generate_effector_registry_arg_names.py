"""`tools/generate_effector_registry.py` on a module with its helpers and its
argument names in separate files (the Gazelle, BL-22). DCS World video game
add-on. The Lua here is synthetic, in the shapes the installed module uses."""

from __future__ import annotations

import importlib.util
import sys
import tomllib
from pathlib import Path
from types import ModuleType

import pytest

_BODY_LAYER_ROOT = Path(__file__).resolve().parent.parent

_COMMAND_DEFS = """
Keys =
{
    PlaneFonar = 71,
}

start_command   = 3000
device_commands =
{
    Button_1  = start_command + 1;
    Button_2  = start_command + 2;
    Button_9  = start_command + 9;
    }
"""

_ARG_NAMES = """
arg_int =
{
    TA_PITOT=1,
    WP1_OnOff = 354, -- switch
    Volume = 68,
    Volume_Push = 452,
    Twice = 172,
    Twice = 575,
    Same = 5,
    Same = 5,
    ARG_MAX,
}"""

_HELPERS = """
function default_2_position_tumb(hint_, device_, command_, arg_)
end
function default_3_position_tumb(hint_,device_,command_,arg_,cycled_,inversed_)
end
function default_animated_lever(hint_,device_,command_,arg_,animation_speed_,arg_lim_)
end
function default_button_axis(hint_, device_,command_1, command_2, arg_1, arg_2, limit_1, limit_2)
end
function default_button_tumb(hint_, device_, command1_, command2_, arg_,style)
end
"""


@pytest.fixture(scope="module")
def gen() -> ModuleType:
    path = _BODY_LAYER_ROOT / "tools" / "generate_effector_registry.py"
    spec = importlib.util.spec_from_file_location("generate_effector_registry", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["generate_effector_registry"] = module
    spec.loader.exec_module(module)
    return module


def _run(gen: ModuleType, tmp_path: Path, calls: str) -> tuple[int, Path]:
    files = {
        "devices.lua": 'devices["WEAPONS"] = counter()\n',
        "command_defs.lua": _COMMAND_DEFS,
        "arg_int.lua": _ARG_NAMES,
        "clickable_defs.lua": _HELPERS,
        "clickabledata.lua": "elements = {}\n" + calls,
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    out = tmp_path / "out.toml"
    argv = ["--aircraft", "SA342", "--scripts-dir", str(tmp_path), "--write"]
    return gen.main([*argv, "--output", str(out), "--dcs-build", "1.2.3.4"]), out


def test_offset_command_table(gen: ModuleType) -> None:
    tables = gen.parse_command_defs(_COMMAND_DEFS)
    assert tables == {
        "device_commands": {"Button_1": 3001, "Button_2": 3002, "Button_9": 3009}
    }


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ("start_command + 9", "3009", "CommandDefsParseError"),
        ("start_command + 9", "other + 9", "CommandDefsParseError"),
        ("Button_9 ", "Button_2 ", "DuplicateNameError"),
    ],
    ids=["mixed-entry", "unknown-start", "repeated-name"],
)
def test_offset_command_table_fails_closed(
    gen: ModuleType, old: str, new: str, error: str
) -> None:
    assert old in _COMMAND_DEFS
    with pytest.raises(getattr(gen, error)):
        gen.parse_command_defs(_COMMAND_DEFS.replace(old, new))


def test_arg_names(gen: ModuleType) -> None:
    names = gen.parse_arg_names(gen._strip_lua_comments(_ARG_NAMES))
    assert names["WP1_OnOff"] == 354
    assert names["Same"] == 5
    assert names["Twice"] is None
    assert "ARG_MAX" not in names


@pytest.mark.parametrize("text", ["other = { A = 1 }", "arg_int = { A = B + 1 }"])
def test_unreadable_arg_names_are_fatal(gen: ModuleType, text: str) -> None:
    with pytest.raises(gen.ArgNamesParseError):
        gen.parse_arg_names(text)


def test_command_line_resolves_names_across_files(
    gen: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _run(
        gen,
        tmp_path,
        'elements["SW"] = default_3_position_tumb(_("Switch"),devices.WEAPONS, '
        "device_commands.Button_1,arg_int.WP1_OnOff,false,true)\n"
        'elements["VOL"] = default_button_axis(_("Volume"), devices.WEAPONS,'
        "device_commands.Button_2, device_commands.Button_9, arg_int.Volume_Push, "
        "arg_int.Volume, 1, 1)\n"
        'elements["LEVER"] = default_animated_lever(_("Lever"),devices.WEAPONS,'
        "device_commands.Button_1,172, 1)\n"
        'elements["ROCKER"] = default_button_tumb(_("Rocker"),devices.WEAPONS, '
        "device_commands.Button_1, device_commands.Button_2,arg_int.Same,2)\n"
        'elements["NO-ARG"] = default_2_position_tumb(_("Sight"),devices.WEAPONS, '
        "device_commands.Button_1,arg_int.Undefined)\n",
    )
    assert code == 0
    text = out.read_text(encoding="utf-8")
    assert "Source: Mods/aircraft/SA342/Cockpit, DCS 1.2.3.4" in text
    for name in ("arg_int.lua", "clickable_defs.lua"):
        assert name in text.split("Inputs (sha256)")[1].split("\n")[0]
    elements = tomllib.loads(text)["elements"]
    assert elements["SW"]["args"] == [354]
    assert elements["SW"]["values"][0]["values"] == [-1.0, 0.0, 1.0]
    assert elements["VOL"]["cmds"] == [3002, 3009]
    assert elements["VOL"]["args"] == [452, 68]
    assert elements["LEVER"]["values"][0]["values"] == [0.0, 1.0]
    push, latch = elements["ROCKER"]["values"]
    assert (push["values"], push["momentary"]) == ([-1.0, 0.0], True)
    assert (latch["values"], latch["momentary"]) == ([0.0, 1.0], False)
    assert elements["NO-ARG"]["args"] == []
    assert "no draw argument in the module's own files: NO-ARG" in (
        capsys.readouterr().out
    )


def test_contradictory_arg_name_is_unhandled(
    gen: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _run(
        gen,
        tmp_path,
        'elements["X"] = default_2_position_tumb(_("X"),devices.WEAPONS, '
        "device_commands.Button_1,arg_int.Twice)\n",
    )
    assert code == 2
    assert not out.exists()
    assert "arg_int.Twice is given two numbers" in capsys.readouterr().out


def test_shipped_gazelle_table_has_the_radio_volumes() -> None:
    path = _BODY_LAYER_ROOT / "config" / "effectors-raw" / "sa342.toml"
    elements = tomllib.loads(path.read_text(encoding="utf-8"))["elements"]
    volumes = {n: elements[f"{n}-PTR"]["args"][1] for n in ("IC1-VHF", "IC1-UHF")}
    volumes |= {n: elements[f"{n}-PTR"]["args"][1] for n in ("IC1-FM1", "IC2-VHF")}
    assert volumes == {"IC1-VHF": 68, "IC1-UHF": 69, "IC1-FM1": 70, "IC2-VHF": 79}
