"""Spin locks on hand-checked workloads, derived from the texts of the Spin locks section."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

FREE = ["SPINLOCK 1 - 0 0", "SPINLOCK 2 - 0 0"]


def spin_spec(cpus, spin, count="TOTAL", policy="FCFS", slice_=3, **features):
    return spec_of(cpus=cpus, policy=policy, slice_=slice_,
                   features={"spinlock": {"spin": spin, "count": count}, **features})


def test_spinners_take_a_free_lock_in_cpu_order():
    # hold takes lock 1 at t1 and runs C3 in t1..t3. spa (CPU 1) and spb (CPU 2) reach O1 at t2 and spin; a spin
    # tick counts as CPU time and busy time, not as a tick of the C instruction. hold releases at t4 on CPU 0, before
    # CPU 1 is handled, so spa takes it in the same step and spb spins on. spa exits at t5 on CPU 1 and its
    # termination releases the lock, so that spb on CPU 2 takes it later in the same step.
    out = run(spin_spec(3, spin=5), """
        SPAWN at=0 name=hold prio=5 prog=C1,O1,C3,Z1,C1
        SPAWN at=0 name=spa prio=5 prog=C2,O1,C1
        SPAWN at=0 name=spb prio=5 prog=C2,O1,C1
    """)
    assert out == [
        "0 ARRIVE hold", "0 ARRIVE spa", "0 ARRIVE spb", "0 DISPATCH hold 0", "0 DISPATCH spa 1",
        "0 DISPATCH spb 2",
        "1 SPIN_LOCK hold 1",
        "2 SPIN spa 1", "2 SPIN spb 1",
        "4 SPIN_UNLOCK hold 1", "4 SPIN_LOCK spa 1",
        "5 EXIT hold", "5 EXIT spa", "5 SPIN_UNLOCK spa 1", "5 SPIN_LOCK spb 1",
        "6 EXIT spb", "6 SPIN_UNLOCK spb 1",
        "END 6", "PROC hold EXITED 5 5 0 0", "PROC spa EXITED 5 5 0 2", "PROC spb EXITED 6 6 0 3",
        "CPU 0 5 1", "CPU 1 5 1", "CPU 2 6 1",
    ] + FREE


def test_spinner_blocks_after_its_spin_count_and_the_release_serves_it_first():
    # With spin 2, blk spins in t1 and t2 and blocks at t3 with its count 2. late spins from t3. hold's release at
    # t5 passes the lock to blk, the first of the wait queue, before the spinner late, which then blocks at its
    # count 2 later in the same step. blk's exit at t6 passes the lock to late.
    out = run(spin_spec(3, spin=2), """
        SPAWN at=0 name=hold prio=5 prog=C1,O1,C4,Z1,C1
        SPAWN at=0 name=blk prio=5 prog=C1,O1,C1
        SPAWN at=2 name=late prio=5 prog=C1,O1,C1
    """)
    assert out == [
        "0 ARRIVE hold", "0 ARRIVE blk", "0 DISPATCH hold 0", "0 DISPATCH blk 1",
        "1 SPIN_LOCK hold 1", "1 SPIN blk 1",
        "2 ARRIVE late", "2 DISPATCH late 2",
        "3 BLOCK blk SPIN", "3 SPIN late 1",
        "5 SPIN_UNLOCK hold 1", "5 SPIN_LOCK blk 1", "5 WAKE blk", "5 BLOCK late SPIN", "5 DISPATCH blk 1",
        "6 EXIT hold", "6 EXIT blk", "6 SPIN_UNLOCK blk 1", "6 SPIN_LOCK late 1", "6 WAKE late",
        "6 DISPATCH late 0",
        "7 EXIT late", "7 SPIN_UNLOCK late 1",
        "END 7", "PROC hold EXITED 6 6 0 0", "PROC blk EXITED 6 4 0 2", "PROC late EXITED 7 4 0 2",
        "CPU 0 7 2", "CPU 1 4 2", "CPU 2 3 1",
    ] + FREE


ROUND_ROBIN = """
    SPAWN at=0 name=hol prio=5 prog=C1,O1,C5,Z1,C1
    SPAWN at=0 name=spi prio=5 prog=C1,O1,C1
