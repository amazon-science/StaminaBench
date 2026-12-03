"""Trylock on hand-checked workloads, derived from the texts of the Trylock section."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

MUTEX = ["MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0"]


def trylock_spec(fail, slice_mode="NEW", extra=None, **core):
    features = {"mutex": {"handoff": "FIFO"}, "trylock": {"fail": fail, "slice": slice_mode}}
    features.update(extra or {})
    return spec_of(features=features, **core)


def test_a_failed_j_goes_on_and_a_later_j_takes_the_free_mutex():
    # FCFS on 2 CPUs. At t2 hog holds mutex 1, so the J1 of tap fails and tap goes on at once; its U1 at t3 does
    # nothing. hog unlocks mutex 1 at t5, so the second J1 of tap at t9 takes it, and tap unlocks it at t10.
    out = run(trylock_spec("GO_ON", cpus=2, policy="FCFS"), """
        SPAWN at=0 name=hog prio=5 prog=C1,L1,C4,U1,C1
        SPAWN at=0 name=tap prio=5 prog=C2,J1,C1,U1,C6,J1,C1,U1,C1
    """)
    assert out == [
        "0 ARRIVE hog", "0 ARRIVE tap", "0 DISPATCH hog 0", "0 DISPATCH tap 1",
        "1 LOCK hog 1",
        "2 TRYFAIL tap 1",
        "5 UNLOCK hog 1",
        "6 EXIT hog",
        "9 LOCK tap 1",
        "10 UNLOCK tap 1",
        "11 EXIT tap",
        "END 11", "PROC hog EXITED 6 6 0", "PROC tap EXITED 11 11 0", "CPU 0 6 1", "CPU 1 11 1",
    ] + MUTEX


ROUND = """
    SPAWN at=0 name=hog prio=5 prog=C1,L1,C6,U1,C1
    SPAWN at=0 name=tap prio=5 prog=C1,J1,C5
"""
ROUND_HEAD = ["0 ARRIVE hog", "0 ARRIVE tap", "0 DISPATCH hog 0", "1 LOCK hog 1", "4 EXPIRE hog",
              "4 DISPATCH tap 0", "5 TRYFAIL tap 1"]


def test_go_on_stays_in_the_time_slice():
    # RR with slices of 4 on 1 CPU. tap runs 1 tick at t4, its J1 fails at t5, and it goes on in the same time slice:
    # it expires at t8 after 4 ticks, and hog finishes its hold.
    out = run(trylock_spec("GO_ON", cpus=1, policy="RR", slice_=4), ROUND)
    assert out == ROUND_HEAD + [
        "8 EXPIRE tap", "8 DISPATCH hog 0",
        "11 UNLOCK hog 1",
        "12 EXIT hog", "12 DISPATCH tap 0",
        "14 EXIT tap",
        "END 14", "PROC hog EXITED 12 8 4", "PROC tap EXITED 14 6 8", "CPU 0 14 4",
    ] + MUTEX


@pytest.mark.parametrize("slice_mode,expire", [("NEW", 13), ("KEEP", 12)])
def test_yield_gives_up_the_cpu(slice_mode, expire):
    # The J1 of tap fails at t5 and tap gives up its CPU: it enters the ready queue behind hog, which runs until it
    # exits at t9. tap had run 1 tick of its time slice: with NEW it gets 4 ticks at t9 and expires at t13; with KEEP
    # it has 3 ticks left and expires at t12. Then it runs the rest of its C5 and exits at t14.
    out = run(trylock_spec("YIELD", slice_mode, cpus=1, policy="RR", slice_=4), ROUND)
    assert out == ROUND_HEAD + [
        "5 DISPATCH hog 0",
        "8 UNLOCK hog 1",
        "9 EXIT hog", "9 DISPATCH tap 0",
        f"{expire} EXPIRE tap", f"{expire} DISPATCH tap 0",
        "14 EXIT tap",
        "END 14", "PROC hog EXITED 9 8 1", "PROC tap EXITED 14 6 8", "CPU 0 14 5",
    ] + MUTEX


def test_keep_after_a_whole_time_slice():
    # RR with slices of 2. tap runs its C2 in a whole time slice (t2, t3), and its J1 fails at t4, before the expiry
    # check: it gives up its CPU and keeps the time slice with 2 ticks run. When it is dispatched at t6 it runs one
    # tick, and the completion step of t7 finds a whole time slice run, so it expires.
    out = run(trylock_spec("YIELD", "KEEP", cpus=1, policy="RR", slice_=2), """
        SPAWN at=0 name=hog prio=5 prog=C1,L1,C5,U1,C1
        SPAWN at=0 name=tap prio=5 prog=C2,J1,C3
    """)
    assert out == [
        "0 ARRIVE hog", "0 ARRIVE tap", "0 DISPATCH hog 0",
        "1 LOCK hog 1",
        "2 EXPIRE hog", "2 DISPATCH tap 0",
        "4 TRYFAIL tap 1", "4 DISPATCH hog 0",
        "6 EXPIRE hog", "6 DISPATCH tap 0",
        "7 EXPIRE tap", "7 DISPATCH hog 0",
        "9 UNLOCK hog 1", "9 EXPIRE hog", "9 DISPATCH tap 0",
        "11 EXIT tap", "11 DISPATCH hog 0",
        "12 EXIT hog",
        "END 12", "PROC hog EXITED 12 7 5", "PROC tap EXITED 11 5 6", "CPU 0 12 7",
    ] + MUTEX


def test_a_failed_j_never_waits_so_nothing_is_inherited():
    # PRIORITY on 1 CPU with inheritance. high (9) preempts low at t1; its J1 fails at t2, and it gives up its CPU
    # but is dispatched again at once, as the most urgent ready process. high never waits for mutex 1, so low keeps
    # its priority 1, and mid (5) runs before low at t3.
    spec = trylock_spec("YIELD", cpus=1, policy="PRIORITY", slice_=10, preempt=True, urgent="HIGH",
                        extra={"inherit": {"reach": "DIRECT", "mode": "MOST"}})
    out = run(spec, """
        SPAWN at=0 name=low prio=1 prog=C1,L1,C4,U1,C1
        SPAWN at=1 name=high prio=9 prog=C1,J1,C1
        SPAWN at=2 name=mid prio=5 prog=C2
    """)
    assert out == [
        "0 ARRIVE low", "0 DISPATCH low 0",
        "1 LOCK low 1", "1 ARRIVE high", "1 PREEMPT low", "1 DISPATCH high 0",
        "2 TRYFAIL high 1", "2 ARRIVE mid", "2 DISPATCH high 0",
        "3 EXIT high", "3 DISPATCH mid 0",
        "5 EXIT mid", "5 DISPATCH low 0",
        "9 UNLOCK low 1",
        "10 EXIT low",
        "END 10", "PROC low EXITED 10 6 4", "PROC high EXITED 3 2 0", "PROC mid EXITED 5 2 1", "CPU 0 10 5",
    ] + MUTEX


def test_smoke():
    smoke(["trylock"], n_specs=10)
    smoke(["trylock", "ceiling", "locktimeout", "inherit", "condvar", "deadlock", "stop", "mlfq"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("trylock", n_specs=20, seed=1)
    assert found.get("add", 0) >= 15, found
    assert found.get("A process whose J instruction fails", 0) >= 15, found
    # The slice change exists only under a policy with time slices when a failed J gives up the CPU.
    assert found.get("A process that gives up its CPU after a failed J instruction", 0) >= 5, found
