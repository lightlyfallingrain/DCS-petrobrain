from collector.radio_cache import RadioCache
from schema.radio import RadioPath, RadioReceivePath, RadioState, resolve_radio

_COCKPIT = {
    "radio_aircraft": "Mi-24P",
    "pilot_source": 0.0,
    "operator_source": 0.4,
    "pilot_ics": 0.0,
    "operator_ics": 0.0,
    "pilot_volume": 0.8,
    "operator_volume": 0.5,
    "r863_hz": 125_000_000,
    "r863_power": 1.0,
    "r863_volume": 0.5,
    "r828_hz": 44_000_000,
    "r828_power": 1.0,
    "r828_volume": 0.5,
}


def test_mi24_seats_choose_locally_with_shared_device_tuning() -> None:
    pilot = resolve_radio({**_COCKPIT, "seat": "pilot"})
    operator = resolve_radio({**_COCKPIT, "seat": "operator"})
    assert pilot == RadioState(
        RadioPath("R-863", 125_000_000), RadioReceivePath("R-863", 125_000_000, 0.4)
    )
    assert operator == RadioState(
        RadioPath("R-828", 44_000_000), RadioReceivePath("R-828", 44_000_000, 0.25)
    )
    same_radio = resolve_radio({**_COCKPIT, "seat": "operator", "operator_source": 0})
    assert same_radio.transmit == pilot.transmit
    assert same_radio.receive == RadioReceivePath("R-863", 125_000_000, 0.25)


def test_power_and_frequency_required_but_volume_does_not_block_tx() -> None:
    sample = {**_COCKPIT, "seat": "pilot"}
    assert resolve_radio({**sample, "r863_power": 0}) == RadioState()
    assert resolve_radio({**sample, "r863_hz": None}) == RadioState()
    assert (
        resolve_radio(sample).transmit
        == resolve_radio({**sample, "pilot_volume": 0}).transmit
    )


def test_cache_fails_closed_when_missing_or_mismatched() -> None:
    cache = RadioCache()
    assert not cache.gate_state(125_000_000).gate_open
    cache.push(resolve_radio({**_COCKPIT, "seat": "pilot"}))
    assert cache.gate_state(125_001_000) == (True, 0.4)
    assert not cache.gate_state(125_001_001).gate_open
    cache.clear()
    assert not cache.gate_state(125_000_000).gate_open


def test_selected_seat_ics_or_unsupported_source_disconnects_radio() -> None:
    for seat in ("pilot", "operator"):
        for ics in (1, 0.5, None):
            assert (
                resolve_radio({**_COCKPIT, "seat": seat, f"{seat}_ics": ics})
                == RadioState()
            )
        assert (
            resolve_radio({**_COCKPIT, "seat": seat, f"{seat}_source": 0.2})
            == RadioState()
        )
        other = "operator" if seat == "pilot" else "pilot"
        sample = {**_COCKPIT, "seat": seat}
        assert resolve_radio(sample) == resolve_radio({**sample, f"{other}_ics": 1})


def test_only_the_selected_radio_frequency_determines_the_path() -> None:
    sample = {**_COCKPIT, "seat": "pilot", "r828_hz": _COCKPIT["r863_hz"]}
    initial = resolve_radio(sample)
    assert resolve_radio({**sample, "r828_hz": 44_000_000}) == initial
    switched = resolve_radio({**sample, "pilot_source": 0.4})
    assert switched.transmit == RadioPath("R-828", 125_000_000)
    assert resolve_radio(
        {**sample, "pilot_source": 0.4, "r828_hz": 43_000_000}
    ).transmit == RadioPath("R-828", 43_000_000)


def test_session_awaits_first_sample_but_never_restores_cleared_state() -> None:
    cache = RadioCache()
    assert cache.snapshot.bootstrap_after is None
    cache.begin_session()
    assert cache.snapshot.bootstrap_after == 0.0
    cache.push(resolve_radio({**_COCKPIT, "seat": "pilot"}))
    assert cache.snapshot.bootstrap_after is None
    assert cache.gate_state(125_000_000).gate_open
    cache.clear()
    assert cache.snapshot.bootstrap_after is None
    cache.begin_session()
    assert cache.snapshot.bootstrap_after is not None
    assert cache.snapshot.bootstrap_after > 0
    assert not cache.gate_state(125_000_000).gate_open
    cache.push(RadioState())
    assert cache.snapshot.bootstrap_after is None
