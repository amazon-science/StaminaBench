"""The deadlock feature (deadlock detection) on hand-checked workloads. Every expected output was derived from the
texts of the specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

MUTEXES = ["MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0"]
# aaa takes 1 then 2, bbb takes 2 then 1: at t1 aaa holds 1 and bbb holds 2, at t2 both block, a deadlock.
CROSS = """
    SPAWN at=0 name=aaa prio={a} prog=C1,L1,C1,L2,C1
    SPAWN at=0 name=bbb prio={b} prog=C1,L2,C1,L1,C1
"""
HEAD = ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 LOCK aaa 1", "1 LOCK bbb 2",
        "2 BLOCK aaa MUTEX", "2 BLOCK bbb MUTEX"]


def deadlock_spec(period, victim, cpus=2, urgent="HIGH", cpulimit=None):
    features = {"mutex": {"handoff": "FIFO"}, "deadlock": {"period": period, "victim": victim}}
    if cpulimit:
        features["cpulimit"] = cpulimit
    return spec_of(cpus=cpus, policy="FCFS", urgent=urgent, features=features)


@pytest.mark.parametrize("period,t", [(2, 4), (3, 3)])
def test_newest_victim(period, t):
    # The deadlock exists from t2 on. Period 2: t2 is checked at its start, before the blocks of t2, so it is broken
    # at t4; period 3: at t3. The victim bbb, created after aaa, is killed: its mutex 2 passes to aaa, which wakes and
    # runs on CPU 0, and exits one tick later releasing 1 and 2 in ascending order.
    out = run(deadlock_spec(period, "NEWEST"), CROSS.format(a=5, b=5))
    assert out == HEAD + [
        f"{t} DEADLOCK bbb", f"{t} KILLED bbb", f"{t} UNLOCK bbb 2", f"{t} LOCK aaa 2", f"{t} WAKE aaa",
        f"{t} DISPATCH aaa 0",
        f"{t + 1} EXIT aaa", f"{t + 1} UNLOCK aaa 1", f"{t + 1} UNLOCK aaa 2",
        f"END {t + 1}", f"PROC aaa EXITED {t + 1} 3 0", f"PROC bbb KILLED {t} 2 0",
        "CPU 0 3 2", "CPU 1 2 1"] + MUTEXES


@pytest.mark.parametrize("urgent,a,b,victim", [("HIGH", 3, 5, "aaa"), ("LOW", 3, 5, "bbb"), ("HIGH", 4, 4, "bbb")])
def test_least_urgent_victim(urgent, a, b, victim):
    # LEAST_URGENT: the least urgent process of the deadlock, the one created last among equally urgent ones.
    out = run(deadlock_spec(2, "LEAST_URGENT", urgent=urgent), CROSS.format(a=a, b=b))
    if victim == "aaa":
        # aaa leaves the wait queue of 2 and releases 1, which passes to bbb; bbb exits at t5 holding 1 and 2.
        assert out == HEAD + [
            "4 DEADLOCK aaa", "4 KILLED aaa", "4 UNLOCK aaa 1", "4 LOCK bbb 1", "4 WAKE bbb", "4 DISPATCH bbb 0",
            "5 EXIT bbb", "5 UNLOCK bbb 1", "5 UNLOCK bbb 2",
            "END 5", "PROC aaa KILLED 4 2 0", "PROC bbb EXITED 5 3 0", "CPU 0 3 2", "CPU 1 2 1"] + MUTEXES
    else:
        assert out[8:11] == ["4 DEADLOCK bbb", "4 KILLED bbb", "4 UNLOCK bbb 2"]


def test_a_waiter_outside_the_cycle_is_not_in_the_deadlock():
    # 3 CPUs. ccc blocks on mutex 1 behind bbb at t2. It waits for a mutex that a deadlocked process holds, but no
    # process waits for ccc, so it is not in the deadlock: the newest process of the deadlock is bbb. When aaa exits
    # at t5, mutex 1 passes to ccc.
    out = run(deadlock_spec(2, "NEWEST", cpus=3), CROSS.format(a=5, b=5) + """
        SPAWN at=0 name=ccc prio=5 prog=C2,L1,C1
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "0 DISPATCH ccc 2",
        "1 LOCK aaa 1", "1 LOCK bbb 2", "2 BLOCK aaa MUTEX", "2 BLOCK bbb MUTEX", "2 BLOCK ccc MUTEX",
        "4 DEADLOCK bbb", "4 KILLED bbb", "4 UNLOCK bbb 2", "4 LOCK aaa 2", "4 WAKE aaa", "4 DISPATCH aaa 0",
        "5 EXIT aaa", "5 UNLOCK aaa 1", "5 LOCK ccc 1", "5 WAKE ccc", "5 UNLOCK aaa 2", "5 DISPATCH ccc 0",
        "6 EXIT ccc", "6 UNLOCK ccc 1",
        "END 6", "PROC aaa EXITED 5 3 0", "PROC bbb KILLED 4 2 0", "PROC ccc EXITED 6 3 0",
        "CPU 0 4 3", "CPU 1 2 1", "CPU 2 2 1"] + MUTEXES


