"""Context switches on hand-checked workloads: switch ticks, migration ticks, kills and preemptions in a switch."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_switch_ticks_count_for_nothing():
    spec = spec_of(cpus=1, policy="RR", slice_=2, features={"switchcost": {"cost": 2, "migrate": 0}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C3
        SPAWN at=0 name=bbb prio=5 prog=C2
    """)
    # No process was dispatched on CPU 0 before aaa: no switch. Tick 2: aaa expires and bbb switches in ticks 2 and
    # 3 and runs in 4 and 5. Tick 6: aaa switches in ticks 6 and 7, runs in 8 and exits at 9. CPU 0 is busy in
    # ticks 0, 1, 4, 5 and 8. aaa waits in the ready queue in ticks 2 to 5.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "2 EXPIRE aaa", "2 DISPATCH bbb 0", "2 SWITCH bbb 2",
        "6 EXIT bbb", "6 DISPATCH aaa 0", "6 SWITCH aaa 2", "9 EXIT aaa",
        "END 9", "PROC aaa EXITED 9 3 4 2", "PROC bbb EXITED 6 2 2 2", "CPU 0 5 3",
    ]


def test_migration_adds_ticks():
    spec = spec_of(cpus=2, policy="FCFS", features={"switchcost": {"cost": 1, "migrate": 2}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I2,C1
        SPAWN at=0 name=bbb prio=5 prog=C1
        SPAWN at=1 name=ccc prio=5 prog=C3
    """)
    # Tick 1: ccc takes CPU 0, where aaa was dispatched last: 1 tick; ccc has left no CPU, so no migration. Tick 3:
    # aaa takes CPU 1, where bbb was dispatched last, and it left CPU 0 last: 1 + 2 = 3 ticks, 3 to 5.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "1 BLOCK aaa IO", "1 EXIT bbb", "1 ARRIVE ccc", "1 DISPATCH ccc 0", "1 SWITCH ccc 1",
        "3 WAKE aaa", "3 DISPATCH aaa 1", "3 SWITCH aaa 3", "5 EXIT ccc", "7 EXIT aaa",
        "END 7", "PROC aaa EXITED 7 2 0 3", "PROC bbb EXITED 1 1 0 0", "PROC ccc EXITED 5 3 0 1",
        "CPU 0 4 2", "CPU 1 2 2",
    ]


def test_kill_in_a_switch_and_terminated_last_process():
    spec = spec_of(cpus=1, policy="PRIORITY", slice_=5, preempt=True, urgent="HIGH", preempted_to="TAIL",
                   features={"kill": {"blocked": "NOW"}, "switchcost": {"cost": 2, "migrate": 0}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=3 prog=C2
        SPAWN at=1 name=bbb prio=5 prog=C2
        KILL at=2 name=bbb
    """)
    # Tick 1: bbb preempts aaa and starts a switch of 2 ticks. Tick 2: bbb is killed in its switch; aaa takes the
    # CPU, whose last dispatched process is the terminated bbb: 2 ticks, 2 and 3. aaa runs tick 4 and exits at 5.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 ARRIVE bbb", "1 PREEMPT aaa", "1 DISPATCH bbb 0", "1 SWITCH bbb 2",
        "2 KILLED bbb", "2 DISPATCH aaa 0", "2 SWITCH aaa 2", "5 EXIT aaa",
        "END 5", "PROC aaa EXITED 5 2 1 2", "PROC bbb KILLED 2 0 0 1", "CPU 0 2 3",
    ]


def test_cpu_of_a_switch_is_the_cpu_left_last():
    workload = """
        SPAWN at=0 name=aaa prio=5 prog=C5
        SPAWN at=0 name=bbb prio=5 prog=C1
        SPAWN at=1 name=ccc prio=3 prog=C3
        SPAWN at=2 name=ddd prio=7 prog=C1
    """
    # Tick 1: ccc takes CPU 1 after bbb: a switch of 2 ticks. Tick 2: ddd preempts ccc, the least urgent, in its
    # switch; ddd switches in ticks 2 and 3 and runs tick 4. ccc has still been on CPU 1. Tick 5: aaa and ddd exit.
    # LAST: ccc goes back to CPU 1, after ddd: 2 ticks. LOWEST: ccc takes CPU 0, after aaa, and migrates: 3 ticks.
    head = ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 EXIT bbb", "1 ARRIVE ccc",
            "1 DISPATCH ccc 1", "1 SWITCH ccc 2", "2 ARRIVE ddd", "2 PREEMPT ccc", "2 DISPATCH ddd 1",
            "2 SWITCH ddd 2", "5 EXIT aaa", "5 EXIT ddd"]
    core = dict(cpus=2, policy="PRIORITY", slice_=5, preempt=True, urgent="HIGH", preempted_to="TAIL",
                features={"switchcost": {"cost": 2, "migrate": 1}})
    out = run(spec_of(cpu_pick="LAST", **core), workload)
    assert out == head + [
        "5 DISPATCH ccc 1", "5 SWITCH ccc 2", "10 EXIT ccc",
        "END 10", "PROC aaa EXITED 5 5 0 0", "PROC bbb EXITED 1 1 0 0", "PROC ccc EXITED 10 3 3 3",
        "PROC ddd EXITED 5 1 0 2", "CPU 0 5 1", "CPU 1 5 4",
    ]
    out = run(spec_of(cpu_pick="LOWEST", **core), workload)
    assert out == head + [
        "5 DISPATCH ccc 0", "5 SWITCH ccc 3", "11 EXIT ccc",
        "END 11", "PROC aaa EXITED 5 5 0 0", "PROC bbb EXITED 1 1 0 0", "PROC ccc EXITED 11 3 3 4",
        "PROC ddd EXITED 5 1 0 2", "CPU 0 8 2", "CPU 1 2 3",
    ]


def test_switchcost_smoke_and_witnesses():
    smoke(["switchcost"], n_specs=10, n_workloads=10)
    smoke(["switchcost", "fork", "kill", "mutex", "affinity", "timeline"], n_specs=10, n_workloads=10, seed=3)
    found = witnessed_changes("switchcost")
    assert found.get("add", 0) >= 8
    assert all(n >= 5 for key, n in found.items() if key != "add"), found
