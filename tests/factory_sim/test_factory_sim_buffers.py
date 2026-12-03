"""Buffers on hand-checked workloads: a job blocked on its machine and off any machine, the unblocking order, the
moves that take time, a preempted job and a job that stays at its station, the IDLE machine choice and a cancel."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_blocked_on_its_machine_and_released_jobs_blocked_off_machines():
    spec = spec_of(stations=(1, 1), features={"buffers": {"caps": [1, 1], "order": "FIFO"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B3
        RELEASE at=0 name=bbb prio=5 route=A1,B1
        RELEASE at=0 name=ccc prio=5 route=B3
        RELEASE at=2 name=ddd prio=5 route=A1
    """)
    # 0: aaa fills the queue of A (capacity 1), so bbb, a new job, is blocked for A and holds no machine.
    # 1: aaa ends at A1 and enters the empty queue of B; right before dispatch A has room and bbb is unblocked.
    # 2: bbb ends at A1 and is blocked for B, whose queue holds aaa: it holds A1, so ddd waits in the queue of A.
    # 3: ccc ends and aaa starts on B1, so B has room at the unblocking of 4: bbb leaves A1, ddd starts on it.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 BLOCKED bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START ccc B1",
        "1 FINISH aaa A1", "1 QUEUE aaa B", "1 UNBLOCKED bbb", "1 QUEUE bbb A", "1 START bbb A1",
        "2 FINISH bbb A1", "2 BLOCKED bbb B", "2 RELEASE ddd", "2 QUEUE ddd A",
        "3 FINISH ccc B1", "3 DONE ccc", "3 START aaa B1",
        "4 UNBLOCKED bbb", "4 QUEUE bbb B", "4 START ddd A1",
        "5 FINISH ddd A1", "5 DONE ddd",
        "6 FINISH aaa B1", "6 DONE aaa", "6 START bbb B1",
        "7 FINISH bbb B1", "7 DONE bbb",
        "END 7", "JOB aaa DONE 6 4 2 0", "JOB bbb DONE 7 2 2 3", "JOB ccc DONE 3 3 0 0", "JOB ddd DONE 5 1 2 0",
        "MACHINE A1 3 3", "MACHINE B1 7 3", "BUFFER A 1 0", "BUFFER B 1 0",
    ]


