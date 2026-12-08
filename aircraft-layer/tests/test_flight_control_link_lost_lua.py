"""BL-B154 amendment 11, D11-1 (`plans/flight-law-one-law/plan.md`, 1.21): a take with no
`flight_lease` for `link_lost_handback_s` (5 s) hands back through `release_take`, reason
`"link_lost"`, under today's law and the one law alike.

Every driver here sets `harness_link_up = false`, so the only leases are the ones it sends.
"""

from __future__ import annotations

import test_flight_control_lua as module
import test_flight_control_one_law_seam as seam

#: A take at 200 km/h with a `report(tag, t)` helper (the one-law seam's fake law, which today's
#: law ignores unless the flag patch is applied).
_PRELUDE = seam._NEW_MODULES + seam._FAKE_ONE_LAW + "harness_link_up = false\n"

_LEASE = '\'{"op":"flight_lease","epoch":1}\''


def _reports(driver: str, *, one_law: bool) -> dict[str, list[str]]:
    patches = seam._ONE_LAW_ARMED if one_law else None
    lines = module._run(_PRELUDE + driver, patches=patches)
    out: dict[str, list[str]] = {}
    for line in lines:
        tag, _, rest = line.partition(" ")
        if tag.startswith("R"):
            out[tag] = rest.split(" ", 3)
    return out


def _status(reports: dict[str, list[str]], tag: str) -> str:
    return reports[tag][3]


#: Lease at 0.0, take at 0.0, then frames every 0.05 s; the lease is refreshed with every frame
#: up to `stop` and never after.
_LEASE_UNTIL = """
ias_mps = 200.0 / 3.6
flight_control.handle_flight_lease_command({lease}, 0.0)
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
local function frames(from_i, to_i, stop)
    for i = from_i, to_i do
        local t = i * 0.05
        if t <= stop then flight_control.handle_flight_lease_command({lease}, t) end
        flight_control.run_flight_control(t)
    end
end
"""


def _lease_until(stop: float, tail: str) -> str:
    return _LEASE_UNTIL.format(lease=_LEASE) + f"local STOP = {stop}\n" + tail


class TestLinkLostHandsBack:
    def test_a_refreshed_lease_stays_active_past_five_seconds(self) -> None:
        for one_law in (False, True):
            out = _reports(
                _lease_until(1000.0, 'frames(1, 200, STOP)\nreport("R1", 10.0)\n'),
                one_law=one_law,
            )
            status = _status(out, "R1")
            assert module._field(status, "fc_mode") == "active", one_law
            assert module._field(status, "fc_law_kind") == (
                "one" if one_law else "rules"
            )

    def test_a_stopped_lease_hands_back_after_five_seconds_and_not_before(
        self,
    ) -> None:
        """Lease last seen at 1.0 s: still active at 6.0 s (exactly 5 s old), handed back on
        the next frame, 6.05 s, with `link_lost` and the law cleared."""
        tail = """
frames(1, 119, STOP)
flight_control.run_flight_control(6.0)
report("R1", 6.0)
flight_control.run_flight_control(6.05)
report("R2", 6.05)
"""
        for one_law in (False, True):
            out = _reports(_lease_until(1.0, tail), one_law=one_law)
            before, after = _status(out, "R1"), _status(out, "R2")
            assert module._field(before, "fc_mode") == "active", one_law
            assert module._field(before, "fc_law_kind") == (
                "one" if one_law else "rules"
            )
            assert module._field(after, "fc_mode") == "off", one_law
            assert module._field(after, "fc_release_reason") == "link_lost"
            assert module._field(after, "fc_law_kind") is None

    def test_the_hand_back_stops_writing(self) -> None:
        tail = """
frames(1, 119, STOP)
flight_control.run_flight_control(6.0)
written = {}
flight_control.run_flight_control(6.05)
flight_control.run_flight_control(6.10)
print("W " .. tostring(written[2001] == nil and written[2087] == nil))
"""
        lines = module._run(_PRELUDE + _lease_until(1.0, tail))
        assert "W true" in lines

    def test_a_take_with_no_lease_ever_seen_hands_back(self) -> None:
        """A voice take needs no lease to start; with none ever seen it is handed back on its
        first ordinary active frame."""
        driver = """
ias_mps = 200.0 / 3.6
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.05)
report("R1", 0.05)
flight_control.run_flight_control(0.10)
report("R2", 0.10)
"""
        for one_law in (False, True):
            out = _reports(driver, one_law=one_law)
            assert module._field(_status(out, "R1"), "fc_mode") == "active", one_law
            after = _status(out, "R2")
            assert module._field(after, "fc_mode") == "off", one_law
            assert module._field(after, "fc_release_reason") == "link_lost"


class TestLinkLostHandbackBound:
    def test_an_in_bounds_value_is_applied(self) -> None:
        """10 s sent in the lease: active at 10.95 s after a lease at 1.0 s, off past 11.0 s."""
        lease10 = (
            '\'{"op":"flight_lease","epoch":1,"limits":{"link_lost_handback_s":10.0}}\''
        )
        driver = f"""
ias_mps = 200.0 / 3.6
flight_control.handle_flight_lease_command({lease10}, 0.0)
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
for i = 1, 20 do
    flight_control.handle_flight_lease_command({lease10}, i * 0.05)
    flight_control.run_flight_control(i * 0.05)
end
for i = 21, 219 do flight_control.run_flight_control(i * 0.05) end
report("R1", 10.95)
flight_control.run_flight_control(11.05)
report("R2", 11.05)
"""
        out = _reports(driver, one_law=False)
        assert module._field(_status(out, "R1"), "fc_mode") == "active"
        after = _status(out, "R2")
        assert module._field(after, "fc_mode") == "off"
        assert module._field(after, "fc_release_reason") == "link_lost"

    def test_an_out_of_bounds_value_rejects_the_whole_lease(self) -> None:
        """1 s and 31 s lie outside 2..30: the lease carrying either is rejected whole
        (`AC-B14`), so it neither sets the value nor refreshes the clock -- the 5 s default
        still counts from the last good lease at 0.0 s."""
        for bad in ("1.0", "31.0"):
            bad_lease = (
                '\'{"op":"flight_lease","epoch":1,'
                f'"limits":{{"link_lost_handback_s":{bad}}}}}\''
            )
            driver = f"""
ias_mps = 200.0 / 3.6
flight_control.handle_flight_lease_command({_LEASE}, 0.0)
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
for i = 1, 99 do
    flight_control.handle_flight_lease_command({bad_lease}, i * 0.05)
    flight_control.run_flight_control(i * 0.05)
end
report("R1", 4.95)
for i = 100, 101 do
    flight_control.handle_flight_lease_command({bad_lease}, i * 0.05)
    flight_control.run_flight_control(i * 0.05)
end
report("R2", 5.05)
"""
            out = _reports(driver, one_law=False)
            # 1 s applied would have handed back by 4.95 s; rejected, it is still active.
            assert module._field(_status(out, "R1"), "fc_mode") == "active", bad
            # 31 s applied, or the clock refreshed, would keep it active at 5.05 s.
            after = _status(out, "R2")
            assert module._field(after, "fc_mode") == "off", bad
            assert module._field(after, "fc_release_reason") == "link_lost"
