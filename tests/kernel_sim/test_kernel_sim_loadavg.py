"""The load average on hand-checked workloads. Every expected output was derived from the texts of the
specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


@pytest.mark.parametrize("blocked,loads", [
    # Samples at 0, 2 and 4, k = 4: a' = ⌊(3a + 100n) / 4⌋. Without the blocked process: n = 1, 1, 0 gives
    # ⌊100 / 4⌋ = 25, ⌊175 / 4⌋ = 43, ⌊129 / 4⌋ = 32. With it: n = 1, 2, 1 gives 25, ⌊275 / 4⌋ = 68, ⌊304 / 4⌋ = 76.
    (False, ["0 LOAD 1 25", "2 LOAD 1 43", "4 LOAD 0 32"]),
    (True, ["0 LOAD 1 25", "2 LOAD 2 68", "4 LOAD 1 76"]),
])
def test_samples_and_average(blocked, loads):
    # FCFS, one CPU. aaa runs ticks 0 and 1, blocks at 2 until 5; bbb runs 2 and 3 and exits at 4; aaa runs 5 and
    # exits at 6. The simulation ends at 6, which has no run step and no sample.
    spec = spec_of(cpus=1, policy="FCFS", features={"loadavg": {"period": 2, "k": 4, "blocked": blocked}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C2,I3,C1
        SPAWN at=1 name=bbb prio=5 prog=C2
    """)
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", loads[0], "1 ARRIVE bbb", "2 BLOCK aaa IO", "2 DISPATCH bbb 0",
                   loads[1], "4 EXIT bbb", loads[2], "5 WAKE aaa", "5 DISPATCH aaa 0", "6 EXIT aaa", "END 6",
                   "PROC aaa EXITED 6 3 0", "PROC bbb EXITED 4 2 1", "CPU 0 5 3"]


def test_stopped_and_switching_processes():
    # FCFS, two CPUs, a switch of 1 tick; samples at 0, 2 and 4, k = 2: a' = ⌊(a + 100n) / 2⌋, BLOCKED counts.
    # t0: bbb is stopped while READY, before the dispatch step; aaa runs on CPU 0: n = 1 (a STOPPED process does not
    # count), a = 50. t2: ccc exited on CPU 1, bbb is continued and dispatched there after ccc, so it is in its
    # switch in tick 2, but RUNNING: n = 2, a = ⌊250 / 2⌋ = 125. t4: aaa exited at 3, bbb runs: n = 1, a = 112.
    spec = spec_of(cpus=2, policy="FCFS",
                   features={"stop": {"cont_queue": "TAIL", "slice": "NEW"}, "switchcost": {"cost": 1, "migrate": 0},
                             "loadavg": {"period": 2, "k": 2, "blocked": True}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C3
        SPAWN at=0 name=bbb prio=5 prog=C2
        STOP at=0 name=bbb
        SPAWN at=1 name=ccc prio=5 prog=C1
        CONT at=2 name=bbb
    """)
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 STOPPED bbb", "0 DISPATCH aaa 0", "0 LOAD 1 50",
                   "1 ARRIVE ccc", "1 DISPATCH ccc 1", "2 EXIT ccc", "2 CONTINUED bbb", "2 DISPATCH bbb 1",
                   "2 SWITCH bbb 1", "2 LOAD 2 125", "3 EXIT aaa", "4 LOAD 1 112", "5 EXIT bbb", "END 5",
                   "PROC aaa EXITED 3 3 0 0", "PROC bbb EXITED 5 2 0 1", "PROC ccc EXITED 2 1 0 0", "CPU 0 3 1",
                   "CPU 1 3 2"]


def test_loadavg_smoke_and_witnesses():
    smoke(["loadavg"], n_specs=8, n_workloads=8)
    smoke(["loadavg", "stop", "switchcost", "idle", "memory", "maxprocs"], n_specs=8, n_workloads=8, seed=7)
    found = witnessed_changes("loadavg")
    assert found.get("add", 0) >= 8, found
    assert all(found.get(key, 0) >= 6 for key in ("The load is", "The load average", "The load")), found
