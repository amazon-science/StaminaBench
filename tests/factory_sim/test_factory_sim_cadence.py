"""Cadence: deferred jobs, the release queue and its order, the point of the tick at which it empties, and a cancel of
a deferred job, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_deferred_jobs_go_on_after_the_commands_before_the_wakeups():
    spec = spec_of(stations=(1, 1), wake_first=False,
                   features={"cadence": {"period": 3, "pick": "FIFO", "point": "COMMANDS"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,W2,A1
        RELEASE at=1 name=bbb prio=2 route=A1
        RELEASE at=2 name=ccc prio=8 route=A1
        RELEASE at=3 name=ddd prio=5 route=B1
    """)
    # 0 is a multiple of 3, so aaa moves at once. bbb (tick 1) and ccc (tick 2) are deferred until ⌈t / 3⌉ × 3 = 3.
    # At 3 the commands step comes before the wakeups step: ddd (tick 3, a multiple) enters B at once, then, right
    # after the commands, bbb and ccc leave the release queue in creation order, and only then aaa's cure ends
    # (W2 taken at 1) and it enters A behind them.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 RELEASE bbb", "1 DEFER bbb 3",
        "2 RELEASE ccc", "2 DEFER ccc 3",
        "3 RELEASE ddd", "3 QUEUE ddd B", "3 LAUNCH bbb", "3 QUEUE bbb A", "3 LAUNCH ccc", "3 QUEUE ccc A",
        "3 WAKE aaa", "3 QUEUE aaa A", "3 START bbb A1", "3 START ddd B1",
        "4 FINISH bbb A1", "4 DONE bbb", "4 FINISH ddd B1", "4 DONE ddd", "4 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc", "5 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 2 2", "JOB bbb DONE 4 1 0", "JOB ccc DONE 5 1 1", "JOB ddd DONE 4 1 0",
        "MACHINE A1 4 4", "MACHINE B1 1 1",
    ]


def test_most_urgent_first_at_the_start_of_the_tick_and_cancel_of_a_deferred_job():
    spec = spec_of(stations=(1,), urgent="LOW", features={
        "cancel": {"mode": "NOW"}, "cadence": {"period": 4, "pick": "PRIORITY", "point": "START"}})
    out = run(spec, """
        RELEASE at=1 name=aaa prio=6 route=A1
        RELEASE at=2 name=bbb prio=3 route=A1
        RELEASE at=3 name=ccc prio=3 route=A2
        RELEASE at=3 name=ddd prio=9 route=A1
        CANCEL at=3 name=ddd
        CANCEL at=4 name=aaa
    """)
    # All four are deferred until 4. ddd is cancelled at once at 3 and leaves the release queue. At the start of tick
    # 4, before the completion step, the most urgent go first (a smaller number is more urgent): bbb and ccc tie at 3
    # and go in release-queue order, then aaa. The CANCEL of aaa at 4 comes after that, so it finds aaa queued.
    assert out == [
        "1 RELEASE aaa", "1 DEFER aaa 4", "2 RELEASE bbb", "2 DEFER bbb 4",
        "3 RELEASE ccc", "3 DEFER ccc 4", "3 RELEASE ddd", "3 DEFER ddd 4", "3 CANCELLED ddd",
        "4 LAUNCH bbb", "4 QUEUE bbb A", "4 LAUNCH ccc", "4 QUEUE ccc A", "4 LAUNCH aaa", "4 QUEUE aaa A",
        "4 CANCELLED aaa", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb", "5 START ccc A1",
        "7 FINISH ccc A1", "7 DONE ccc",
        "END 7", "JOB aaa CANCELLED 4 0 0", "JOB bbb DONE 5 1 0", "JOB ccc DONE 7 2 1", "JOB ddd CANCELLED 3 0 0",
        "MACHINE A1 3 2",
    ]


def test_wakeups_before_commands_release_at_a_multiple_and_cancel_before_the_launch():
    spec = spec_of(stations=(1, 1), wake_first=True, transfer=1, features={
        "cancel": {"mode": "NOW"}, "cadence": {"period": 2, "pick": "FIFO", "point": "COMMANDS"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B1,A1
        RELEASE at=1 name=bbb prio=5 route=A1
        RELEASE at=1 name=ccc prio=5 route=A1
        RELEASE at=1 name=ddd prio=5 route=A2
        RELEASE at=2 name=eee prio=5 route=A1
        CANCEL at=2 name=ccc
    """)
    # bbb, ccc and ddd are deferred until ⌈1 / 2⌉ × 2 = 2. At 2 the wakeups step comes first: aaa's move ends and it
    # enters A. Then the commands: eee (tick 2, a multiple) enters A at once, and ccc is cancelled while deferred.
    # Right after the commands, bbb and ddd leave the release queue in creation order; they have not started an
    # operation, so they enter A without a move. A deferred job's queue time does not grow: bbb waits in A at 2 and
    # 3 only.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 START aaa B1",
        "1 FINISH aaa B1", "1 WAIT aaa MOVE", "1 RELEASE bbb", "1 DEFER bbb 2", "1 RELEASE ccc", "1 DEFER ccc 2",
        "1 RELEASE ddd", "1 DEFER ddd 2",
        "2 WAKE aaa", "2 QUEUE aaa A", "2 RELEASE eee", "2 QUEUE eee A", "2 CANCELLED ccc", "2 LAUNCH bbb",
        "2 QUEUE bbb A", "2 LAUNCH ddd", "2 QUEUE ddd A", "2 START aaa A1",
        "3 FINISH aaa A1", "3 DONE aaa", "3 START eee A1",
        "4 FINISH eee A1", "4 DONE eee", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb", "5 START ddd A1",
        "7 FINISH ddd A1", "7 DONE ddd",
        "END 7", "JOB aaa DONE 3 2 0", "JOB bbb DONE 5 1 2", "JOB ccc CANCELLED 2 0 0", "JOB ddd DONE 7 2 3",
        "JOB eee DONE 4 1 1", "MACHINE A1 5 4", "MACHINE B1 1 1",
    ]


def test_launch_at_the_start_of_the_tick_comes_before_the_completion_step():
    spec = spec_of(stations=(1, 1), wake_first=False, features={
        "cadence": {"period": 3, "pick": "PRIORITY", "point": "START"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B3,A1
        RELEASE at=1 name=bbb prio=2 route=A1
        RELEASE at=2 name=ccc prio=7 route=A1
    """)
    # bbb and ccc are deferred until 3. At the start of tick 3, before the completion step, ccc (7, more urgent) goes
    # on before bbb, and both enter A. Only then aaa ends its operation on B1 and enters A, behind them.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 START aaa B1",
        "1 RELEASE bbb", "1 DEFER bbb 3",
        "2 RELEASE ccc", "2 DEFER ccc 3",
        "3 LAUNCH ccc", "3 QUEUE ccc A", "3 LAUNCH bbb", "3 QUEUE bbb A", "3 FINISH aaa B1", "3 QUEUE aaa A",
        "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb", "5 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 4 2", "JOB bbb DONE 5 1 1", "JOB ccc DONE 4 1 0", "MACHINE A1 3 3",
        "MACHINE B1 3 1",
    ]


def test_cadence_smoke_and_witnesses():
    smoke(["cadence", "conwip", "kanban", "fixtures", "cancel", "setups"], n_specs=12, n_workloads=12)
    found = witnessed_changes("cadence", n_specs=10)
    assert found.get("add", 0) >= 8, found
    for prefix in ("The release period", "The deferred jobs", "The release queue"):
        assert sum(v for k, v in found.items() if k.startswith(prefix)) >= 7, (prefix, found)
