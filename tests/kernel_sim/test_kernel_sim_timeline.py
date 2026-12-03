"""CPU timeline on hand-checked workloads: runs, idle runs, both forms, and ticks in which a process does not run."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

ONE_CPU = """
    SPAWN at=0 name=aaa prio=5 prog=C3,I2,C1
"""
# aaa runs ticks 0 and 1, expires at 2 and is dispatched again on CPU 0, runs tick 2, blocks at 3 until 5, runs
# tick 5 and exits at 6. Ticks 0 to 2 make one run although aaa was dispatched twice in them.
ONE_CPU_EVENTS = ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "2 EXPIRE aaa", "2 DISPATCH aaa 0", "3 BLOCK aaa IO",
                  "5 WAKE aaa", "5 DISPATCH aaa 0", "6 EXIT aaa", "END 6", "PROC aaa EXITED 6 4 0", "CPU 0 4 3"]


def test_the_four_forms():
    expected = {("SHOW", "SPAN"): "aaa:0-2 -:3-4 aaa:5-5", ("SHOW", "LENGTH"): "aaa:3 -:2 aaa:1",
                ("HIDE", "SPAN"): "aaa:0-2 aaa:5-5", ("HIDE", "LENGTH"): "aaa:3 aaa:1"}
    for (gaps, form), runs in expected.items():
        spec = spec_of(cpus=1, policy="RR", slice_=2, features={"timeline": {"gaps": gaps, "form": form}})
        assert run(spec, ONE_CPU) == ONE_CPU_EVENTS + [f"TIMELINE 0 {runs}"]


def test_processes_in_turn_make_separate_runs():
    spec = spec_of(cpus=1, policy="RR", slice_=1, features={"timeline": {"gaps": "SHOW", "form": "SPAN"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C2
        SPAWN at=0 name=bbb prio=5 prog=C1
    """)
    # aaa runs tick 0, bbb tick 1, aaa tick 2.
    assert out[-1] == "TIMELINE 0 aaa:0-0 bbb:1-1 aaa:2-2"


def test_switch_ticks_and_an_unused_cpu():
    workload = """
        SPAWN at=0 name=aaa prio=5 prog=C2
        SPAWN at=2 name=bbb prio=5 prog=C1
    """
    # aaa runs ticks 0 and 1 on CPU 0. At 2, bbb takes CPU 0 after aaa: it switches in tick 2, so that CPU 0 runs
    # no process in tick 2, and runs tick 3. CPU 1 runs nothing in ticks 0 to 3.
    events = ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "2 EXIT aaa", "2 ARRIVE bbb", "2 DISPATCH bbb 0", "2 SWITCH bbb 1",
              "4 EXIT bbb", "END 4", "PROC aaa EXITED 2 2 0 0", "PROC bbb EXITED 4 1 0 1", "CPU 0 3 2", "CPU 1 0 0"]
    switchcost = {"cost": 1, "migrate": 0}
    spec = spec_of(cpus=2, policy="FCFS", features={"switchcost": switchcost,
                                                    "timeline": {"gaps": "HIDE", "form": "LENGTH"}})
    assert run(spec, workload) == events + ["TIMELINE 0 aaa:2 bbb:1", "TIMELINE 1"]
    spec = spec_of(cpus=2, policy="FCFS", features={"switchcost": switchcost,
                                                    "timeline": {"gaps": "SHOW", "form": "SPAN"}})
    assert run(spec, workload) == events + ["TIMELINE 0 aaa:0-1 -:2-2 bbb:3-3", "TIMELINE 1 -:0-3"]


def test_timeline_smoke_and_witnesses():
    smoke(["timeline"], n_specs=10, n_workloads=10)
    smoke(["timeline", "switchcost", "idle", "hotplug", "fork", "kill"], n_specs=10, n_workloads=10, seed=5)
    found = witnessed_changes("timeline")
    assert found.get("add", 0) >= 8
    assert all(n >= 6 for key, n in found.items() if key != "add"), found
