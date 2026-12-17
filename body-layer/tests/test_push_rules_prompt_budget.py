"""`body._push_rules` and the whisper prompt budget (`[[BL-B130]]`): when the
adapter answers that whisper will still drop words from its prompt, body-layer
prints a banner and queues the spoken action-file error -- the same loud
posture as a rejected rule -- and stays quiet when nothing is dropped."""

from __future__ import annotations

from pathlib import Path

import pytest

from belief.audio_client import PutRulesResult
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from body import RuleRuntime, _load_rules, _push_rules
from rules.actions import ActionContext
from rules.sandbox import RuleSandbox

_RULES_DIR = Path(__file__).resolve().parents[1] / "config" / "rules"


class _FakeAudioClient:
    def __init__(self, result: PutRulesResult) -> None:
        self._result = result

    def put_rules(
        self, version: str, rules: list[tuple[str, tuple[str, ...], str]]
    ) -> PutRulesResult:
        return self._result


def _runtime_and_console() -> tuple[RuleRuntime, CrewConsole]:
    console = CrewConsole(store=ContactStore())
    sandbox = RuleSandbox()
    ctx = ActionContext(console=console)
    rule_set = _load_rules(_RULES_DIR, sandbox, ctx)
    runtime = RuleRuntime(
        sandbox=sandbox, ctx=ctx, rules_dir=_RULES_DIR, rule_set=rule_set
    )
    return runtime, console


@pytest.mark.parametrize(
    ("truncated", "loud"),
    [((), False), (("Helicopter", "crew"), True)],
)
def test_prompt_overflow_is_reported_loudly(
    truncated: tuple[str, ...], loud: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    runtime, console = _runtime_and_console()
    console.action_file_error_pending = False
    result = PutRulesResult(
        version=runtime.rule_set.version,
        accepted=tuple(runtime.rule_set.rules),
        rejected=(),
        prompt_truncated=truncated,
    )
    _push_rules(runtime, _FakeAudioClient(result), console)  # type: ignore[arg-type]
    assert console.action_file_error_pending is loud
    err = capsys.readouterr().err
    assert ("WHISPER PROMPT OVER BUDGET" in err) is loud
    if loud:
        assert "Helicopter crew" in err
