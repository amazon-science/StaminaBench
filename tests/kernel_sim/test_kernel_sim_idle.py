"""Idle CPUs on hand-checked workloads: sleep, the preference for awake CPUs, wake ticks with switches, hotplug."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_cpu_sleeps_and_wakes_for_a_dispatch():
    spec = spec_of(cpus=2, policy="FCFS", features={"idle": {"after": 2, "wake": 1}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C6
        SPAWN at=3 name=bbb prio=5 prog=C2
    """)
    # CPU 1 holds no process in ticks 0 and 1: its count reaches 2 in the run step of tick 1. It is asleep at the
    # start of the run step of tick 2. Tick 3: no awake CPU is idle, so bbb takes CPU 1, which wakes; bbb does not
    # run in tick 3, runs 4 and 5 and exits at 6, together with aaa.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 CPU_SLEEP 1", "3 ARRIVE bbb", "3 DISPATCH bbb 1", "3 CPU_WAKE 1",
        "6 EXIT aaa", "6 EXIT bbb",
        "END 6", "PROC aaa EXITED 6 6 0", "PROC bbb EXITED 6 2 0", "CPU 0 6 1", "CPU 1 2 1",
        "IDLE 0 0 0", "IDLE 1 1 1",
    ]


def test_awake_cpus_come_first_also_before_the_last_cpu():
    spec = spec_of(cpus=3, policy="FCFS", cpu_pick="LAST", features={"idle": {"after": 1, "wake": 2}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I2,C1
        SPAWN at=0 name=bbb prio=5 prog=C1,I3,C1
        SPAWN at=0 name=ccc prio=5 prog=C3
    """)
    # Tick 1: aaa and bbb block, and CPUs 0 and 1 go to sleep in the run step, in ascending order. Tick 3: ccc
    # exits; aaa wakes, and CPU 2 is awake and idle, so aaa takes it rather than CPU 0, the CPU it last ran on.
    # Tick 4: the same for bbb. CPUs 0 and 1 are asleep in ticks 2, 3 and 4.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "0 DISPATCH ccc 2",
        "1 BLOCK aaa IO", "1 BLOCK bbb IO", "1 CPU_SLEEP 0", "1 CPU_SLEEP 1",
        "3 EXIT ccc", "3 WAKE aaa", "3 DISPATCH aaa 2", "4 EXIT aaa", "4 WAKE bbb", "4 DISPATCH bbb 2", "5 EXIT bbb",
        "END 5", "PROC aaa EXITED 4 2 0", "PROC bbb EXITED 5 2 0", "PROC ccc EXITED 3 3 0",
        "CPU 0 1 1", "CPU 1 1 1", "CPU 2 5 3", "IDLE 0 3 0", "IDLE 1 3 0", "IDLE 2 0 0",
    ]


def test_wake_ticks_and_switch_pass_together():
    spec = spec_of(cpus=2, policy="FCFS", features={"switchcost": {"cost": 3, "migrate": 0},
                                                    "idle": {"after": 1, "wake": 2}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1
        SPAWN at=0 name=bbb prio=5 prog=C4
        SPAWN at=3 name=ccc prio=5 prog=C1
    """)
    # Tick 1: aaa exits and CPU 0 goes to sleep. Tick 3: ccc takes the sleeping CPU 0, after aaa: a switch of 3
    # ticks and 2 wake ticks, which pass together in ticks 3, 4 and 5; ccc runs tick 6. CPU_WAKE comes after
    # SWITCH. Tick 4: bbb exits and CPU 1 goes to sleep; it is asleep in ticks 5 and 6.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 EXIT aaa", "1 CPU_SLEEP 0",
        "3 ARRIVE ccc", "3 DISPATCH ccc 0", "3 SWITCH ccc 3", "3 CPU_WAKE 0", "4 EXIT bbb", "4 CPU_SLEEP 1",
        "7 EXIT ccc",
        "END 7", "PROC aaa EXITED 1 1 0 0", "PROC bbb EXITED 4 4 0 0", "PROC ccc EXITED 7 1 0 3",
        "CPU 0 2 2", "CPU 1 4 1", "IDLE 0 1 1", "IDLE 1 2 0",
    ]


def test_offline_cpu_has_no_sleep():
    spec = spec_of(cpus=2, policy="FCFS", features={"hotplug": {"evicted": "HEAD", "keep": False},
                                                    "idle": {"after": 2, "wake": 1}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C8
        CPUOFF at=3 cpu=1
        CPUON at=5 cpu=1
        SPAWN at=5 name=bbb prio=5 prog=C1
    """)
    # CPU 1 sleeps at tick 1 and is asleep in tick 2. It is offline in ticks 3 and 4 and comes back awake with a
    # count of 0, so bbb runs on it at once. It is idle again in ticks 6 and 7 and goes to sleep at 7.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 CPU_SLEEP 1", "3 CPU_OFF 1", "5 CPU_ON 1", "5 ARRIVE bbb",
        "5 DISPATCH bbb 1", "6 EXIT bbb", "7 CPU_SLEEP 1", "8 EXIT aaa",
        "END 8", "PROC aaa EXITED 8 8 0", "PROC bbb EXITED 6 1 0", "CPU 0 8 1", "CPU 1 1 1",
        "HOTPLUG 0 ONLINE 0", "HOTPLUG 1 ONLINE 2", "IDLE 0 0 0", "IDLE 1 1 0",
    ]


def test_idle_smoke_and_witnesses():
    smoke(["idle"], n_specs=10, n_workloads=10)
    smoke(["idle", "switchcost", "hotplug", "affinity", "kill", "fork", "mutex"], n_specs=10, n_workloads=10, seed=4)
    found = witnessed_changes("idle")
    assert found.get("add", 0) >= 8
    assert all(n >= 6 for key, n in found.items() if key != "add"), found
