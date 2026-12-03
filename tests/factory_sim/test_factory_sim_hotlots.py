"""Hot lots: hot jobs first in rule order, their preemption of jobs that are not hot (both victims), the protection
of hot jobs from other jobs, the fallback to the rule's preemption, and hot children of S steps, on hand-checked
workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_hot_job_comes_first_under_fifo():
    spec = spec_of(stations=(1,), rule="FIFO", features={"hotlots": {"preempt": False, "victim": "URGENCY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1 hot=1
    """)
    # FIFO gives aaa, bbb, ccc; the hot ccc comes first and starts at 0, then aaa and bbb in queue order.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START ccc A1",
        "1 FINISH ccc A1", "1 DONE ccc", "1 START aaa A1",
        "3 FINISH aaa A1", "3 DONE aaa", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 3 2 1", "JOB bbb DONE 4 1 3", "JOB ccc DONE 1 1 0", "MACHINE A1 4 3",
    ]


def test_hot_job_preempts_the_least_urgent_job_that_is_not_hot():
    spec = spec_of(stations=(2,), rule="FIFO", features={"hotlots": {"preempt": True, "victim": "URGENCY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=3 route=A4
        RELEASE at=0 name=bbb prio=7 route=A4
        RELEASE at=1 name=ccc prio=1 route=A1 hot=1
    """)
    # FIFO never preempts, but the hot ccc does at 1: it takes A1 from aaa, the less urgent of the two, although it
    # is less urgent than both. aaa then cannot preempt the hot ccc, and FIFO does not let it preempt bbb. aaa keeps
    # its progress (resume) and enters at the tail.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 RELEASE ccc", "1 QUEUE ccc A", "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 START aaa A1",
        "4 FINISH bbb A2", "4 DONE bbb",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 4 1", "JOB bbb DONE 4 4 0", "JOB ccc DONE 2 1 0", "MACHINE A1 5 3",
        "MACHINE A2 4 1",
    ]


def test_hot_job_preempts_the_job_with_the_most_ticks_left():
    spec = spec_of(stations=(2,), rule="FIFO", features={"hotlots": {"preempt": True, "victim": "TICKS"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=3 route=A4
        RELEASE at=0 name=bbb prio=7 route=A6
        RELEASE at=1 name=ccc prio=1 route=A1 hot=1
    """)
    # At 1 aaa has 3 ticks left and bbb 5, so ccc preempts bbb on A2. bbb restarts at 2 with its 5 ticks left.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 RELEASE ccc", "1 QUEUE ccc A", "1 PREEMPT bbb A2", "1 QUEUE bbb A", "1 START ccc A2",
        "2 FINISH ccc A2", "2 DONE ccc", "2 START bbb A2",
        "4 FINISH aaa A1", "4 DONE aaa",
        "7 FINISH bbb A2", "7 DONE bbb",
        "END 7", "JOB aaa DONE 4 4 0", "JOB bbb DONE 7 6 1", "JOB ccc DONE 2 1 0", "MACHINE A1 4 1",
        "MACHINE A2 7 3",
    ]


def test_a_job_that_is_not_hot_never_preempts_a_hot_job():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"hotlots": {"preempt": False, "victim": "URGENCY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=2 route=A3 hot=1
        RELEASE at=1 name=bbb prio=9 route=A1
    """)
    # PRIORITY would let bbb (9) preempt aaa (2), but aaa is hot and bbb is not, so bbb waits until 3.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 RELEASE bbb", "1 QUEUE bbb A",
        "3 FINISH aaa A1", "3 DONE aaa", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 1 2", "MACHINE A1 4 2",
    ]


def test_hot_preemption_first_then_the_rule_among_hot_jobs():
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"hotlots": {"preempt": True, "victim": "URGENCY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=4 route=A3 hot=1
        RELEASE at=0 name=bbb prio=9 route=A3
        RELEASE at=1 name=ccc prio=6 route=A1 hot=1
        RELEASE at=1 name=ddd prio=8 route=A1 hot=1
    """)
    # At 0 the hot aaa comes before the more urgent bbb: aaa takes A1, bbb A2. At 1 the rule order is ddd, ccc (both
    # hot), then nothing else. ddd preempts bbb, the only job that is not hot, whatever its priority 9. Then the
    # order is ccc, bbb: ccc is hot, no job that is not hot is on a machine, so PRIORITY preempts: the least urgent
    # job on a machine is aaa (4), less urgent than ccc (6). Then the order is aaa, bbb: aaa (4) is less urgent than
    # ccc (6) and ddd (8), and bbb is not first, so no more preemption.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 RELEASE ccc", "1 QUEUE ccc A", "1 RELEASE ddd", "1 QUEUE ddd A", "1 PREEMPT bbb A2", "1 QUEUE bbb A",
        "1 START ddd A2", "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 FINISH ddd A2", "2 DONE ddd", "2 START aaa A1", "2 START bbb A2",
        "4 FINISH aaa A1", "4 DONE aaa", "4 FINISH bbb A2", "4 DONE bbb",
        "END 4", "JOB aaa DONE 4 3 1", "JOB bbb DONE 4 3 1", "JOB ccc DONE 2 1 0", "JOB ddd DONE 2 1 0",
        "MACHINE A1 4 3", "MACHINE A2 4 3",
    ]


