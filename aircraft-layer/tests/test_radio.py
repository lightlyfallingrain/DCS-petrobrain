from collector.radio_cache import RadioCache
from schema.radio import RadioPath, RadioReceivePath, RadioState, resolve_radio

_COCKPIT = {
    "radio_aircraft": "Mi-24P",
    "pilot_source": 0.0,
    "operator_source": 0.4,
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
