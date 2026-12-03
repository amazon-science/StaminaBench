"""Interrupts on hand-checked workloads: the queue and lost interrupts, a process that does not run, the dispatch
on a CPU with interrupts, sleeping CPUs with switches, offline CPUs and the timeline."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_queue_lost_interrupts_and_time_slice():
    spec = spec_of(cpus=1, policy="RR", slice_=2, features={"irq": {"depth": 2, "avoid": False}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C3
        SPAWN at=0 name=bbb prio=5 prog=C1
        IRQ at=1 cpu=0 ticks=2
        IRQ at=1 cpu=0 ticks=1
        IRQ at=2 cpu=0 ticks=1
        IRQ at=2 cpu=1 ticks=1
    """)
    # aaa runs tick 0 (1 tick of its slice). The two interrupts of tick 1 fill the queue of CPU 0, which serves
    # them in ticks 1 to 3, so the third one, at tick 2, is lost, and the machine has no CPU 1. aaa does not run in
    # ticks 1 to 3, runs tick 4 and expires at 5, after 2 ticks of its slice; bbb waits in ticks 0 to 4 and runs 5,
    # and aaa runs 6.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "1 IRQ 0 2", "1 IRQ 0 1", "2 IRQ_LOST 0",
        "2 IRQ_LOST 1", "5 EXPIRE aaa", "5 DISPATCH bbb 0", "6 EXIT bbb", "6 DISPATCH aaa 0", "7 EXIT aaa",
        "END 7", "PROC aaa EXITED 7 3 1", "PROC bbb EXITED 6 1 5", "CPU 0 4 3", "INTR 0 3 1",
    ]


WORKLOAD_AVOID = """
    SPAWN at=0 name=aaa prio=5 prog=C3
    IRQ at=0 cpu=0 ticks=2
    SPAWN at=0 name=bbb prio=5 prog=C1
"""


def test_cpu_with_interrupts_does_not_count_as_idle():
    spec = spec_of(cpus=2, policy="FCFS", features={"irq": {"depth": 3, "avoid": True}})
    out = run(spec, WORKLOAD_AVOID)
    # CPU 0 has an interrupt in ticks 0 and 1, so it is not idle: aaa takes CPU 1 and bbb waits until tick 2.
    assert out == [
        "0 ARRIVE aaa", "0 IRQ 0 2", "0 ARRIVE bbb", "0 DISPATCH aaa 1", "2 DISPATCH bbb 0", "3 EXIT bbb",
        "3 EXIT aaa",
        "END 3", "PROC aaa EXITED 3 3 0", "PROC bbb EXITED 3 1 2", "CPU 0 1 1", "CPU 1 3 1",
        "INTR 0 2 0", "INTR 1 0 0",
    ]


def test_process_on_cpu_with_interrupts_waits():
    spec = spec_of(cpus=2, policy="FCFS", features={"irq": {"depth": 3, "avoid": False}})
    out = run(spec, WORKLOAD_AVOID)
    # CPU 0 counts as idle: aaa takes it but does not run in ticks 0 and 1; it runs ticks 2 to 4.
    assert out == [
        "0 ARRIVE aaa", "0 IRQ 0 2", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 EXIT bbb",
        "5 EXIT aaa",
        "END 5", "PROC aaa EXITED 5 3 0", "PROC bbb EXITED 1 1 0", "CPU 0 3 1", "CPU 1 1 1",
        "INTR 0 2 0", "INTR 1 0 0",
    ]


def test_interrupt_wakes_sleeping_cpu_and_switch_goes_on():
    spec = spec_of(cpus=2, policy="FCFS", features={"switchcost": {"cost": 2, "migrate": 0},
                                                    "idle": {"after": 1, "wake": 1},
                                                    "irq": {"depth": 2, "avoid": False}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1
        SPAWN at=2 name=bbb prio=5 prog=C2
        IRQ at=2 cpu=0 ticks=1
        IRQ at=3 cpu=1 ticks=2
    """)
    # CPU 1 sleeps at tick 0 and CPU 0 at tick 1. Tick 2: the interrupt wakes CPU 0, so bbb takes the awake CPU 0
    # without wake ticks, with a switch of 2 ticks after aaa; the switch passes in ticks 2 and 3, also in tick 2,
    # when CPU 0 serves the interrupt. bbb runs ticks 4 and 5. Tick 3: the interrupt wakes CPU 1, which serves it
    # in ticks 3 and 4, with an idle count of 0; in tick 5 its count reaches 1 and it goes to sleep again.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "0 CPU_SLEEP 1", "1 EXIT aaa", "1 CPU_SLEEP 0", "2 ARRIVE bbb",
        "2 IRQ 0 1", "2 CPU_WAKE 0", "2 DISPATCH bbb 0", "2 SWITCH bbb 2", "3 IRQ 1 2", "3 CPU_WAKE 1",
        "5 CPU_SLEEP 1", "6 EXIT bbb",
        "END 6", "PROC aaa EXITED 1 1 0 0", "PROC bbb EXITED 6 2 0 2", "CPU 0 3 2", "CPU 1 0 0",
        "IDLE 0 0 1", "IDLE 1 2 1", "INTR 0 1 0", "INTR 1 2 0",
    ]


def test_offline_cpu_keeps_its_interrupts():
    spec = spec_of(cpus=2, policy="FCFS", features={"hotplug": {"evicted": "HEAD", "keep": False},
                                                    "irq": {"depth": 3, "avoid": True},
                                                    "timeline": {"gaps": "SHOW", "form": "LENGTH"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C4
        CPUOFF at=1 cpu=1
        IRQ at=1 cpu=1 ticks=2
        CPUON at=3 cpu=1
        SPAWN at=3 name=bbb prio=5 prog=C2
    """)
    # The interrupt joins the queue of the offline CPU 1 at tick 1 and waits. CPU 1 is online again at tick 3 and
    # serves it in ticks 3 and 4, so it does not count as idle: bbb waits for CPU 0, which aaa leaves at tick 4.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 CPU_OFF 1", "1 IRQ 1 2", "3 CPU_ON 1", "3 ARRIVE bbb",
        "4 EXIT aaa", "4 DISPATCH bbb 0", "6 EXIT bbb",
        "END 6", "PROC aaa EXITED 4 4 0", "PROC bbb EXITED 6 2 1", "CPU 0 6 2", "CPU 1 0 0",
        "HOTPLUG 0 ONLINE 0", "HOTPLUG 1 ONLINE 2", "INTR 0 0 0", "INTR 1 2 0",
        "TIMELINE 0 aaa:4 bbb:2", "TIMELINE 1 -:6",
    ]


def test_irq_smoke_and_witnesses():
    smoke(["irq"], n_specs=10, n_workloads=10)
    smoke(["irq", "switchcost", "idle", "hotplug", "affinity", "quota", "spinlock", "cpulimit", "timeline",
           "powercap", "speed"], n_specs=10, n_workloads=10, seed=5)
    found = witnessed_changes("irq")
    assert found.get("add", 0) >= 8, found
    assert all(n >= 5 for key, n in found.items() if key != "add"), found