def test_children_of_a_hot_job_are_hot():
    spec = spec_of(stations=(1, 1), rule="FIFO",
                   features={"hotlots": {"preempt": False, "victim": "URGENCY"},
                             "split": {"queue": "TAIL", "prio": "SAME", "first": "JOB"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S2,B1 hot=1
        RELEASE at=0 name=bbb prio=5 route=B2
        RELEASE at=0 name=ccc prio=5 route=B1
    """)
    # aaa splits at 1; the job goes on first, then its child aaa.1, both to the tail of B's queue behind ccc. Both
    # are hot, so at 2 and 3 they start before ccc.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa B", "1 QUEUE aaa.1 B",
        "2 FINISH bbb B1", "2 DONE bbb", "2 START aaa B1",
        "3 FINISH aaa B1", "3 DONE aaa", "3 START aaa.1 B1",
        "4 FINISH aaa.1 B1", "4 DONE aaa.1", "4 START ccc B1",
        "5 FINISH ccc B1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 3 2 1", "JOB bbb DONE 2 2 0", "JOB ccc DONE 5 1 4", "JOB aaa.1 DONE 4 1 2",
        "MACHINE A1 1 1", "MACHINE B1 5 4",
    ]


def test_a_held_hot_job_stays_out_of_the_rule_order():
    spec = spec_of(stations=(1,), rule="FIFO",
                   features={"hold": {"queued": "STAY", "busy": "FINISH", "free_to": "HEAD"},
                             "hotlots": {"preempt": False, "victim": "URGENCY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=1 name=ccc prio=5 route=A1 hot=1
        HOLD at=1 name=ccc
        FREE at=3 name=ccc
    """)
    # At 2 the hot ccc is held in the queue and stays out of the rule order, so bbb starts. Freed at 3, ccc is back
    # in the rule order and starts.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 RELEASE ccc", "1 QUEUE ccc A", "1 HELD ccc",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 FREED ccc", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 3 1 2", "JOB ccc DONE 4 1 2", "MACHINE A1 4 3",
    ]


def test_hotlots_smoke_and_witnesses():
    smoke(["hotlots", "split", "replace", "cancel", "hold", "breakdowns", "eligibility", "tooling", "operators",
           "qtime", "expedite"], n_specs=12, n_workloads=12, seed=3)
    smoke(["hotlots", "starvation", "lookahead", "preemptguard"], n_specs=12, n_workloads=12, seed=4)
    found = witnessed_changes("hotlots", n_specs=10)
    assert found.get("add", 0) >= 8, found
    for key in ("Hot jobs", "Hot jobs no longer preempt jobs that are not hot", "A hot job that preempts"):
        assert found.get(key, 0) >= 3, (key, found)
