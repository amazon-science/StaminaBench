"""Lock timeouts on hand-checked workloads, derived from the texts of the Lock timeouts section."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

MUTEX = ["MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0"]


def timeout_spec(timeout, cpus=2, policy="FCFS", extra=None, **core):
    features = {"mutex": {"handoff": "FIFO"}, "locktimeout": {"timeout": timeout}}
    features.update(extra or {})
    return spec_of(cpus=cpus, policy=policy, features=features, **core)


# h holds mutex 1 from t1 until it unlocks it in the completion step of t9; w blocks on mutex 1 at t2.
HOLD = """
    SPAWN at=0 name=h prio=5 prog=C1,L1,C8,U1,C1
    SPAWN at=0 name=w prio=5 prog=C2,L1,C2,U1,C1
"""
HOLD_HEAD = ["0 ARRIVE h", "0 ARRIVE w", "0 DISPATCH h 0", "0 DISPATCH w 1", "1 LOCK h 1", "2 BLOCK w MUTEX"]


def test_a_waiter_times_out_and_goes_on_without_the_mutex():
    # Timeout 3: w blocked at t2 and is still in the wait queue in the wakeup step of t5, so it times out, wakes and
    # is dispatched on CPU 1. It runs its C2 without mutex 1, and its U1 at t7 does nothing. h unlocks a free mutex.
    out = run(timeout_spec(3), HOLD)
    assert out == HOLD_HEAD + [
        "5 TIMEOUT w 1", "5 WAKE w", "5 DISPATCH w 1",
        "8 EXIT w",
        "9 UNLOCK h 1",
        "10 EXIT h",
        "END 10", "PROC h EXITED 10 10 0 0", "PROC w EXITED 8 5 0 1", "CPU 0 10 1", "CPU 1 5 2",
    ] + MUTEX


def test_a_wait_times_out_at_the_tick_before_the_release():
    # Timeout 6: w times out in the wakeup step of t8, one tick before h unlocks mutex 1, which then becomes free.
    out = run(timeout_spec(6), HOLD)
    assert out == HOLD_HEAD + [
        "8 TIMEOUT w 1", "8 WAKE w", "8 DISPATCH w 1",
        "9 UNLOCK h 1",
        "10 EXIT h",
        "11 EXIT w",
        "END 11", "PROC h EXITED 10 10 0 0", "PROC w EXITED 11 5 0 1", "CPU 0 10 1", "CPU 1 5 2",
    ] + MUTEX


def test_taking_the_mutex_in_the_completion_step_of_the_timeout_tick():
    # Timeout 7: the timeout would be at t9, but h unlocks mutex 1 in the completion step of t9, before the wakeup
    # step, and w takes it then. So w does not time out, and it unlocks mutex 1 at t11.
    out = run(timeout_spec(7), HOLD)
    assert out == HOLD_HEAD + [
        "9 UNLOCK h 1", "9 LOCK w 1", "9 WAKE w", "9 DISPATCH w 1",
        "10 EXIT h",
        "11 UNLOCK w 1",
        "12 EXIT w",
        "END 12", "PROC h EXITED 10 10 0 0", "PROC w EXITED 12 5 0 0", "CPU 0 10 1", "CPU 1 5 2",
    ] + MUTEX


def test_timeouts_come_after_the_waits_that_end_in_block_order():
    # 3 CPUs, timeout 3. x (CPU 1) and y (CPU 2) block on mutex 1 at t2, in that order; z blocks for I/O at t3 until
    # t5. In the wakeup step of t5, z wakes first, then x and y time out, in the order in which they blocked. z and x
    # take the idle CPUs 1 and 2, and y runs at t6 on CPU 1.
    out = run(timeout_spec(3, cpus=3), """
        SPAWN at=0 name=h prio=5 prog=C1,L1,C9
        SPAWN at=0 name=x prio=5 prog=C2,L1,C1
        SPAWN at=0 name=y prio=5 prog=C2,L1,C1
        SPAWN at=2 name=z prio=5 prog=C1,I2,C1
    """)
    assert out == [
        "0 ARRIVE h", "0 ARRIVE x", "0 ARRIVE y", "0 DISPATCH h 0", "0 DISPATCH x 1", "0 DISPATCH y 2",
        "1 LOCK h 1",
        "2 BLOCK x MUTEX", "2 BLOCK y MUTEX", "2 ARRIVE z", "2 DISPATCH z 1",
        "3 BLOCK z IO",
        "5 WAKE z", "5 TIMEOUT x 1", "5 WAKE x", "5 TIMEOUT y 1", "5 WAKE y", "5 DISPATCH z 1", "5 DISPATCH x 2",
        "6 EXIT z", "6 EXIT x", "6 DISPATCH y 1",
        "7 EXIT y",
        "10 EXIT h", "10 UNLOCK h 1",
        "END 10", "PROC h EXITED 10 10 0 0", "PROC x EXITED 6 3 0 1", "PROC y EXITED 7 3 1 1",
        "PROC z EXITED 6 2 0 0", "CPU 0 10 1", "CPU 1 5 4", "CPU 2 3 2",
    ] + MUTEX


def test_a_pending_kill_and_a_stop_apply_after_the_timeout():
    # x and y block on mutex 1 at t2. At t3 the kill of x is pending and y is stopped. At t5 both time out: x is
    # killed instead of waking, and y enters the state STOPPED without a WAKE. y is continued at t7 and runs.
    spec = timeout_spec(3, cpus=3, extra={"kill": {"blocked": "ON_WAKE"},
                                          "stop": {"cont_queue": "TAIL", "slice": "NEW"}})
    out = run(spec, """
        SPAWN at=0 name=h prio=5 prog=C1,L1,C9
        SPAWN at=0 name=x prio=5 prog=C2,L1,C1
        SPAWN at=0 name=y prio=5 prog=C2,L1,C1
        KILL at=3 name=x
        STOP at=3 name=y
        CONT at=7 name=y
    """)
    assert out == [
        "0 ARRIVE h", "0 ARRIVE x", "0 ARRIVE y", "0 DISPATCH h 0", "0 DISPATCH x 1", "0 DISPATCH y 2",
        "1 LOCK h 1",
        "2 BLOCK x MUTEX", "2 BLOCK y MUTEX",
        "3 KILL_PENDING x", "3 STOPPED y",
        "5 TIMEOUT x 1", "5 KILLED x", "5 TIMEOUT y 1",
        "7 CONTINUED y", "7 DISPATCH y 1",
        "8 EXIT y",
        "10 EXIT h", "10 UNLOCK h 1",
        "END 10", "PROC h EXITED 10 10 0 0", "PROC x KILLED 5 2 0 1", "PROC y EXITED 8 3 0 1",
        "CPU 0 10 1", "CPU 1 3 2", "CPU 2 2 1",
    ] + MUTEX


def test_the_holder_no_longer_inherits_from_a_waiter_that_timed_out():
    # PRIORITY on 1 CPU, inheritance MOST, timeout 3. w (9) preempts h at t1 and blocks on mutex 1 at t2, so h
    # inherits 9 and m (5) does not preempt it at t3. At t5 w times out and wakes: h is back at 1, so w preempts it,
    # and when w exits at t6, m comes before h.
    spec = timeout_spec(3, cpus=1, policy="PRIORITY", slice_=20, preempt=True, urgent="HIGH",
                        extra={"inherit": {"reach": "DIRECT", "mode": "MOST"}})
    out = run(spec, """
        SPAWN at=0 name=h prio=1 prog=C1,L1,C8,U1,C1
        SPAWN at=1 name=w prio=9 prog=C1,L1,C1
        SPAWN at=3 name=m prio=5 prog=C3
    """)
    assert out == [
        "0 ARRIVE h", "0 DISPATCH h 0",
        "1 LOCK h 1", "1 ARRIVE w", "1 PREEMPT h", "1 DISPATCH w 0",
        "2 BLOCK w MUTEX", "2 DISPATCH h 0",
        "3 ARRIVE m",
        "5 TIMEOUT w 1", "5 WAKE w", "5 PREEMPT h", "5 DISPATCH w 0",
        "6 EXIT w", "6 DISPATCH m 0",
        "9 EXIT m", "9 DISPATCH h 0",
        "14 UNLOCK h 1",
        "15 EXIT h",
        "END 15", "PROC h EXITED 15 10 5 0", "PROC w EXITED 6 2 0 1", "PROC m EXITED 9 3 3 0", "CPU 0 15 6",
    ] + MUTEX


def test_a_wait_after_a_notify_does_not_time_out():
    # a waits on condition variable 1 at t2 and releases mutex 1, which b takes at t3. b notifies a at t4, and a
    # joins the wait queue of mutex 1, held by b until t12. That wait began with a K, not an L, so it does not time
    # out after 3 ticks: a takes mutex 1 at t12.
    spec = timeout_spec(3, extra={"condvar": {"notify": "FIFO", "requeue": "TAIL", "timeout": 10}})
    out = run(spec, """
        SPAWN at=0 name=a prio=5 prog=C1,L1,C1,K1,C1,U1,C1
        SPAWN at=0 name=b prio=5 prog=C3,L1,C1,N1,C8,U1,C1
    """)
    assert out == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "0 DISPATCH b 1",
        "1 LOCK a 1",
        "2 BLOCK a COND", "2 UNLOCK a 1",
        "3 LOCK b 1",
        "4 NOTIFY b a",
        "12 UNLOCK b 1", "12 LOCK a 1", "12 WAKE a", "12 DISPATCH a 0",
        "13 UNLOCK a 1", "13 EXIT b",
        "14 EXIT a",
        "END 14", "PROC a EXITED 14 4 0 0", "PROC b EXITED 13 13 0 0", "CPU 0 4 2", "CPU 1 13 1",
    ] + MUTEX + ["COND 1 0", "COND 2 0", "COND 3 0"]


CROSS = """
    SPAWN at=0 name=aaa prio=5 prog=C1,L1,C1,L2,C1
    SPAWN at=0 name=bbb prio=5 prog=C1,L2,C1,L1,C1
