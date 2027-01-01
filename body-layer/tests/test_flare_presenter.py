from threading import Event

import pytest

from perception.wingman_source import FLARE_LIFETIME_S
from wingbrain.flare_presenter import FlarePresenter


@pytest.mark.parametrize("expire_sim", [True, False])
def test_presenter_drops_waiting_cue_after_its_deadline(expire_sim: bool) -> None:
    wall, sim = 0.0, 100.0
    started, release, latest_sent = Event(), Event(), Event()
    calls: list[object] = []

    def post(message: dict[str, object]) -> None:
        key = message["goal_id"]
        calls.append(key)
        if key == 1:
            started.set()
            release.wait(2)
        elif key == 3:
            latest_sent.set()

    presenter = FlarePresenter(post, lambda: sim, clock=lambda: wall)
    presenter.open()
    try:
        assert presenter.submit({"goal_id": 1})
        assert started.wait(1)
        assert presenter.submit({"goal_id": 2})
        if expire_sim:
            sim += FLARE_LIFETIME_S
        else:
            wall += 1.0
        assert presenter.submit({"goal_id": 3})
        release.set()
        assert latest_sent.wait(1)
        assert calls == [1, 3]
    finally:
        presenter.close()
        release.set()
        presenter._thread.join(1)


def test_close_discards_pending_even_with_blocked_presentation() -> None:
    started, release, completed = Event(), Event(), Event()
    calls: list[object] = []

    def post(message: dict[str, object]) -> None:
        calls.append(message["goal_id"])
        started.set()
        release.wait(2)
        completed.set()

    presenter = FlarePresenter(post, lambda: 100.0)
    presenter.open()
    try:
        assert presenter.submit({"goal_id": 1})
        assert started.wait(1)
        for key in range(2, 6):
            assert presenter.submit({"goal_id": key})
        assert not presenter.submit({"goal_id": 6})
        presenter.close()
        assert not completed.is_set()
        assert not presenter.submit({"goal_id": 7})
    finally:
        presenter.close()
        release.set()
        presenter._thread.join(1)
    assert not presenter._thread.is_alive()
    assert calls == [1]
