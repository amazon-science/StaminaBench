"""CPU hotplug on hand-checked workloads: eviction, kept slices, failures, and lists whose CPUs go offline."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_offline_cpu_evicts_to_the_head_with_its_slice():
    spec = spec_of(cpus=2, policy="RR", slice_=3, features={"hotplug": {"evicted": "HEAD", "keep": True}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C6
        SPAWN at=0 name=bbb prio=5 prog=C6
        SPAWN at=0 name=ccc prio=5 prog=C2
        CPUOFF at=2 cpu=1
        CPUON at=5 cpu=1
    """)
    # Tick 2: bbb, which has run 2 ticks of its slice, leaves CPU 1 and goes to the head, before ccc. Tick 3: aaa
    # expires and bbb takes CPU 0 with 1 tick left of its slice, so it expires at 4. Tick 5: CPU 1 comes back and
    # aaa, first in the queue, is dispatched on it in the same tick. CPU 1 was offline in ticks 2, 3 and 4.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "2 CPU_OFF 1", "3 EXPIRE aaa", "3 DISPATCH bbb 0", "4 EXPIRE bbb", "4 DISPATCH ccc 0",
        "5 CPU_ON 1", "5 DISPATCH aaa 1", "6 EXIT ccc", "6 DISPATCH bbb 0", "8 EXIT aaa", "9 EXIT bbb",
        "END 9", "PROC aaa EXITED 8 6 2", "PROC bbb EXITED 9 6 3", "PROC ccc EXITED 6 2 4", "CPU 0 9 4", "CPU 1 5 2",
        "HOTPLUG 0 ONLINE 0", "HOTPLUG 1 ONLINE 3",
    ]


def test_offline_cpu_evicts_to_the_tail_with_a_new_slice():
    spec = spec_of(cpus=2, policy="RR", slice_=3, features={"hotplug": {"evicted": "TAIL", "keep": False}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C6
        SPAWN at=0 name=bbb prio=5 prog=C6
        SPAWN at=0 name=ccc prio=5 prog=C2
        CPUOFF at=2 cpu=1
        CPUON at=5 cpu=1
    """)
    # Tick 2: bbb goes behind ccc. Tick 3: aaa expires behind bbb and ccc takes CPU 0 until it exits at 5. Tick 5:
    # bbb takes CPU 0 with a new slice and aaa the CPU that came back. Tick 8: CPU 0 comes first in the completion
    # step, so bbb expires before aaa exits.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "2 CPU_OFF 1", "3 EXPIRE aaa", "3 DISPATCH ccc 0", "5 EXIT ccc", "5 CPU_ON 1", "5 DISPATCH bbb 0",
        "5 DISPATCH aaa 1", "8 EXPIRE bbb", "8 EXIT aaa", "8 DISPATCH bbb 0", "9 EXIT bbb",
        "END 9", "PROC aaa EXITED 8 6 2", "PROC bbb EXITED 9 6 3", "PROC ccc EXITED 5 2 3", "CPU 0 9 4", "CPU 1 5 2",
        "HOTPLUG 0 ONLINE 0", "HOTPLUG 1 ONLINE 3",
    ]


def test_failed_commands():
    spec = spec_of(cpus=2, policy="FCFS", features={"hotplug": {"evicted": "HEAD", "keep": False}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C3
        CPUOFF at=0 cpu=3
        CPUON at=0 cpu=1
        CPUOFF at=1 cpu=0
        CPUOFF at=1 cpu=1
        CPUOFF at=1 cpu=0
    """)
    # The machine has no CPU 3, CPU 1 is online, CPU 1 is the only online CPU once CPU 0 is offline, and CPU 0 is
    # already offline. aaa leaves CPU 0 at tick 1 and is dispatched on CPU 1 in the same tick.
    assert out == [
        "0 ARRIVE aaa", "0 HOTPLUG_FAILED 3", "0 HOTPLUG_FAILED 1", "0 DISPATCH aaa 0",
        "1 CPU_OFF 0", "1 HOTPLUG_FAILED 1", "1 HOTPLUG_FAILED 0", "1 DISPATCH aaa 1", "3 EXIT aaa",
        "END 3", "PROC aaa EXITED 3 3 0", "CPU 0 1 1", "CPU 1 2 1", "HOTPLUG 0 OFFLINE 2", "HOTPLUG 1 ONLINE 0",
    ]


def test_cpu_list_whose_cpu_goes_offline():
    workload = """
        SPAWN at=0 name=aaa prio=5 prog=C4 cpus=1
        CPUOFF at=1 cpu=1
        CPUON at=4 cpu=1
    """
    hotplug = {"evicted": "HEAD", "keep": False}
    affinity = {"child": "SAME", "running": "MOVE"}
    # ANY: once CPU 1 is offline, no CPU of the list is available, and aaa can run on every CPU. It exits at 4,
    # and the simulation ends at 5, after the CPUON of tick 4.
    out = run(spec_of(cpus=2, policy="FCFS", features={"affinity": dict(affinity, fallback="ANY"),
                                                       "hotplug": hotplug}), workload)
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 1", "1 CPU_OFF 1", "1 DISPATCH aaa 0", "4 EXIT aaa", "4 CPU_ON 1",
        "END 5", "PROC aaa EXITED 4 4 0", "CPU 0 3 1", "CPU 1 1 1", "HOTPLUG 0 ONLINE 0", "HOTPLUG 1 ONLINE 3",
    ]
    # WAIT: aaa can run on no CPU from tick 1 to tick 3 and waits in the ready queue.
    out = run(spec_of(cpus=2, policy="FCFS", features={"affinity": dict(affinity, fallback="WAIT"),
                                                       "hotplug": hotplug}), workload)
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 1", "1 CPU_OFF 1", "4 CPU_ON 1", "4 DISPATCH aaa 1", "7 EXIT aaa",
        "END 7", "PROC aaa EXITED 7 4 3", "CPU 0 0 0", "CPU 1 4 2", "HOTPLUG 0 ONLINE 0", "HOTPLUG 1 ONLINE 3",
    ]


def test_hotplug_smoke_and_witnesses():
    smoke(["hotplug"], n_specs=10, n_workloads=10)
    smoke(["hotplug", "affinity", "switchcost", "idle", "kill", "fork"], n_specs=10, n_workloads=10, seed=2)
    found = witnessed_changes("hotplug")
    assert found.get("add", 0) >= 8
    assert found.get("A process whose CPU goes offline", 0) >= 6, found
