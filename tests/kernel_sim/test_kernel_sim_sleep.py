"""The sleep feature (instruction S) on hand-checked workloads. Every expected output was derived from the texts of
the specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def sleep_spec(mode, cpus=1, **extra):
    features = dict(extra)
    features["sleep"] = {"mode": mode}
    return spec_of(cpus=cpus, policy="FCFS", features=features)


@pytest.mark.parametrize("mode,prog,wake", [
    ("FOR", "C2,S3,C1", 5), ("UNTIL", "C2,S3,C1", 3),  # S3 taken at t2: 2 + 3, or (⌊2 / 3⌋ + 1) × 3
    ("FOR", "C3,S2,C1", 5), ("UNTIL", "C3,S2,C1", 4),  # S2 taken at t3: 3 + 2, or (⌊3 / 2⌋ + 1) × 2
    ("UNTIL", "C3,S3,C1", 6),  # t3 is a multiple of 3: the next one, 6
])
def test_sleep_end(mode, prog, wake):
    out = run(sleep_spec(mode), f"SPAWN at=0 name=aaa prio=5 prog={prog}")
    took = int(prog[1])
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", f"{took} BLOCK aaa SLEEP", f"{wake} WAKE aaa",
                   f"{wake} DISPATCH aaa 0", f"{wake + 1} EXIT aaa", f"END {wake + 1}", f"PROC aaa EXITED {wake + 1} "
                   f"{took + 1} 0", "CPU 0 %d 2" % (took + 1)]


def test_sleep_and_io_wake_in_block_order():
    # 2 CPUs. aaa sleeps at t1 until t5, bbb blocks on I/O at t2 until t5: they wake in the order in which they
    # blocked, aaa first.
    out = run(sleep_spec("FOR", cpus=2), """
        SPAWN at=0 name=aaa prio=5 prog=C1,S4,C1
        SPAWN at=0 name=bbb prio=5 prog=C2,I3,C1
    """)
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 BLOCK aaa SLEEP",
                   "2 BLOCK bbb IO", "5 WAKE aaa", "5 WAKE bbb", "5 DISPATCH aaa 0", "5 DISPATCH bbb 1",
                   "6 EXIT aaa", "6 EXIT bbb",
                   "END 6", "PROC aaa EXITED 6 2 0", "PROC bbb EXITED 6 3 0", "CPU 0 2 2", "CPU 1 3 2"]


def test_pending_kill_of_a_sleeper():
    # A sleep is a wait: with kill ON_WAKE, a KILL of the sleeping aaa is pending, and aaa is killed when its sleep
    # ends, in the wakeups step of t4. The end check of t4 came before it, so the run ends at t5.
    out = run(sleep_spec("FOR", kill={"blocked": "ON_WAKE"}), """
        SPAWN at=0 name=aaa prio=5 prog=C1,S3,C1
        KILL at=2 name=aaa
    """)
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 BLOCK aaa SLEEP", "2 KILL_PENDING aaa", "4 KILLED aaa",
                   "END 5", "PROC aaa KILLED 4 1 0", "CPU 0 1 1"]


def test_smoke_and_witnesses():
    smoke(["sleep"], n_specs=10, n_workloads=10)
    found = witnessed_changes("sleep")
    assert found.get("add", 0) >= 7
    assert found.get("The sleep of an `S<n>` instruction", 0) >= 6
