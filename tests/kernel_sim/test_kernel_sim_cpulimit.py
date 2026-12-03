"""The cpulimit feature (CPU time limit) on hand-checked workloads. Every expected output was derived from the texts
of the specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

MUTEXES = ["MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0"]


def limit_spec(check, limit=3, cpus=1, policy="FCFS", **extra):
    features = dict(extra)
    features["cpulimit"] = {"limit": limit, "check": check}
    return spec_of(cpus=cpus, policy=policy, slice_=2, features=features)


@pytest.mark.parametrize("check", ["BEFORE", "AFTER"])
def test_limit_at_the_end_of_the_program(check):
    # Limit 3. aaa (C3) reaches 3 ticks in the run step of t2 and ends its program there. BEFORE: at the start of
    # t3 it is killed and does not take its next instruction. AFTER: it exits in the completion step of t3 and is
    # not killed. bbb (C5) reaches the limit at t5 and is killed at t6 in both cases.
    out = run(limit_spec(check), """
        SPAWN at=0 name=aaa prio=5 prog=C3
        SPAWN at=0 name=bbb prio=5 prog=C5
    """)
    first = ["3 LIMIT aaa", "3 KILLED aaa"] if check == "BEFORE" else ["3 EXIT aaa"]
    state = "KILLED" if check == "BEFORE" else "EXITED"
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0"] + first + [
        "3 DISPATCH bbb 0", "6 LIMIT bbb", "6 KILLED bbb",
        "END 6", f"PROC aaa {state} 3 3 0", "PROC bbb KILLED 6 3 3", "CPU 0 6 2"]


@pytest.mark.parametrize("check", ["BEFORE", "AFTER"])
def test_limit_kill_releases_a_mutex(check):
    # 2 CPUs. aaa takes mutex 1 at t1, bbb blocks on it. aaa reaches 3 ticks at t2. BEFORE: killed at the start of
    # t3, before it takes I2. AFTER: it first takes I2 and blocks, then is killed from its wait. Either way the clean-
    # up releases mutex 1 at once: bbb takes it and wakes, and is dispatched on CPU 0.
    out = run(limit_spec(check, cpus=2, mutex={"handoff": "FIFO"}), """
        SPAWN at=0 name=aaa prio=5 prog=C1,L1,C2,I2,C1
        SPAWN at=0 name=bbb prio=5 prog=C1,L1,C1
    """)
    block = [] if check == "BEFORE" else ["3 BLOCK aaa IO"]
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 LOCK aaa 1",
                   "1 BLOCK bbb MUTEX"] + block + [
        "3 LIMIT aaa", "3 KILLED aaa", "3 UNLOCK aaa 1", "3 LOCK bbb 1", "3 WAKE bbb", "3 DISPATCH bbb 0",
        "4 EXIT bbb", "4 UNLOCK bbb 1",
        "END 4", "PROC aaa KILLED 3 3 0", "PROC bbb EXITED 4 2 0", "CPU 0 4 2", "CPU 1 1 1"] + MUTEXES


@pytest.mark.parametrize("check", ["BEFORE", "AFTER"])
def test_expire_and_limit_in_cpu_order(check):
    # RR, slice 2, limit 2, 2 CPUs. aaa (C4) and bbb (C3) both reach the limit at t1. BEFORE: both are killed at the
    # start of t2, CPU 0 first. AFTER: in the completion step of t2 both expire first (CPU 0, then CPU 1), and then
    # each is killed from the ready queue, CPU 0 first, its clean-up done before the next CPU.
    out = run(limit_spec(check, limit=2, cpus=2, policy="RR"), """
        SPAWN at=0 name=aaa prio=5 prog=C4
        SPAWN at=0 name=bbb prio=5 prog=C3
    """)
    expire = [] if check == "BEFORE" else ["2 EXPIRE aaa", "2 EXPIRE bbb"]
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1"] + expire + [
        "2 LIMIT aaa", "2 KILLED aaa", "2 LIMIT bbb", "2 KILLED bbb",
        "END 2", "PROC aaa KILLED 2 2 0", "PROC bbb KILLED 2 2 0", "CPU 0 2 1", "CPU 1 2 1"]


def test_after_check_kills_after_the_next_instruction_and_spares_the_child():
    # AFTER, limit 2. par (C2,F,C2) reaches 2 ticks at t1; at t2 it forks par.1, goes on, and is then killed. The
    # child starts with a CPU time of 0 and runs its C2.
    spec = limit_spec("AFTER", limit=2, fork={"child_queue": "TAIL", "child_prio": "SAME"})
    out = run(spec, "SPAWN at=0 name=par prio=5 prog=C2,F,C2")
    assert out == ["0 ARRIVE par", "0 DISPATCH par 0", "2 FORK par par.1", "2 LIMIT par", "2 KILLED par",
                   "2 DISPATCH par.1 0", "4 EXIT par.1",
                   "END 4", "PROC par KILLED 2 2 0 -", "PROC par.1 EXITED 4 2 0 par", "CPU 0 4 2"]


def test_smoke_and_witnesses():
    smoke(["cpulimit"], n_specs=10, n_workloads=10)
    found = witnessed_changes("cpulimit")
    assert found.get("add", 0) >= 7
    assert found.get("A process that reached the CPU time limit is", 0) >= 6
    assert sum(n for key, n in found.items() if key.startswith("The CPU time limit changes")) >= 6
