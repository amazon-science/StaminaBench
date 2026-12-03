"""Condition variables on hand-checked workloads, derived from the texts of the Condition variables section."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

MUTEX = ["MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0"]
COND = ["COND 1 0", "COND 2 0", "COND 3 0"]


def cv_spec(cpus, notify="FIFO", requeue="TAIL", timeout=10, extra=None):
    features = {"mutex": {"handoff": "FIFO"},
                "condvar": {"notify": notify, "requeue": requeue, "timeout": timeout}}
    features.update(extra or {})
    return spec_of(cpus=cpus, policy="FCFS", features=features)


def test_wait_releases_and_notify_requeues_on_the_held_mutex():
    # w waits on condition variable 1 at t2 and releases mutex 1, which n takes at t3. n notifies w at t5 while it
    # holds mutex 1, so w joins the wait queue of mutex 1 and stays blocked. At t7 n unlocks, w takes mutex 1 and
    # wakes.
    out = run(cv_spec(2), """
        SPAWN at=0 name=w prio=5 prog=C1,L1,C1,K1,C1,U1,C1
        SPAWN at=0 name=n prio=5 prog=C3,L1,C2,N1,C2,U1,C1
    """)
    assert out == [
        "0 ARRIVE w", "0 ARRIVE n", "0 DISPATCH w 0", "0 DISPATCH n 1",
        "1 LOCK w 1",
        "2 BLOCK w COND", "2 UNLOCK w 1",
        "3 LOCK n 1",
        "5 NOTIFY n w",
        "7 UNLOCK n 1", "7 LOCK w 1", "7 WAKE w", "7 DISPATCH w 0",
        "8 UNLOCK w 1", "8 EXIT n",
        "9 EXIT w",
        "END 9", "PROC w EXITED 9 4 0", "PROC n EXITED 8 8 0", "CPU 0 4 2", "CPU 1 8 1",
    ] + MUTEX + COND


NOTIFY_ALL = """
    SPAWN at=0 name=a prio=2 prog=C1,L1,C1,K1,C1,U1,C1
    SPAWN at=0 name=b prio=8 prog=C2,L1,C1,K1,C1,U1,C1
    SPAWN at=0 name=c prio=5 prog=C1,K2,C3,L1,C1,A1,C1,U1,C1
"""


def test_notify_all_in_urgency_order_requeued_at_the_head():
    # c's K2 at t1 does nothing: c does not hold mutex 2. a and b wait on condition variable 1 at t2 and t3. At t5 c,
    # which holds mutex 1, notifies all: b first (8 is more urgent), then a, and each joins the head of the wait
    # queue of mutex 1, which becomes a, b. At t6 c unlocks and a takes mutex 1; at t7 a passes it to b.
    out = run(cv_spec(3, notify="PRIORITY", requeue="HEAD", timeout=6), NOTIFY_ALL)
    assert out == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "0 DISPATCH b 1", "0 DISPATCH c 2",
        "1 LOCK a 1",
        "2 BLOCK a COND", "2 UNLOCK a 1", "2 LOCK b 1",
        "3 BLOCK b COND", "3 UNLOCK b 1",
        "4 LOCK c 1",
        "5 NOTIFY c b", "5 NOTIFY c a",
        "6 UNLOCK c 1", "6 LOCK a 1", "6 WAKE a", "6 DISPATCH a 0",
        "7 UNLOCK a 1", "7 LOCK b 1", "7 WAKE b", "7 EXIT c", "7 DISPATCH b 1",
        "8 EXIT a", "8 UNLOCK b 1",
        "9 EXIT b",
        "END 9", "PROC a EXITED 8 4 0", "PROC b EXITED 9 5 0", "PROC c EXITED 7 7 0",
        "CPU 0 4 2", "CPU 1 5 2", "CPU 2 7 1",
    ] + MUTEX + COND


def test_notify_all_requeued_at_the_tail():
    # With TAIL, the wait queue of mutex 1 becomes b, a, so b takes mutex 1 at t6.
    out = run(cv_spec(3, notify="PRIORITY", requeue="TAIL", timeout=6), NOTIFY_ALL)
    assert out[15:19] == ["6 UNLOCK c 1", "6 LOCK b 1", "6 WAKE b", "6 DISPATCH b 0"]


def test_timeouts_and_a_pending_kill():
    # a waits at t2 with a timeout of 3: at t5 it times out, finds mutex 1 free, takes it and wakes. b waits at t4
    # and its KILL becomes pending. At t7 b times out and takes the free mutex 1, its wait ends with the kill, and
    # its termination releases mutex 1. The simulation ends at t8.
    out = run(cv_spec(1, timeout=3, extra={"kill": {"blocked": "ON_WAKE"}}), """
        SPAWN at=0 name=a prio=5 prog=C1,L1,C1,K1,C1,U1,C1
        SPAWN at=0 name=b prio=5 prog=C1,L1,C1,K1,C1
        KILL at=4 name=b
    """)
    assert out == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0",
        "1 LOCK a 1",
        "2 BLOCK a COND", "2 UNLOCK a 1", "2 DISPATCH b 0",
        "3 LOCK b 1",
        "4 BLOCK b COND", "4 UNLOCK b 1", "4 KILL_PENDING b",
        "5 COND_TIMEOUT a 1", "5 LOCK a 1", "5 WAKE a", "5 DISPATCH a 0",
        "6 UNLOCK a 1",
        "7 EXIT a", "7 COND_TIMEOUT b 1", "7 LOCK b 1", "7 KILLED b", "7 UNLOCK b 1",
        "END 8", "PROC a EXITED 7 4 0", "PROC b KILLED 7 2 2", "CPU 0 6 3",
    ] + MUTEX + COND


def test_child_does_not_hold_the_mutex_of_its_parent():
    # p.1 is created at t2 while p holds mutex 1, but holds no mutex: its K1 at t3 and its U1 at t4 do nothing. p
    # waits at t3, times out at t5 (timeout 2), takes the free mutex 1 and wakes.
    out = run(cv_spec(2, timeout=2, extra={"fork": {"child_queue": "TAIL", "child_prio": "SAME"}}), """
        SPAWN at=0 name=p prio=5 prog=C1,L1,C1,F,C1,K1,C1,U1,C1
    """)
    assert out == [
        "0 ARRIVE p", "0 DISPATCH p 0",
        "1 LOCK p 1",
        "2 FORK p p.1", "2 DISPATCH p.1 1",
        "3 BLOCK p COND", "3 UNLOCK p 1",
        "5 EXIT p.1", "5 COND_TIMEOUT p 1", "5 LOCK p 1", "5 WAKE p", "5 DISPATCH p 0",
        "6 UNLOCK p 1",
        "7 EXIT p",
        "END 7", "PROC p EXITED 7 5 0 -", "PROC p.1 EXITED 5 3 0 p", "CPU 0 5 2", "CPU 1 3 1",
    ] + MUTEX + COND


def test_smoke():
    smoke(["condvar"])
    smoke(["condvar", "inherit", "fork", "kill"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("condvar", n_specs=10)
    assert found.get("add", 0) >= 8, found
    assert found.get("The next waiter of a condition variable is", 0) >= 1, found
    assert found.get("A process that leaves the wait queue of a condition variable while its mutex is held", 0) >= 6
    assert found.get("A process", 0) >= 6, found
