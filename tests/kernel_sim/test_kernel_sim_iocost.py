"""I/O cost on hand-checked workloads: the reload at the first dispatch after an I instruction, on another CPU only,
the order of the events, a single reload per I instruction, and SJF reading the ticks left before the reload."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_reload_at_first_dispatch():
    spec = spec_of(cpus=1, policy="FCFS", features={"iocost": {"extra": 2, "where": "ANY"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I2,C1
        SPAWN at=0 name=bbb prio=5 prog=C4
    """)
    # aaa blocks at 1 until 3 and waits behind bbb until 5; at that dispatch its C1 gets 2 more ticks, which it
    # runs in ticks 5 to 7.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "1 BLOCK aaa IO", "1 DISPATCH bbb 0", "3 WAKE aaa",
        "5 EXIT bbb", "5 DISPATCH aaa 0", "5 RELOAD aaa 2", "8 EXIT aaa",
        "END 8", "PROC aaa EXITED 8 4 2", "PROC bbb EXITED 5 4 1", "CPU 0 8 3",
    ]


def test_reload_only_on_another_cpu_after_switch():
    spec = spec_of(cpus=2, policy="FCFS", features={"switchcost": {"cost": 1, "migrate": 0},
                                                    "iocost": {"extra": 1, "where": "OTHER"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C2
        SPAWN at=0 name=bbb prio=5 prog=C1,I1,C1,I1,C1
    """)
    # bbb takes its first I on CPU 1 and is dispatched at 2 on CPU 0, after aaa: a switch of 1 tick, then the
    # reload of 1 tick, written after SWITCH; it runs its C1 + 1 in ticks 3 and 4. Its second I is on CPU 0, and it
    # is dispatched on CPU 0 again at 6: no switch and no reload.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 BLOCK bbb IO", "2 EXIT aaa",
        "2 WAKE bbb", "2 DISPATCH bbb 0", "2 SWITCH bbb 1", "2 RELOAD bbb 1", "5 BLOCK bbb IO", "6 WAKE bbb",
        "6 DISPATCH bbb 0", "7 EXIT bbb",
        "END 7", "PROC aaa EXITED 2 2 0 0", "PROC bbb EXITED 7 4 0 1", "CPU 0 5 3", "CPU 1 1 1",
    ]


WORKLOAD_OFFLINE = """
    SPAWN at=0 name=aaa prio=5 prog=C1,I1,C2
    CPUOFF at=3 cpu=0
"""


def test_one_reload_per_i_instruction():
    spec = spec_of(cpus=2, policy="FCFS", features={"hotplug": {"evicted": "HEAD", "keep": False},
                                                    "iocost": {"extra": 2, "where": "ANY"}})
    out = run(spec, WORKLOAD_OFFLINE)
    # aaa reloads at its dispatch at 2 (C2 + 2 = 4 ticks), runs 1 of them, and leaves CPU 0 at 3; its dispatch on
    # CPU 1 is not the first one after the I, so it runs the 3 ticks left in ticks 3 to 5.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 BLOCK aaa IO", "2 WAKE aaa", "2 DISPATCH aaa 0", "2 RELOAD aaa 2",
        "3 CPU_OFF 0", "3 DISPATCH aaa 1", "6 EXIT aaa",
        "END 6", "PROC aaa EXITED 6 5 0", "CPU 0 2 2", "CPU 1 3 1", "HOTPLUG 0 OFFLINE 3", "HOTPLUG 1 ONLINE 0",
    ]


def test_first_dispatch_on_same_cpu_decides():
    spec = spec_of(cpus=2, policy="FCFS", features={"hotplug": {"evicted": "HEAD", "keep": False},
                                                    "iocost": {"extra": 2, "where": "OTHER"}})
    out = run(spec, WORKLOAD_OFFLINE)
    # The first dispatch after the I is on CPU 0, where aaa took it: no reload, and none at the later dispatch on
    # CPU 1 either.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 BLOCK aaa IO", "2 WAKE aaa", "2 DISPATCH aaa 0", "3 CPU_OFF 0",
        "3 DISPATCH aaa 1", "4 EXIT aaa",
        "END 4", "PROC aaa EXITED 4 3 0", "CPU 0 2 2", "CPU 1 1 1", "HOTPLUG 0 OFFLINE 1", "HOTPLUG 1 ONLINE 0",
    ]


def test_sjf_orders_by_ticks_left_before_the_reload():
    spec = spec_of(cpus=1, policy="SJF", features={"sjf": {"ties": "QUEUE", "margin": 1},
                                                   "iocost": {"extra": 3, "where": "ANY"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I1,C2
        SPAWN at=0 name=bbb prio=5 prog=C3
        SPAWN at=1 name=ccc prio=5 prog=C4
    """)
    # At 4, aaa has 2 ticks left, not 5: the reload comes only with the dispatch, so aaa goes before ccc (4). Then
    # it runs 2 + 3 ticks, in ticks 4 to 8.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "1 BLOCK aaa IO", "1 ARRIVE ccc", "1 DISPATCH bbb 0",
        "2 WAKE aaa", "4 EXIT bbb", "4 DISPATCH aaa 0", "4 RELOAD aaa 3", "9 EXIT aaa", "9 DISPATCH ccc 0",
        "13 EXIT ccc",
        "END 13", "PROC aaa EXITED 9 6 2", "PROC bbb EXITED 4 3 1", "PROC ccc EXITED 13 4 8", "CPU 0 13 4",
    ]


def test_iocost_smoke_and_witnesses():
    smoke(["iocost"], n_specs=10, n_workloads=10)
    smoke(["iocost", "devices", "ioqueue", "sjf", "hrrn", "speed", "switchcost", "idle", "affinity", "stats",
           "timeline", "kill", "stop"], n_specs=10, n_workloads=10, seed=7)
    found = witnessed_changes("iocost")
    assert found.get("add", 0) >= 8, found
    assert all(n >= 4 for key, n in found.items() if key != "add"), found
