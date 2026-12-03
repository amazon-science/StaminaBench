"""Rerouting (the command REROUTE) on hand-checked workloads, in every state of the job."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_now_on_a_machine_in_a_queue_waiting_and_failures():
    spec = spec_of(stations=(1, 1), transfer=1, features={"reroute": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2,B1
        RELEASE at=0 name=bbb prio=5 route=A1,W3,A1
        RELEASE at=0 name=ccc prio=5 route=B2
        RELEASE at=0 name=ddd prio=5 route=A1,B1
        REROUTE at=1 name=aaa route=B1
        REROUTE at=1 name=ddd route=B1
        REROUTE at=1 name=zzz route=A1
        REROUTE at=3 name=bbb route=B2
        REROUTE at=4 name=ccc route=A1
    """)
    # At 1, aaa is on A1: it leaves it at once, loses its progress and goes on with B1; its last operation was at A,
    # so its move to B takes 1 tick. ddd is queued and has not started an operation, so it enters B's queue at once.
    # zzz does not exist. At 3, bbb cures (until 5): it keeps waiting, and when it wakes it moves from A, the station
    # of its last operation, to B (1 tick). At 4, ccc has terminated.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1", "0 START ccc B1",
        "1 REROUTE aaa", "1 WAIT aaa MOVE", "1 REROUTE ddd", "1 QUEUE ddd B", "1 REROUTE_FAILED zzz",
        "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb CURE", "2 FINISH ccc B1", "2 DONE ccc", "2 WAKE aaa", "2 QUEUE aaa B",
        "2 START ddd B1",
        "3 FINISH ddd B1", "3 DONE ddd", "3 REROUTE bbb", "3 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa", "4 REROUTE_FAILED ccc",
        "5 WAKE bbb", "5 WAIT bbb MOVE",
        "6 WAKE bbb", "6 QUEUE bbb B", "6 START bbb B1",
        "8 FINISH bbb B1", "8 DONE bbb",
        "END 8", "JOB aaa DONE 4 2 1", "JOB bbb DONE 8 3 1", "JOB ccc DONE 2 2 0", "JOB ddd DONE 3 1 2",
        "MACHINE A1 2 2", "MACHINE B1 6 4",
    ]