"""


def test_total_count_blocks_a_spinner_across_its_time_slices():
    # RR with slices of 2 on one CPU, spin 3. spi spins in t3 (slice tick 2: it expires at t4), then in t6 and t7
    # after its next dispatch. With the count TOTAL, its count is 3 at t8, so that it blocks there; hol's release
    # at t10 passes the lock to it, and hol, which then expires, lets spi run at once.
    out = run(spin_spec(1, spin=3, count="TOTAL", policy="RR", slice_=2), ROUND_ROBIN)
    assert out == [
        "0 ARRIVE hol", "0 ARRIVE spi", "0 DISPATCH hol 0",
        "1 SPIN_LOCK hol 1",
        "2 EXPIRE hol", "2 DISPATCH spi 0",
        "3 SPIN spi 1",
        "4 EXPIRE spi", "4 DISPATCH hol 0",
        "6 EXPIRE hol", "6 DISPATCH spi 0",
        "8 BLOCK spi SPIN", "8 DISPATCH hol 0",
        "10 SPIN_UNLOCK hol 1", "10 SPIN_LOCK spi 1", "10 WAKE spi", "10 EXPIRE hol", "10 DISPATCH spi 0",
        "11 EXIT spi", "11 SPIN_UNLOCK spi 1", "11 DISPATCH hol 0",
        "12 EXIT hol",
        "END 12", "PROC hol EXITED 12 7 5 0", "PROC spi EXITED 11 5 4 3", "CPU 0 12 7",
    ] + FREE


def test_row_count_starts_again_at_every_dispatch():
    # With the count ROW, spi's count goes back to 0 at its dispatch at t6, so that it is only 2 at t8: it goes on
    # spinning and expires. hol's release at t10 finds the wait queue empty and the lock becomes free; spi, dispatched
    # again at t10, spins in t10 and takes the lock at t11.
    out = run(spin_spec(1, spin=3, count="ROW", policy="RR", slice_=2), ROUND_ROBIN)
    assert out == [
        "0 ARRIVE hol", "0 ARRIVE spi", "0 DISPATCH hol 0",
        "1 SPIN_LOCK hol 1",
        "2 EXPIRE hol", "2 DISPATCH spi 0",
        "3 SPIN spi 1",
        "4 EXPIRE spi", "4 DISPATCH hol 0",
        "6 EXPIRE hol", "6 DISPATCH spi 0",
        "8 EXPIRE spi", "8 DISPATCH hol 0",
        "10 SPIN_UNLOCK hol 1", "10 EXPIRE hol", "10 DISPATCH spi 0",
        "11 SPIN_LOCK spi 1",
        "12 EXIT spi", "12 SPIN_UNLOCK spi 1", "12 DISPATCH hol 0",
        "13 EXIT hol",
        "END 13", "PROC hol EXITED 13 7 6 0", "PROC spi EXITED 12 6 6 4", "CPU 0 13 7",
    ] + FREE


def test_switch_ticks_are_not_spin_ticks_and_the_timeline_shows_spinning():
    # Switches of 1 tick. spi's switch takes t2; it runs C1 in t3 and spins in t4 and t5 while hol waits for I/O
    # and then in the ready queue (FCFS never preempts). With spin 2 it blocks at t6. hol's switch takes t6, and its
    # release at t8 passes the lock to spi, whose switch takes t9. The timeline shows the spin ticks as spi's.
    spec = spin_spec(1, spin=2, switchcost={"cost": 1, "migrate": 0}, timeline={"gaps": "SHOW", "form": "LENGTH"})
    out = run(spec, """
        SPAWN at=0 name=hol prio=5 prog=C1,O1,C1,I3,C1,Z1,C1
        SPAWN at=0 name=spi prio=5 prog=C1,O1,C1
    """)
    assert out == [
        "0 ARRIVE hol", "0 ARRIVE spi", "0 DISPATCH hol 0",
        "1 SPIN_LOCK hol 1",
        "2 BLOCK hol IO", "2 DISPATCH spi 0", "2 SWITCH spi 1",
        "4 SPIN spi 1",
        "5 WAKE hol",
        "6 BLOCK spi SPIN", "6 DISPATCH hol 0", "6 SWITCH hol 1",
        "8 SPIN_UNLOCK hol 1", "8 SPIN_LOCK spi 1", "8 WAKE spi",
        "9 EXIT hol", "9 DISPATCH spi 0", "9 SWITCH spi 1",
        "11 EXIT spi", "11 SPIN_UNLOCK spi 1",
        "END 11", "PROC hol EXITED 9 4 1 0 1", "PROC spi EXITED 11 4 3 2 2", "CPU 0 8 4",
    ] + FREE + ["TIMELINE 0 hol:2 -:1 spi:3 -:1 hol:2 -:1 spi:1"]


def test_spin_ticks_count_for_the_quota_and_a_throttled_spinner_spins_again():
    # spi, of group 1 with a budget of 3 per period of 8, runs C1 in t0 and spins in t1 and t2: its group's use is
    # 3, so it is throttled at t3 until t8. The lock is free from t7 on, but spi spins once more in t8 after its
    # dispatch and takes the lock only in the completion step of t9.
    spec = spin_spec(2, spin=6, quota={"period": 8, "budgets": (3, 3)})
    out = run(spec, """
        SPAWN at=0 name=hol prio=5 prog=C1,O1,C6,Z1,C1
        SPAWN at=0 name=spi prio=5 prog=C1,O1,C1 group=1
    """)
    assert out == [
        "0 ARRIVE hol", "0 ARRIVE spi", "0 DISPATCH hol 0", "0 DISPATCH spi 1",
        "1 SPIN_LOCK hol 1", "1 SPIN spi 1",
        "3 BLOCK spi QUOTA",
        "7 SPIN_UNLOCK hol 1",
        "8 EXIT hol", "8 WAKE spi", "8 DISPATCH spi 0",
        "9 SPIN_LOCK spi 1",
        "10 EXIT spi", "10 SPIN_UNLOCK spi 1",
        "END 10", "PROC hol EXITED 8 8 0 0", "PROC spi EXITED 10 5 0 3", "CPU 0 10 2", "CPU 1 3 1",
    ] + FREE + ["GROUP 1 5 1", "GROUP 2 0 0"]


def test_killed_holder_releases_its_lock():
    # hol holds lock 2 from t1; spi spins from t2. The kill of hol at t4 releases the lock in its clean-up; spi
    # spins once more in t4 and takes the lock at t5.
    out = run(spin_spec(2, spin=5, kill={"blocked": "NOW"}), """
        SPAWN at=0 name=hol prio=5 prog=C1,O2,C9,Z2,C1
        SPAWN at=0 name=spi prio=5 prog=C2,O2,C1
        KILL at=4 name=hol
    """)
    assert out == [
        "0 ARRIVE hol", "0 ARRIVE spi", "0 DISPATCH hol 0", "0 DISPATCH spi 1",
        "1 SPIN_LOCK hol 2",
        "2 SPIN spi 2",
        "4 KILLED hol", "4 SPIN_UNLOCK hol 2",
        "5 SPIN_LOCK spi 2",
        "6 EXIT spi", "6 SPIN_UNLOCK spi 2",
        "END 6", "PROC hol KILLED 4 4 0 0", "PROC spi EXITED 6 6 0 3", "CPU 0 4 1", "CPU 1 6 1",
    ] + FREE


def test_smoke():
    smoke(["spinlock"])
    smoke(["spinlock", "switchcost", "idle", "quota", "cpulimit", "stop", "mutex", "fair", "mlfq", "aging",
           "wakeboost", "timeline", "hotplug", "kill"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("spinlock", n_specs=10)
    assert found.get("add", 0) >= 8, found
    assert found.get("A spinner", 0) >= 7, found
    assert found.get("The spin count of a spinner", 0) >= 5, found