def test_three_process_cycle():
    # aaa holds 1 and waits for 2, bbb holds 2 and waits for 3, ccc holds 3 and waits for 1. Period 2, NEWEST: ccc is
    # killed at t4; mutex 3 passes to bbb. No deadlock is left: aaa waits for bbb, which is ready.
    out = run(deadlock_spec(2, "NEWEST", cpus=3), """
        SPAWN at=0 name=aaa prio=5 prog=C1,L1,C1,L2,C1
        SPAWN at=0 name=bbb prio=5 prog=C1,L2,C1,L3,C1
        SPAWN at=0 name=ccc prio=5 prog=C1,L3,C1,L1,C1
    """)
    assert out[:16] == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "0 DISPATCH ccc 2",
        "1 LOCK aaa 1", "1 LOCK bbb 2", "1 LOCK ccc 3", "2 BLOCK aaa MUTEX", "2 BLOCK bbb MUTEX", "2 BLOCK ccc MUTEX",
        "4 DEADLOCK ccc", "4 KILLED ccc", "4 UNLOCK ccc 3", "4 LOCK bbb 3"]


def test_cpu_limit_kills_come_first():
    # cpulimit BEFORE with limit 4, 3 CPUs: ccc (C6) reaches 4 ticks at t3 and is killed at the start of t4, before
    # the deadlock of aaa and bbb is broken in the same tick.
    out = run(deadlock_spec(2, "NEWEST", cpus=3, cpulimit={"limit": 4, "check": "BEFORE"}), CROSS.format(a=5, b=5)
              + "SPAWN at=0 name=ccc prio=5 prog=C6")
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "0 DISPATCH ccc 2",
        "1 LOCK aaa 1", "1 LOCK bbb 2", "2 BLOCK aaa MUTEX", "2 BLOCK bbb MUTEX",
        "4 LIMIT ccc", "4 KILLED ccc", "4 DEADLOCK bbb", "4 KILLED bbb", "4 UNLOCK bbb 2", "4 LOCK aaa 2",
        "4 WAKE aaa", "4 DISPATCH aaa 0",
        "5 EXIT aaa", "5 UNLOCK aaa 1", "5 UNLOCK aaa 2",
        "END 5", "PROC aaa EXITED 5 3 0", "PROC bbb KILLED 4 2 0", "PROC ccc KILLED 4 4 0",
        "CPU 0 3 2", "CPU 1 2 1", "CPU 2 4 1"] + MUTEXES


def test_smoke_and_witnesses():
    smoke(["deadlock"], n_specs=10, n_workloads=10)
    found = witnessed_changes("deadlock")
    assert found.get("add", 0) >= 7
    assert found.get("Deadlocks are", 0) >= 6
    assert found.get("A deadlock is", 0) >= 6
