"""Snapshots on hand-checked workloads: rule order and queue order, lines for machines without a job, the moment of
the commands step against the wakeups step, held jobs in a queue and a machine that a blocked job holds."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

PRIORITIES = """
    RELEASE at=0 name=aaa prio=5 route=A3
    RELEASE at=0 name=bbb prio=2 route=A1
    RELEASE at=0 name=ccc prio=8 route=A2,B1
    SNAPSHOT at=0
    SNAPSHOT at=1
"""
# The snapshot of tick 0 comes after the three RELEASE commands and before the dispatch step: the queue of A holds
# the three jobs with all their ticks left, and no machine holds a job. ccc, the most urgent, starts at 0 and has 1
# tick left after the run step of 0, which the snapshot of tick 1 shows on A1. ccc then ends A2 at 2, aaa runs from 2
# to 4 and bbb at 5.
TAIL = [
    "0 START ccc A1",
]
LATER = [
    "2 FINISH ccc A1", "2 QUEUE ccc B", "2 START aaa A1", "2 START ccc B1",
    "3 FINISH ccc B1", "3 DONE ccc",
    "5 FINISH aaa A1", "5 DONE aaa", "5 START bbb A1",
    "6 FINISH bbb A1", "6 DONE bbb",
    "END 6", "JOB aaa DONE 5 3 2", "JOB bbb DONE 6 1 5", "JOB ccc DONE 3 3 0", "MACHINE A1 6 3", "MACHINE B1 1 1",
]
RELEASED = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A"]


def test_rule_order_with_a_line_per_machine():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False,
                   features={"snapshot": {"order": "RULE", "idle": "WRITE"}})
    # PRIORITY with a larger number more urgent: ccc (8), aaa (5), bbb (2).
    assert run(spec, PRIORITIES) == RELEASED + [
        "0 SNAP_QUEUE A ccc:2,aaa:3,bbb:1", "0 SNAP_MACHINE A1 -", "0 SNAP_QUEUE B -", "0 SNAP_MACHINE B1 -",
    ] + TAIL + [
        "1 SNAP_QUEUE A aaa:3,bbb:1", "1 SNAP_MACHINE A1 ccc:1", "1 SNAP_QUEUE B -", "1 SNAP_MACHINE B1 -",
    ] + LATER


def test_queue_order_without_lines_for_idle_machines():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False,
                   features={"snapshot": {"order": "QUEUE", "idle": "SKIP"}})
    # Queue order is the order of the QUEUE events; A1 and B1 hold no job at 0 and get no line, nor does B1 at 1.
    assert run(spec, PRIORITIES) == RELEASED + [
        "0 SNAP_QUEUE A aaa:3,bbb:1,ccc:2", "0 SNAP_QUEUE B -",
    ] + TAIL + [
        "1 SNAP_QUEUE A aaa:3,bbb:1", "1 SNAP_MACHINE A1 ccc:1", "1 SNAP_QUEUE B -",
    ] + LATER


def test_the_wakeups_step_before_or_after_the_snapshot():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1,B2
        SNAPSHOT at=2
    """
    # aaa ends A1 at 1 and moves to B for 1 tick: its wait ends at 2. When the wakeups step comes first, the
    # snapshot of 2 shows it in the queue of B; when the commands step comes first, it still waits and is nowhere.
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "1 FINISH aaa A1", "1 WAIT aaa MOVE"]
    tail = ["2 START aaa B1", "4 FINISH aaa B1", "4 DONE aaa",
            "END 4", "JOB aaa DONE 4 3 0", "MACHINE A1 1 1", "MACHINE B1 2 1"]
    snap = {"snapshot": {"order": "RULE", "idle": "WRITE"}}
    first = run(spec_of(stations=(1, 1), transfer=1, wake_first=True, features=snap), workload)
    assert first == head + ["2 WAKE aaa", "2 QUEUE aaa B", "2 SNAP_QUEUE A -", "2 SNAP_MACHINE A1 -",
                            "2 SNAP_QUEUE B aaa:2", "2 SNAP_MACHINE B1 -"] + tail
    later = run(spec_of(stations=(1, 1), transfer=1, wake_first=False, features=snap), workload)
    assert later == head + ["2 SNAP_QUEUE A -", "2 SNAP_MACHINE A1 -", "2 SNAP_QUEUE B -", "2 SNAP_MACHINE B1 -",
                            "2 WAKE aaa", "2 QUEUE aaa B"] + tail


