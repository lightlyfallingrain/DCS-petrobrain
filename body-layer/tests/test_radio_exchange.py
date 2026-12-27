from wingbrain.radio_exchange import Reply, ReplyScheduler


def _scheduler(*, exchange_timeout_s: float = 30) -> ReplyScheduler:
    return ReplyScheduler(
        gap_s=2,
        reply_timeout_s=3,
        playback_timeout_s=5,
        exchange_timeout_s=exchange_timeout_s,
    )


def _ready(_: int) -> bool:
    return True


def test_scheduled_replies_use_numeric_order_and_playback_end_gap() -> None:
    scheduler = _scheduler()
    scheduler.start(0, [4, 2, 3], frozenset({2, 3, 4}))
    first = scheduler.poll(0, _ready)
    assert first == Reply(1, 2, True)
    scheduler.mark_transmitted(first)
    assert scheduler.poll(2, _ready) is None
    scheduler.complete(first, 3)
    assert scheduler.poll(4.99, _ready) is None
    second = scheduler.poll(5, _ready)
    assert second == Reply(1, 3, False)
    scheduler.complete(second, 5, transmitted=True)
    assert scheduler.poll(7, _ready) == Reply(1, 4, False)


def test_busy_two_replies_last_after_three_reads_back_and_four_confirms() -> None:
    scheduler = _scheduler()
    scheduler.start(0, [2, 3, 4], frozenset({2, 3, 4}))
    ready = {3, 4}
    assert scheduler.poll(0, ready.__contains__) is None
    assert scheduler.poll(2.99, ready.__contains__) is None
    ready.add(2)
    third = scheduler.poll(3.1, ready.__contains__)
    assert third == Reply(1, 3, True)
    scheduler.complete(third, 4, transmitted=True)
    fourth = scheduler.poll(6, ready.__contains__)
    assert fourth == Reply(1, 4, False)
    scheduler.complete(fourth, 7, transmitted=True)
    assert scheduler.poll(8.99, ready.__contains__) is None
    assert scheduler.poll(9, ready.__contains__) == Reply(1, 2, False)


def test_ready_member_replies_on_first_poll_even_after_nominal_deadline() -> None:
    scheduler = _scheduler()
    scheduler.start(0, [2, 3], frozenset({2, 3}))
    first = scheduler.poll(3.1, _ready)
    assert first == Reply(1, 2, True)
    scheduler.complete(first, 4, transmitted=True)
    assert scheduler.poll(9.1, _ready) == Reply(1, 3, False)


def test_wingman_who_missed_the_call_never_replies_late() -> None:
    scheduler = _scheduler()
    scheduler.start(0, [2, 3], frozenset({3}))
    assert scheduler.poll(0, _ready) is None
    third = scheduler.poll(3, _ready)
    assert third == Reply(1, 3, True)
    scheduler.complete(third, 4, transmitted=True)
    assert scheduler.poll(6, _ready) is None


def test_check_in_and_first_late_command_reply() -> None:
    scheduler = _scheduler()
    scheduler.start(0, [2], frozenset({2}), check_in=True)
    check_in = scheduler.poll(0, _ready)
    assert check_in == Reply(1, 2, False)
    scheduler.complete(check_in, 1, transmitted=True)
    scheduler.start(2, [2, 3], frozenset({2, 3}))
    assert scheduler.poll(5, lambda _: False) is None
    assert scheduler.poll(8, lambda member: member == 2) == Reply(2, 2, True)


def test_failed_transport_does_not_consume_first_full_readback() -> None:
    scheduler = _scheduler()
    scheduler.start(0, [2, 3], frozenset({2, 3}))
    first = scheduler.poll(0, _ready)
    assert first == Reply(1, 2, True)
    scheduler.complete(first, 1)
    assert scheduler.poll(1, _ready) == Reply(1, 3, True)


def test_transmitted_line_without_playback_event_times_out() -> None:
    scheduler = _scheduler()
    scheduler.start(0, [2, 3], frozenset({2, 3}))
    first = scheduler.poll(0, _ready)
    assert first == Reply(1, 2, True)
    scheduler.mark_transmitted(first)
    assert scheduler.poll(4.99, _ready) is None
    assert scheduler.poll(5, _ready) is None
    assert scheduler.poll(7, _ready) == Reply(1, 3, False)


def test_new_exchange_invalidates_old_reply_but_waits_for_completion() -> None:
    scheduler = _scheduler()
    scheduler.start(0, [2, 3], frozenset({2, 3}))
    old = scheduler.poll(0, _ready)
    assert old == Reply(1, 2, True)
    assert scheduler.is_current(old, 0)
    scheduler.start(1, [4], frozenset({4}))
    assert not scheduler.is_current(old, 1)
    assert scheduler.poll(2, _ready) is None
    scheduler.complete(old, 3, transmitted=True)
    new = scheduler.poll(3, _ready)
    assert new == Reply(2, 4, True)
    scheduler.complete(old, 4, transmitted=True)
    assert scheduler.is_current(new, 4)


def test_expired_or_cancelled_exchange_has_no_further_replies() -> None:
    scheduler = _scheduler(exchange_timeout_s=4)
    scheduler.start(0, [2, 3], frozenset({2, 3}))
    expired = scheduler.poll(0, _ready)
    assert expired == Reply(1, 2, True)
    assert not scheduler.is_current(expired, 4)
    assert scheduler.poll(5, _ready) is None
    scheduler.start(6, [2, 3], frozenset({2, 3}))
    cancelled = scheduler.poll(6, _ready)
    assert cancelled == Reply(2, 2, True)
    scheduler.cancel()
    assert not scheduler.is_current(cancelled, 6)
    scheduler.complete(cancelled, 7, transmitted=True)
    assert scheduler.poll(7, _ready) is None


def test_each_distinct_readback_is_full_once_per_exchange() -> None:
    scheduler = _scheduler()
    scheduler.start(
        0,
        [2, 3, 4],
        frozenset({2, 3, 4}),
        readbacks={2: ("Engaging.",), 3: ("No contact.",), 4: ("Engaging.",)},
    )
    two = scheduler.poll(0, _ready)
    assert two == Reply(1, 2, True)
    scheduler.complete(two, 1, transmitted=True)
    three = scheduler.poll(3, _ready)
    assert three == Reply(1, 3, True)
    scheduler.complete(three, 4, transmitted=True)
    assert scheduler.poll(6, _ready) == Reply(1, 4, False)
