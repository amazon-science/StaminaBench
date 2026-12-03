"""Power cap on hand-checked workloads: the cap on dispatches, POWER commands, preemption under the cap, idle and
hotplug."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_cap_keeps_idle_cpus_from_taking_processes():
    spec = spec_of(cpus=3, policy="FCFS", features={"powercap": {"max": 2}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C3
        SPAWN at=0 name=bbb prio=5 prog=C2
        SPAWN at=0 name=ccc prio=5 prog=C2
    """)
    # Tick 0: aaa and bbb take CPUs 0 and 1; then 2 CPUs hold a process, so CPU 2 does not count as idle and ccc
    # waits. Tick 2: bbb exits, 1 CPU holds a process, and ccc takes the lowest idle CPU, CPU 1. Full ticks: 0, 1,
    # 2 (aaa and ccc); at tick 3 only ccc is on a CPU.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "2 EXIT bbb",
        "2 DISPATCH ccc 1", "3 EXIT aaa", "4 EXIT ccc",
        "END 4", "PROC aaa EXITED 3 3 0", "PROC bbb EXITED 2 2 0", "PROC ccc EXITED 4 2 2",
        "CPU 0 3 1", "CPU 1 4 2", "CPU 2 0 0", "POWER 2 3",
    ]


def test_power_command_and_preemption_under_the_cap():
    spec = spec_of(cpus=2, policy="PRIORITY", slice_=8, preempt=True, features={"powercap": {"max": 2}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=3 prog=C6
        SPAWN at=0 name=bbb prio=4 prog=C6
        POWER at=1 max=1
        SPAWN at=2 name=ccc prio=9 prog=C1
        SPAWN at=3 name=ddd prio=2 prog=C1
        POWER at=5 max=2
    """)
    # Tick 1: the cap drops to 1, but aaa and bbb keep their CPUs. Tick 2: no CPU is idle, and ccc preempts the
    # least urgent running process, aaa, which goes to the tail. Tick 3: ccc exits; CPU 1 is idle, but bbb holds
    # CPU 0, as many CPUs as the cap, so CPU 1 does not count as idle; aaa (3) is first in policy order and is not
    # more urgent than bbb (4), so nothing happens until tick 5, when the cap goes back to 2 and aaa takes CPU 1.
    # Tick 6: bbb exits and ddd takes CPU 0. Full ticks: 0 to 6; at ticks 7 and 8 only aaa is on a CPU.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH bbb 0", "0 DISPATCH aaa 1", "1 POWER_CAP 1",
        "2 ARRIVE ccc", "2 PREEMPT aaa", "2 DISPATCH ccc 1", "3 EXIT ccc", "3 ARRIVE ddd",
        "5 POWER_CAP 2", "5 DISPATCH aaa 1", "6 EXIT bbb", "6 DISPATCH ddd 0", "7 EXIT ddd", "9 EXIT aaa",
        "END 9", "PROC aaa EXITED 9 6 3", "PROC bbb EXITED 6 6 0", "PROC ccc EXITED 3 1 0", "PROC ddd EXITED 7 1 3",
        "CPU 0 7 2", "CPU 1 7 3", "POWER 2 7",
    ]


def test_capped_cpu_goes_to_sleep():
    spec = spec_of(cpus=2, policy="FCFS", features={"powercap": {"max": 1}, "idle": {"after": 1, "wake": 1}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C2
        SPAWN at=0 name=bbb prio=5 prog=C1
    """)
    # Tick 0: aaa takes CPU 0 and bbb waits for the cap. CPU 1 holds no process, so its idle count reaches 1 and it
    # goes to sleep. Tick 2: aaa exits, and bbb takes the awake CPU 0 rather than the sleeping CPU 1.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 CPU_SLEEP 1", "2 EXIT aaa", "2 DISPATCH bbb 0",
        "3 EXIT bbb",
        "END 3", "PROC aaa EXITED 2 2 0", "PROC bbb EXITED 3 1 2", "CPU 0 3 2", "CPU 1 0 0", "POWER 1 3",
        "IDLE 0 0 0", "IDLE 1 2 0",
    ]


def test_offline_cpu_holds_no_process():
    spec = spec_of(cpus=3, policy="FCFS", features={"hotplug": {"evicted": "TAIL", "keep": False},
                                                    "powercap": {"max": 2}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C4
        SPAWN at=0 name=bbb prio=5 prog=C4
        SPAWN at=0 name=ccc prio=5 prog=C2
        CPUOFF at=1 cpu=0
    """)
    # Tick 0: ccc waits for the cap. Tick 1: CPU 0 goes offline and aaa goes to the tail, behind ccc; only bbb
    # holds a CPU, so ccc takes CPU 2, and then the cap keeps aaa waiting. Tick 3: ccc exits and aaa takes CPU 2.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 CPU_OFF 0",
        "1 DISPATCH ccc 2", "3 EXIT ccc", "3 DISPATCH aaa 2", "4 EXIT bbb", "6 EXIT aaa",
        "END 6", "PROC aaa EXITED 6 4 2", "PROC bbb EXITED 4 4 0", "PROC ccc EXITED 3 2 1",
        "CPU 0 1 1", "CPU 1 4 1", "CPU 2 5 2", "HOTPLUG 0 OFFLINE 5", "HOTPLUG 1 ONLINE 0", "HOTPLUG 2 ONLINE 0",
        "POWER 2 4",
    ]


def test_powercap_smoke_and_witnesses():
    smoke(["powercap"], n_specs=10, n_workloads=10)
    smoke(["powercap", "irq", "switchcost", "idle", "hotplug", "affinity", "edf", "batch", "sjf"], n_specs=10,
          n_workloads=10, seed=3)
    found = witnessed_changes("powercap")
    assert found.get("add", 0) >= 8, found
    assert all(n >= 5 for key, n in found.items() if key != "add"), found