def test_unblocking_by_urgency_and_jobs_blocked_behind_others():
    spec = spec_of(stations=(1, 1), urgent="HIGH", features={"buffers": {"caps": [1, 1], "order": "PRIORITY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=A2
        RELEASE at=0 name=ccc prio=1 route=A1
        RELEASE at=0 name=ddd prio=9 route=A1
        RELEASE at=1 name=eee prio=9 route=A1
    """)
    # At 1 the queue of A is empty, but jobs are blocked for A, so eee is blocked too. The unblocking takes the most
    # urgent job: ddd at 1 (blocked before eee, equally urgent), eee at 3, bbb at 4 and ccc at 5, one per tick, as
    # each one fills the queue again until it starts.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 BLOCKED bbb A", "0 RELEASE ccc", "0 BLOCKED ccc A",
        "0 RELEASE ddd", "0 BLOCKED ddd A", "0 START aaa A1",
        "1 RELEASE eee", "1 BLOCKED eee A", "1 UNBLOCKED ddd", "1 QUEUE ddd A",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START ddd A1",
        "3 FINISH ddd A1", "3 DONE ddd", "3 UNBLOCKED eee", "3 QUEUE eee A", "3 START eee A1",
        "4 FINISH eee A1", "4 DONE eee", "4 UNBLOCKED bbb", "4 QUEUE bbb A", "4 START bbb A1",
        "5 UNBLOCKED ccc", "5 QUEUE ccc A",
        "6 FINISH bbb A1", "6 DONE bbb", "6 START ccc A1",
        "7 FINISH ccc A1", "7 DONE ccc",
        "END 7", "JOB aaa DONE 2 2 0 0", "JOB bbb DONE 6 2 0 4", "JOB ccc DONE 7 1 1 5", "JOB ddd DONE 3 1 1 1",
        "JOB eee DONE 4 1 0 2", "MACHINE A1 7 5", "MACHINE B1 0 0", "BUFFER A 4 0", "BUFFER B 0 0",
    ]


def test_a_job_that_moves_counts_toward_the_station():
    spec = spec_of(stations=(2, 1), transfer=1, features={"buffers": {"caps": [2, 1], "order": "FIFO"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B2
        RELEASE at=0 name=bbb prio=5 route=A1,B1
    """)
    # 1: aaa passes the check of B and moves for 1 tick; it counts toward B, so bbb is blocked on A2 although the
    # queue of B is empty. 3: B has room again (aaa started at 2); bbb leaves A2 and moves to B for 1 tick.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 WAIT aaa MOVE", "1 FINISH bbb A2", "1 BLOCKED bbb B",
        "2 WAKE aaa", "2 QUEUE aaa B", "2 START aaa B1",
        "3 UNBLOCKED bbb", "3 WAIT bbb MOVE",
        "4 FINISH aaa B1", "4 DONE aaa", "4 WAKE bbb", "4 QUEUE bbb B", "4 START bbb B1",
        "5 FINISH bbb B1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 4 3 0 0", "JOB bbb DONE 5 2 0 2", "MACHINE A1 1 1", "MACHINE A2 1 1",
        "MACHINE B1 3 2", "BUFFER A 0 0", "BUFFER B 1 0",
    ]


def test_preempted_job_and_job_that_stays_at_its_station_enter_without_room():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"buffers": {"caps": [1], "order": "FIFO"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=1 route=A2,A1
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=1 name=ccc prio=9 route=A1
    """)
    # 1: ccc is blocked behind bbb; bbb is unblocked and preempts aaa, which enters the full queue of A. 3: aaa moves
    # to the station of its last operation: it is not checked and enters the queue, although ccc is blocked for A.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 BLOCKED bbb A", "0 START aaa A1",
        "1 RELEASE ccc", "1 BLOCKED ccc A", "1 UNBLOCKED bbb", "1 QUEUE bbb A", "1 PREEMPT aaa A1",
        "1 QUEUE aaa A", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START aaa A1",
        "3 FINISH aaa A1", "3 QUEUE aaa A", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa", "4 UNBLOCKED ccc", "4 QUEUE ccc A", "4 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 4 3 1 0", "JOB bbb DONE 2 1 0 1", "JOB ccc DONE 5 1 0 3", "MACHINE A1 5 5",
        "BUFFER A 2 0",
    ]


def test_idle_choice_and_cancel_of_a_job_that_holds_a_machine():
    spec = spec_of(stations=(2, 1), machine_pick="IDLE",
                   features={"cancel": {"mode": "AFTER"}, "buffers": {"caps": [2, 1], "order": "FIFO"}})
    out = run(spec, """
        RELEASE at=0 name=ddd prio=5 route=B5
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        RELEASE at=0 name=bbb prio=5 route=A1,B1
        RELEASE at=1 name=ccc prio=5 route=A1
        CANCEL at=3 name=bbb
        RELEASE at=4 name=eee prio=5 route=A1
    """)
    # 1: bbb is blocked for B and holds A2, so ccc starts on A1. 3: bbb holds a machine but is not on it, so it is
    # cancelled at once, and A2 is idle since 3. 4: A1 is idle since 2 (ccc left it), A2 since 3: eee takes A1.
    assert out == [
        "0 RELEASE ddd", "0 QUEUE ddd B", "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A",
        "0 START aaa A1", "0 START bbb A2", "0 START ddd B1",
        "1 FINISH aaa A1", "1 QUEUE aaa B", "1 FINISH bbb A2", "1 BLOCKED bbb B", "1 RELEASE ccc",
        "1 QUEUE ccc A", "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc",
        "3 CANCELLED bbb",
        "4 RELEASE eee", "4 QUEUE eee A", "4 START eee A1",
        "5 FINISH eee A1", "5 DONE eee", "5 FINISH ddd B1", "5 DONE ddd", "5 START aaa B1",
        "6 FINISH aaa B1", "6 DONE aaa",
        "END 6", "JOB ddd DONE 5 5 0 0", "JOB aaa DONE 6 2 4 0", "JOB bbb CANCELLED 3 1 0 2",
        "JOB ccc DONE 2 1 0 0", "JOB eee DONE 5 1 0 0", "MACHINE A1 3 3", "MACHINE A2 1 1", "MACHINE B1 6 2",
        "BUFFER A 0 0", "BUFFER B 1 0",
    ]


def test_buffers_smoke_and_witnesses():
    smoke(["buffers"], n_specs=8, n_workloads=10)
    smoke(["buffers", "fixtures", "cancel", "setups", "alternates", "transport"], n_specs=8, n_workloads=10, seed=3)
    found = witnessed_changes("buffers", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("When a station has room, the job that was blocked first is", 0) + found.get(
        "When a station has room, the most urgent blocked job is", 0) >= 5, found
