"""Read-write locks on hand-checked workloads, derived from the texts of the Read-write locks section."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

FREE = ["RWLOCK 1 FREE 0 0", "RWLOCK 2 FREE 0 0"]

READER_WRITER_READER = """
    SPAWN at=0 name=ra prio=5 prog=C1,Q1,C4,X1,C1
    SPAWN at=0 name=w prio=5 prog=C2,E1,C1,X1,C1
    SPAWN at=0 name=rb prio=5 prog=C3,Q1,C1,X1,C1
"""

WRITER_READER_WRITER = """
    SPAWN at=0 name=wa prio=5 prog=C1,E1,C3,X1,C1
    SPAWN at=0 name=r prio=5 prog=C2,Q1,C1,X1,C1
    SPAWN at=0 name=wb prio=5 prog=C3,E1,C1,X1,C1
"""


def rw_spec(prefer, kill=None):
    features = {"rwlock": {"prefer": prefer}}
    if kill:
        features["kill"] = {"blocked": kill}
    return spec_of(cpus=3, policy="FCFS", features=features)


def test_fifo_reader_waits_behind_a_writer():
    # ra holds lock 1 shared from t1. w waits at t2 as a writer. rb reaches Q1 at t3: the lock is held shared but its
    # wait queue is not empty, so rb waits. At t5 ra releases: the first waiter is the writer w and the lock is free,
    # so w takes it. At t6 w releases, and the reader rb at the head takes it.
    out = run(rw_spec("FIFO"), READER_WRITER_READER)
    assert out == [
        "0 ARRIVE ra", "0 ARRIVE w", "0 ARRIVE rb", "0 DISPATCH ra 0", "0 DISPATCH w 1", "0 DISPATCH rb 2",
        "1 RLOCK ra 1",
        "2 BLOCK w WRITE",
        "3 BLOCK rb READ",
        "5 RWUNLOCK ra 1", "5 WLOCK w 1", "5 WAKE w", "5 DISPATCH w 1",
        "6 EXIT ra", "6 RWUNLOCK w 1", "6 RLOCK rb 1", "6 WAKE rb", "6 DISPATCH rb 0",
        "7 RWUNLOCK rb 1", "7 EXIT w",
        "8 EXIT rb",
        "END 8", "PROC ra EXITED 6 6 0", "PROC w EXITED 7 4 0", "PROC rb EXITED 8 5 0",
        "CPU 0 8 2", "CPU 1 4 2", "CPU 2 3 1",
    ] + FREE


def test_reader_preference_joins_the_readers():
    # With READERS, rb takes the shared lock at once at t3 although the writer w waits.
    out = run(rw_spec("READERS"), READER_WRITER_READER)
    assert out[8] == "3 RLOCK rb 1"


def test_writer_preference_on_release():
    # wa holds lock 1 exclusively; r waits at t2 and wb at t3. At t4 wa releases a free lock: with WRITERS the first
    # writer, wb, takes it. When wb releases at t5, no writer waits, so the reader r takes it.
    out = run(rw_spec("WRITERS"), WRITER_READER_WRITER)
    assert out == [
        "0 ARRIVE wa", "0 ARRIVE r", "0 ARRIVE wb", "0 DISPATCH wa 0", "0 DISPATCH r 1", "0 DISPATCH wb 2",
        "1 WLOCK wa 1",
        "2 BLOCK r READ",
        "3 BLOCK wb WRITE",
        "4 RWUNLOCK wa 1", "4 WLOCK wb 1", "4 WAKE wb", "4 DISPATCH wb 1",
        "5 EXIT wa", "5 RWUNLOCK wb 1", "5 RLOCK r 1", "5 WAKE r", "5 DISPATCH r 0",
        "6 RWUNLOCK r 1", "6 EXIT wb",
        "7 EXIT r",
        "END 7", "PROC wa EXITED 5 5 0", "PROC r EXITED 7 4 0", "PROC wb EXITED 6 5 0",
        "CPU 0 7 2", "CPU 1 4 2", "CPU 2 3 1",
    ] + FREE


def test_reader_preference_on_release():
    # With READERS, the waiting reader r takes the lock at t4 before the writer wb.
    out = run(rw_spec("READERS"), WRITER_READER_WRITER)
    assert out[9:13] == ["4 RWUNLOCK wa 1", "4 RLOCK r 1", "4 WAKE r", "4 DISPATCH r 1"]


def test_killed_waiter_lets_the_lock_pass_on():
    # The KILL of the waiting writer w at t4 removes it from the wait queue, and the lock passes on: rb, now first,
    # joins ra in holding lock 1 shared.
    out = run(rw_spec("FIFO", kill="NOW"), READER_WRITER_READER + "KILL at=4 name=w")
    assert out == [
        "0 ARRIVE ra", "0 ARRIVE w", "0 ARRIVE rb", "0 DISPATCH ra 0", "0 DISPATCH w 1", "0 DISPATCH rb 2",
        "1 RLOCK ra 1",
        "2 BLOCK w WRITE",
        "3 BLOCK rb READ",
        "4 KILLED w", "4 RLOCK rb 1", "4 WAKE rb", "4 DISPATCH rb 1",
        "5 RWUNLOCK ra 1", "5 RWUNLOCK rb 1",
        "6 EXIT ra", "6 EXIT rb",
        "END 6", "PROC ra EXITED 6 6 0", "PROC w KILLED 4 2 0", "PROC rb EXITED 6 5 0",
        "CPU 0 6 1", "CPU 1 4 2", "CPU 2 3 1",
    ] + FREE


def test_holder_killed_at_the_end_report():
    # The horizon ends a run in which wa holds lock 2 exclusively and r waits for it.
    spec = rw_spec("FIFO").set(horizon=6)
    out = run(spec, """
        SPAWN at=0 name=wa prio=5 prog=C1,E2,C20
        SPAWN at=0 name=r prio=5 prog=C2,Q2,C1
    """)
    assert out[-2:] == ["RWLOCK 1 FREE 0 0", "RWLOCK 2 EXCLUSIVE 1 1"]


def test_smoke():
    smoke(["rwlock"])
    smoke(["rwlock", "fork", "kill", "inherit"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("rwlock", n_specs=10)
    assert found.get("add", 0) >= 8, found
    assert found.get("A read-write lock", 0) >= 14, found  # two changes per spec