def test_held_jobs_come_last_in_queue_order():
    spec = spec_of(stations=(1,), rule="SPT", features={
        "hold": {"queued": "STAY", "busy": "FINISH", "free_to": "TAIL"},
        "snapshot": {"order": "RULE", "idle": "WRITE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A4
        RELEASE at=0 name=bbb prio=5 route=A3
        RELEASE at=0 name=ccc prio=5 route=A1
        RELEASE at=0 name=ddd prio=5 route=A2
        HOLD at=0 name=ccc
        HOLD at=0 name=bbb
        SNAPSHOT at=0
        FREE at=1 name=bbb
        FREE at=1 name=ccc
    """)
    # SPT orders the jobs that are not held, ddd (2) and aaa (4); the held bbb and ccc stay in the queue and come
    # after them in queue order, bbb before ccc, although ccc has fewer ticks left. ddd starts at 0; once freed at 1,
    # ccc (1), bbb (3) and aaa (4) start in SPT order.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 HELD ccc", "0 HELD bbb",
        "0 SNAP_QUEUE A ddd:2,aaa:4,bbb:3,ccc:1", "0 SNAP_MACHINE A1 -", "0 START ddd A1",
        "1 FREED bbb", "1 FREED ccc",
        "2 FINISH ddd A1", "2 DONE ddd", "2 START ccc A1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb", "6 START aaa A1",
        "10 FINISH aaa A1", "10 DONE aaa",
        "END 10", "JOB aaa DONE 10 4 6", "JOB bbb DONE 6 3 3", "JOB ccc DONE 3 1 2", "JOB ddd DONE 2 2 0",
        "MACHINE A1 10 4",
    ]


def test_a_machine_that_a_blocked_job_holds_has_no_job_on_it():
    spec = spec_of(stations=(1, 1), features={"buffers": {"caps": [3, 1], "order": "FIFO"},
                                              "snapshot": {"order": "QUEUE", "idle": "WRITE"}})
    out = run(spec, """
        RELEASE at=0 name=bbb prio=5 route=B4
        RELEASE at=0 name=ccc prio=5 route=B1
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        SNAPSHOT at=1
    """)
    # B holds 1 job: bbb fills it at 0, so ccc is blocked. aaa ends A1 at 1 and is blocked for B behind ccc, holding
    # A1. The snapshot of 1 comes before the dispatch step unblocks ccc: no queue holds a job, A1 has no job on it,
    # and bbb has 3 ticks left on B1.
    assert out == [
        "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 BLOCKED ccc B", "0 RELEASE aaa", "0 QUEUE aaa A",
        "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 BLOCKED aaa B",
        "1 SNAP_QUEUE A -", "1 SNAP_MACHINE A1 -", "1 SNAP_QUEUE B -", "1 SNAP_MACHINE B1 bbb:3",
        "1 UNBLOCKED ccc", "1 QUEUE ccc B",
        "4 FINISH bbb B1", "4 DONE bbb", "4 START ccc B1",
        "5 FINISH ccc B1", "5 DONE ccc", "5 UNBLOCKED aaa", "5 QUEUE aaa B", "5 START aaa B1",
        "6 FINISH aaa B1", "6 DONE aaa",
        "END 6", "JOB bbb DONE 4 4 0 0", "JOB ccc DONE 5 1 3 1", "JOB aaa DONE 6 2 0 4",
        "MACHINE A1 1 1", "MACHINE B1 6 3", "BUFFER A 0 0", "BUFFER B 2 0",
    ]


def test_smoke_and_witnesses():
    smoke(["snapshot"], n_specs=8, n_workloads=10)
    smoke(["snapshot", "hold", "buffers", "breakdowns", "setups", "cadence"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("snapshot")
    assert found.get("add", 0) >= 8, found
    assert found.get("A snapshot", 0) >= 14, found