def test_after_mode_with_preemption_and_a_rerouted_move():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=True, resume=False, transfer=2,
                   features={"reroute": {"mode": "AFTER"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=3 route=A3,B1
        RELEASE at=0 name=bbb prio=5 route=B1,A1
        REROUTE at=1 name=aaa route=A1
        RELEASE at=1 name=ccc prio=8 route=A1
        REROUTE at=2 name=bbb route=B1
    """)
    # At 1, aaa stays on A1 and only the steps after A3 change, to A1. ccc then preempts it: aaa keeps its operation
    # A3, loses its progress (3 ticks left again) and does A3 from 2 to 5, then A1 at A, where it already is. bbb began
    # its 2-tick move to A at 1; rerouted at 2, it no longer moves: its wait still ends at 3, and it then goes on with
    # B1 from B, the station of its last operation, so it enters B's queue at once.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
        "1 FINISH bbb B1", "1 WAIT bbb MOVE", "1 REROUTE aaa", "1 RELEASE ccc", "1 QUEUE ccc A",
        "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 REROUTE bbb", "2 START aaa A1",
        "3 WAKE bbb", "3 QUEUE bbb B", "3 START bbb B1",
        "4 FINISH bbb B1", "4 DONE bbb",
        "5 FINISH aaa A1", "5 QUEUE aaa A", "5 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 5 1", "JOB bbb DONE 4 2 0", "JOB ccc DONE 2 1 0",
        "MACHINE A1 6 4", "MACHINE B1 2 2",
    ]


def test_fixtures_and_a_pending_cancel():
    spec = spec_of(stations=(1, 1), features={"fixtures": {"counts": [1, 1], "handoff": "FIFO"},
                                               "reroute": {"mode": "NOW"}, "cancel": {"mode": "AFTER"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,F1,B2,R1,A1
        RELEASE at=0 name=bbb prio=5 route=A1,F1,A1
        RELEASE at=0 name=ccc prio=5 route=B3
        CANCEL at=1 name=ccc
        REROUTE at=2 name=ccc route=A1
        REROUTE at=3 name=bbb route=B1
        REROUTE at=3 name=aaa route=A1
    """)
    # ccc's cancel is pending when it is rerouted at 2: it is cancelled as it leaves B1. bbb waits for fixture 1 at
    # 3: it stays in the wait queue with the new route B1. aaa, on B1 with fixture 1, leaves it and goes on with A1;
    # its R1 is gone, so it returns the fixture only in its clean-up at 4, where bbb takes it and goes on with B1.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START ccc B1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa B", "1 CANCEL_PENDING ccc", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb FIXTURE", "2 REROUTE ccc", "2 CANCELLED ccc", "2 START aaa B1",
        "3 REROUTE bbb", "3 REROUTE aaa", "3 QUEUE aaa A", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa", "4 RETURN aaa 1", "4 TAKE bbb 1", "4 WAKE bbb", "4 QUEUE bbb B",
        "4 START bbb B1",
        "5 FINISH bbb B1", "5 DONE bbb", "5 RETURN bbb 1",
        "END 5", "JOB aaa DONE 4 3 1", "JOB bbb DONE 5 2 1", "JOB ccc CANCELLED 2 2 0",
        "MACHINE A1 3 3", "MACHINE B1 4 3", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_queued_job_moves_from_the_station_of_its_last_operation():
    spec = spec_of(stations=(1, 1), transfer=2, features={"reroute": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B2
        RELEASE at=0 name=bbb prio=5 route=B4
        REROUTE at=4 name=aaa route=B1,A1
    """)
    # aaa ends A1 at 1 and moves to B (2 ticks), where it queues at 3 behind bbb. Rerouted at 4 to B1,A1, it leaves
    # B's queue and moves again, because its last operation was at A, not B: it queues at B again at 6.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 WAIT aaa MOVE",
        "3 WAKE aaa", "3 QUEUE aaa B",
        "4 FINISH bbb B1", "4 DONE bbb", "4 REROUTE aaa", "4 WAIT aaa MOVE",
        "6 WAKE aaa", "6 QUEUE aaa B", "6 START aaa B1",
        "7 FINISH aaa B1", "7 WAIT aaa MOVE",
        "9 WAKE aaa", "9 QUEUE aaa A", "9 START aaa A1",
        "10 FINISH aaa A1", "10 DONE aaa",
        "END 10", "JOB aaa DONE 10 3 1", "JOB bbb DONE 4 4 0", "MACHINE A1 2 2", "MACHINE B1 5 2",
    ]


def test_preempted_job_moves_from_the_operation_it_started():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=True, transfer=2, features={"reroute": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=1 route=B5
        RELEASE at=1 name=bbb prio=9 route=B1
        REROUTE at=2 name=aaa route=B2
    """)
    # bbb preempts aaa at 1. The last operation of aaa is B5, which it started and did not end, so its new
    # operation B2 is at the station of its last operation: it enters B's queue at once, without a move.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 START aaa B1",
        "1 RELEASE bbb", "1 QUEUE bbb B", "1 PREEMPT aaa B1", "1 QUEUE aaa B", "1 START bbb B1",
        "2 FINISH bbb B1", "2 DONE bbb", "2 REROUTE aaa", "2 QUEUE aaa B", "2 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa",
        "END 4", "JOB aaa DONE 4 3 1", "JOB bbb DONE 2 1 0", "MACHINE A1 0 0", "MACHINE B1 4 3",
    ]


def test_reroute_smoke_and_witnesses():
    smoke(["reroute", "inspection", "replace", "qtime", "fixtures", "cancel", "setups"], n_specs=20, n_workloads=15)
    found = witnessed_changes("reroute", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A job on a machine that gets a new route", 0) >= 6, found