"""
CROSS_HEAD = ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 LOCK aaa 1", "1 LOCK bbb 2",
              "2 BLOCK aaa MUTEX", "2 BLOCK bbb MUTEX"]


@pytest.mark.parametrize("period", [5, 6])
def test_timeouts_and_deadlocks(period):
    # aaa and bbb deadlock at t2; with timeout 3 both would time out at t5. Period 5: the deadlock is broken at the
    # start of t5, before the wakeup step, so bbb is killed and aaa takes mutex 2 instead of timing out. Period 6: both
    # time out at t5, in the order in which they blocked, and no deadlock is left at t6.
    out = run(timeout_spec(3, extra={"deadlock": {"period": period, "victim": "NEWEST"}}), CROSS)
    if period == 5:
        assert out == CROSS_HEAD + [
            "5 DEADLOCK bbb", "5 KILLED bbb", "5 UNLOCK bbb 2", "5 LOCK aaa 2", "5 WAKE aaa", "5 DISPATCH aaa 0",
            "6 EXIT aaa", "6 UNLOCK aaa 1", "6 UNLOCK aaa 2",
            "END 6", "PROC aaa EXITED 6 3 0 0", "PROC bbb KILLED 5 2 0 0", "CPU 0 3 2", "CPU 1 2 1",
        ] + MUTEX
    else:
        assert out == CROSS_HEAD + [
            "5 TIMEOUT aaa 2", "5 WAKE aaa", "5 TIMEOUT bbb 1", "5 WAKE bbb", "5 DISPATCH aaa 0", "5 DISPATCH bbb 1",
            "6 EXIT aaa", "6 UNLOCK aaa 1", "6 EXIT bbb", "6 UNLOCK bbb 2",
            "END 6", "PROC aaa EXITED 6 3 0 1", "PROC bbb EXITED 6 3 0 1", "CPU 0 3 2", "CPU 1 3 2",
        ] + MUTEX


def test_smoke():
    smoke(["locktimeout"], n_specs=10)
    smoke(["locktimeout", "inherit", "condvar", "deadlock", "kill", "stop", "trylock", "fork"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("locktimeout", n_specs=20, seed=1)
    assert found.get("add", 0) >= 15, found
    assert found.get("A process that blocks on an L instruction", 0) >= 15, found
