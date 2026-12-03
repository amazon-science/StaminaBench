"""The profile on hand-checked workloads. Every expected output was derived from the texts of the specification, tick
by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


@pytest.mark.parametrize("order,lines", [("CREATION", ["PROFILE aaa 1", "PROFILE bbb 2"]),
                                         ("SAMPLES", ["PROFILE bbb 2", "PROFILE aaa 1"])])
def test_samples_and_report_order(order, lines):
    # FCFS, one CPU, a sample every 2 ticks. aaa runs tick 0 and exits at 1; bbb runs ticks 1 to 4 and exits at 5.
    # Samples at 0 (aaa), 2 and 4 (bbb).
    spec = spec_of(cpus=1, policy="FCFS", features={"profile": {"period": 2, "order": order}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1
        SPAWN at=0 name=bbb prio=5 prog=C4
    """)
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 SAMPLE aaa", "1 EXIT aaa",
                   "1 DISPATCH bbb 0", "2 SAMPLE bbb", "4 SAMPLE bbb", "5 EXIT bbb", "END 5", "PROC aaa EXITED 1 1 0",
                   "PROC bbb EXITED 5 4 1", "CPU 0 5 2"] + lines


def test_switch_ticks_and_the_load_line_first():
    # FCFS, two CPUs, a switch of 1 tick; profile and load average every 3 ticks, k = 2, without blocked processes.
    # t0: aaa runs on CPU 0, CPU 1 is idle: the LOAD line (n = 1, a = 50) comes before the sample `aaa -`.
    # t3: aaa exited; ccc, dispatched on CPU 0 after aaa, is in its switch and does not run, so CPU 0 has `-`; bbb
    # runs on CPU 1. The load counts ccc, which is RUNNING: n = 2, a = ⌊250 / 2⌋ = 125.
    spec = spec_of(cpus=2, policy="FCFS",
                   features={"switchcost": {"cost": 1, "migrate": 0},
                             "loadavg": {"period": 3, "k": 2, "blocked": False},
                             "profile": {"period": 3, "order": "SAMPLES"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C3
        SPAWN at=1 name=bbb prio=5 prog=C4
        SPAWN at=1 name=ccc prio=5 prog=C2
    """)
    # bbb runs ticks 1 to 4 on CPU 1 and exits at 5; ccc runs ticks 4 and 5 and exits at 6. Samples: aaa 1, bbb 1,
    # ccc 0; in order of samples, ties in creation order.
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "0 LOAD 1 50", "0 SAMPLE aaa -", "1 ARRIVE bbb",
                   "1 ARRIVE ccc", "1 DISPATCH bbb 1", "3 EXIT aaa", "3 DISPATCH ccc 0", "3 SWITCH ccc 1",
                   "3 LOAD 2 125", "3 SAMPLE - bbb", "5 EXIT bbb", "6 EXIT ccc", "END 6", "PROC aaa EXITED 3 3 0 0",
                   "PROC bbb EXITED 5 4 0 0", "PROC ccc EXITED 6 2 2 1", "CPU 0 5 2", "CPU 1 4 1",
                   "PROFILE aaa 1", "PROFILE bbb 1", "PROFILE ccc 0"]


def test_a_sleeping_cpu_writes_first():
    # FCFS, two CPUs; an idle CPU sleeps after 1 idle tick. At the end of the run step of t0, CPU 1 goes to sleep
    # (CPU_SLEEP), then the load (n = 1, ⌊100 / 2⌋ = 50) and the sample are written.
    spec = spec_of(cpus=2, policy="FCFS",
                   features={"idle": {"after": 1, "wake": 1}, "loadavg": {"period": 2, "k": 2, "blocked": False},
                             "profile": {"period": 2, "order": "CREATION"}})
    out = run(spec, "SPAWN at=0 name=aaa prio=5 prog=C2")
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "0 CPU_SLEEP 1", "0 LOAD 1 50", "0 SAMPLE aaa -",
                   "2 EXIT aaa", "END 2", "PROC aaa EXITED 2 2 0", "CPU 0 2 1", "CPU 1 0 0", "IDLE 0 0 0",
                   "IDLE 1 1 0", "PROFILE aaa 1"]


def test_profile_smoke_and_witnesses():
    smoke(["profile"], n_specs=8, n_workloads=8)
    smoke(["profile", "loadavg", "switchcost", "idle", "hotplug", "fork"], n_specs=8, n_workloads=8, seed=8)
    found = witnessed_changes("profile")
    assert found.get("add", 0) >= 8, found
    assert found.get("The profile", 0) >= 6 and found.get("The profile lines of the report", 0) >= 6, found
