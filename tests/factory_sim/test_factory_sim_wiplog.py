"""The WIP log on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

CURE = """
    RELEASE at=0 name=aaa prio=5 route=A1,W2,A1
    RELEASE at=0 name=bbb prio=5 route=A2
"""
# aaa runs on A1 in tick 0, cures from 1 to 3 and runs again in tick 3; bbb runs in ticks 1 and 2 and is done at 3.
CURE_JOBS = ["END 4", "JOB aaa DONE 4 2 0", "JOB bbb DONE 3 2 1", "MACHINE A1 4 3"]


def wip_spec(period, point, repeat, stations=(1,), wake_first=True, **features):
    return spec_of(stations=stations, wake_first=wake_first,
                   features={**features, "wiplog": {"period": period, "point": point, "repeat": repeat}})


def test_line_before_the_dispatch_step():
    # At 0, before the dispatch step, both jobs are queued; at 2 bbb is busy and aaa cures. No line at 4: the
    # simulation ends at the end check of tick 4.
    out = run(wip_spec(2, "DISPATCH", "ALWAYS"), CURE)
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 WIP 2 0 0 0", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1",
        "2 WIP 0 1 1 0",
        "3 FINISH bbb A1", "3 DONE bbb", "3 WAKE aaa", "3 QUEUE aaa A", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa",
    ] + CURE_JOBS


def test_line_at_the_end_of_the_run_step():
    # At the end of run step 0, aaa has started and bbb is still queued.
    out = run(wip_spec(2, "RUN", "ALWAYS"), CURE)
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 WIP 1 1 0 0",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1",
        "2 WIP 0 1 1 0",
        "3 FINISH bbb A1", "3 DONE bbb", "3 WAKE aaa", "3 QUEUE aaa A", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa",
    ] + CURE_JOBS


def test_line_after_the_wakeups_when_they_come_second():
    # The commands step comes first, so the line comes after the wakeups step: at 3, after aaa woke and entered
    # the queue, and after bbb was done in the completion step.
    out = run(wip_spec(3, "DISPATCH", "ALWAYS", wake_first=False), CURE)
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 WIP 2 0 0 0", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 WAKE aaa", "3 QUEUE aaa A", "3 WIP 1 0 0 1", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa",
    ] + CURE_JOBS


def test_unchanged_counts_are_left_out_and_held_jobs_count():
    spec = wip_spec(2, "RUN", "CHANGED", hold={"queued": "LEAVE", "busy": "FINISH", "free_to": "TAIL"})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A1
        HOLD at=0 name=bbb
        FREE at=4 name=bbb
    """)
    # The line has the field held (hold is on). At the end of run step 0: aaa busy, bbb held. At 2 the counts are
    # the same, so there is no line. At 4: bbb busy, aaa ended.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 HELD bbb", "0 START aaa A1",
        "0 WIP 0 1 0 1 0",
        "3 FINISH aaa A1", "3 DONE aaa",
        "4 FREED bbb", "4 QUEUE bbb A", "4 START bbb A1", "4 WIP 0 1 0 0 1",
        "5 FINISH bbb A1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 5 1 0", "MACHINE A1 4 2",
    ]


def test_blocked_and_deferred_fields():
    spec = wip_spec(1, "DISPATCH", "ALWAYS", stations=(1, 1), buffers={"caps": [1, 1], "order": "FIFO"},
                    cadence={"period": 2, "pick": "FIFO", "point": "COMMANDS"})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=1 name=ccc prio=5 route=B1
    """)
    # Fields: queued, busy, waiting, blocked, deferred, ended. At 0 bbb is blocked for A, which aaa fills. At 1 aaa,
    # done on A1, is queued at B, and ccc is deferred to 2; bbb is unblocked only after the line, in the dispatch
    # step. At 2 the line comes after ccc launched from the release queue, right after the commands.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 BLOCKED bbb A", "0 WIP 1 0 0 1 0 0", "0 START aaa A1",
        "1 FINISH aaa A1", "1 QUEUE aaa B", "1 RELEASE ccc", "1 DEFER ccc 2", "1 WIP 1 0 0 1 1 0", "1 UNBLOCKED bbb",
        "1 QUEUE bbb A", "1 START bbb A1", "1 START aaa B1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 FINISH aaa B1", "2 DONE aaa", "2 LAUNCH ccc", "2 QUEUE ccc B",
        "2 WIP 1 0 0 0 0 2", "2 START ccc B1",
        "3 FINISH ccc B1", "3 DONE ccc",
        "END 3", "JOB aaa DONE 2 2 0 0", "JOB bbb DONE 2 1 0 1", "JOB ccc DONE 3 1 0 0", "MACHINE A1 2 2",
        "MACHINE B1 2 2", "BUFFER A 1 0", "BUFFER B 0 0",
    ]


def test_wiplog_smoke_and_witnesses():
    smoke(["wiplog", "hold", "buffers", "cadence", "conwip"], n_specs=8, n_workloads=10)
    found = witnessed_changes("wiplog", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("The WIP log", 0) >= 12, found
