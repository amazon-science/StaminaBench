"""Cure boost: boosts at the end of a cure or of any wait, until the next START or the next FINISH, with preemption,
curing racks and a held job, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def boost(levels, waits, until):
    return {"cureboost": {"levels": levels, "waits": waits, "until": until}}


def test_a_job_that_ends_its_cure_goes_first():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, features=boost(2, "CURE", "START"))
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,W2,A1
        RELEASE at=3 name=bbb prio=6 route=A1
    """)
    # aaa cures from 1 to 3 and wakes at 3, in the wakeups step before the commands step: boosted, it has 5 + 2 = 7
    # and starts before bbb (6), which the commands step of 3 releases. Its START ends the boost.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE",
        "3 WAKE aaa", "3 QUEUE aaa A", "3 RELEASE bbb", "3 QUEUE bbb A", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 4 2 0", "JOB bbb DONE 5 1 1", "MACHINE A1 3 3",
    ]


MOVE = """
    RELEASE at=0 name=aaa prio=5 route=A1,B1
    RELEASE at=2 name=bbb prio=6 route=B1
"""


def test_a_wakeup_after_a_move_boosts_only_with_all():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, transfer=1, features=boost(2, "CURE", "START"))
    # aaa moves from A to B from 1 to 2. Its wakeup ends a wait for a move, not a cure: aaa keeps 5, and bbb (6),
    # released at 2, starts first.
    assert run(spec, MOVE) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa MOVE",
        "2 WAKE aaa", "2 QUEUE aaa B", "2 RELEASE bbb", "2 QUEUE bbb B", "2 START bbb B1",
        "3 FINISH bbb B1", "3 DONE bbb", "3 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa",
        "END 4", "JOB aaa DONE 4 2 1", "JOB bbb DONE 3 1 0", "MACHINE A1 1 1", "MACHINE B1 2 2",
    ]
    # With ALL, the wakeup boosts aaa to 7, and it starts first.
    every = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, transfer=1, features=boost(2, "ALL", "START"))
    assert run(every, MOVE)[9:] == [
        "2 START aaa B1",
        "3 FINISH aaa B1", "3 DONE aaa", "3 START bbb B1",
        "4 FINISH bbb B1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 3 2 0", "JOB bbb DONE 4 1 1", "MACHINE A1 1 1", "MACHINE B1 2 2",
    ]


PREEMPT = """
    RELEASE at=0 name=aaa prio=5 route=A1,W1,A3
    RELEASE at=3 name=bbb prio=6 route=A1
"""


def test_until_finish_protects_a_job_on_its_machine():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, resume=True, features=boost(2, "CURE", "FINISH"))
    # aaa wakes from its cure at 2 and starts at once; with FINISH it stays boosted (7) on the machine, so bbb (6)
    # does not preempt it at 3.
    assert run(spec, PREEMPT) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE",
        "2 WAKE aaa", "2 QUEUE aaa A", "2 START aaa A1",
        "3 RELEASE bbb", "3 QUEUE bbb A",
        "5 FINISH aaa A1", "5 DONE aaa", "5 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 5 4 0", "JOB bbb DONE 6 1 2", "MACHINE A1 5 3",
    ]
    # With START, the boost ends at aaa's START at 2: aaa (5) is preempted by bbb (6) at 3 and keeps its progress.
    start = spec_of(stations=(1,), rule="PRIORITY", preempt=True, resume=True, features=boost(2, "CURE", "START"))
    assert run(start, PREEMPT)[8:] == [
        "3 RELEASE bbb", "3 QUEUE bbb A", "3 PREEMPT aaa A1", "3 QUEUE aaa A", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb", "4 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 4 1", "JOB bbb DONE 4 1 0", "MACHINE A1 5 4",
    ]


def test_a_cure_that_waited_for_a_rack_slot_boosts():
    features = {"racks": {"slots": 1, "order": "FIFO", "full": "WAIT"}, **boost(3, "CURE", "START")}
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, features=features)
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,W2,A1
        RELEASE at=0 name=bbb prio=5 route=A1,W1,A1
        RELEASE at=0 name=ccc prio=2 route=A9
        RELEASE at=3 name=ddd prio=6 route=A1
    """)
    # aaa takes the only slot at 1; bbb waits for it from 2 and takes it at 3, when aaa's cure ends: its last WAIT is
    # then `WAIT bbb CURE`, so its wakeup at 4 boosts it to 8. aaa, boosted to 8 at 3, starts first at 11, and bbb
    # starts at 12 before ddd (6).
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb RACK", "2 START ccc A1",
        "3 WAIT bbb CURE", "3 WAKE aaa", "3 QUEUE aaa A", "3 RELEASE ddd", "3 QUEUE ddd A",
        "4 WAKE bbb", "4 QUEUE bbb A",
        "11 FINISH ccc A1", "11 DONE ccc", "11 START aaa A1",
        "12 FINISH aaa A1", "12 DONE aaa", "12 START bbb A1",
        "13 FINISH bbb A1", "13 DONE bbb", "13 START ddd A1",
        "14 FINISH ddd A1", "14 DONE ddd",
        "END 14", "JOB aaa DONE 12 2 8", "JOB bbb DONE 13 2 9", "JOB ccc DONE 11 9 2", "JOB ddd DONE 14 1 10",
        "MACHINE A1 14 6", "RACKS 1 1",
    ]


def test_a_job_whose_cure_ends_while_held_is_not_boosted():
    features = {"hold": {"queued": "LEAVE", "busy": "LEAVE", "free_to": "TAIL"}, **boost(2, "CURE", "START")}
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, features=features)
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,W1,A1
        RELEASE at=0 name=bbb prio=4 route=A3
        HOLD at=1 name=aaa
        RELEASE at=2 name=ccc prio=6 route=A1
        FREE at=3 name=aaa
    """)
    # aaa is held during its cure, which ends at 2 without a WAKE: no boost. Freed at 3, it goes on with its route
    # and enters the queue with 5, and ccc (6) starts before it at 4.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 HELD aaa", "1 START bbb A1",
        "2 RELEASE ccc", "2 QUEUE ccc A",
        "3 FREED aaa", "3 QUEUE aaa A",
        "4 FINISH bbb A1", "4 DONE bbb", "4 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc", "5 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 2 2", "JOB bbb DONE 4 3 1", "JOB ccc DONE 5 1 2", "MACHINE A1 6 4",
    ]


def test_cureboost_smoke_and_witnesses():
    smoke(["cureboost"], n_specs=8, n_workloads=10)
    smoke(["cureboost", "racks", "hold", "fixtures", "fixtimeout", "stores", "gather", "ovens", "split", "join",
           "outsourcing", "transport"], n_specs=8, n_workloads=10, seed=3)
    # A boost only changes the urgency of jobs, which the core reads under the rule PRIORITY alone.
    found = witnessed_changes("cureboost", n_specs=10)
    assert found.get("add", 0) >= 4, found
    assert found.get("A job", 0) >= 3, found
    assert found.get("A boosted job", 0) >= 2, found
