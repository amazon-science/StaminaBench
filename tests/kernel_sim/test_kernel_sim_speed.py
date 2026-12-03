"""CPU speeds on hand-checked workloads: ticks of C instructions per tick, time slices that count ticks, the ticks
left of SRTF, spinners and switches that run nothing."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_fast_cpu_runs_more_ticks_of_c():
    spec = spec_of(cpus=2, policy="FCFS", features={"speed": {"speeds": [2, 1, 1, 1]}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C5
        SPAWN at=0 name=bbb prio=5 prog=C3
    """)
    # aaa on CPU 0, of speed 2: 5 -> 3 -> 1 -> 0, the last tick runs only the 1 tick left. bbb on CPU 1: 3 ticks.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "3 EXIT aaa", "3 EXIT bbb",
        "END 3", "PROC aaa EXITED 3 3 0", "PROC bbb EXITED 3 3 0", "CPU 0 3 1", "CPU 1 3 1",
        "SPEED 0 2 5", "SPEED 1 1 3",
    ]


def test_time_slice_counts_ticks_not_work():
    spec = spec_of(cpus=1, policy="RR", slice_=2, features={"speed": {"speeds": [3, 1, 1, 1]}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C7,I1,C2
        SPAWN at=0 name=bbb prio=5 prog=C2
    """)
    # aaa: 7 -> 4 -> 1 in ticks 0 and 1, a whole slice of 2 ticks, so it expires at 2 with 1 tick left. bbb runs
    # both ticks of C2 in tick 2. aaa runs its last tick in tick 3, blocks at 4 until 5, and runs C2 in tick 5.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "2 EXPIRE aaa", "2 DISPATCH bbb 0", "3 EXIT bbb",
        "3 DISPATCH aaa 0", "4 BLOCK aaa IO", "5 WAKE aaa", "5 DISPATCH aaa 0", "6 EXIT aaa",
        "END 6", "PROC aaa EXITED 6 4 1", "PROC bbb EXITED 3 1 2", "CPU 0 5 4", "SPEED 0 3 11",
    ]


def test_srtf_reads_ticks_left_by_speed():
    spec = spec_of(cpus=2, policy="SRTF", features={"sjf": {"ties": "QUEUE", "margin": 1},
                                                    "speed": {"speeds": [2, 1, 1, 1]}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C10
        SPAWN at=1 name=bbb prio=5 prog=C6
        SPAWN at=3 name=ccc prio=5 prog=C2
    """)
    # aaa on the fast CPU 0: 10 -> 8 -> 6 -> 4 after ticks 0 to 2; bbb on CPU 1: 6 -> 5 -> 4 after ticks 1 and 2.
    # Tick 3: both have 4 ticks left, so ccc (2 left, 2 fewer) preempts the one on the higher CPU, bbb. aaa and ccc
    # end at 5; bbb then takes CPU 0 and runs its 4 ticks left in ticks 5 and 6.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 ARRIVE bbb", "1 DISPATCH bbb 1", "3 ARRIVE ccc", "3 PREEMPT bbb",
        "3 DISPATCH ccc 1", "5 EXIT aaa", "5 EXIT ccc", "5 DISPATCH bbb 0", "7 EXIT bbb",
        "END 7", "PROC aaa EXITED 5 5 0", "PROC bbb EXITED 7 4 2", "PROC ccc EXITED 5 2 0",
        "CPU 0 7 2", "CPU 1 4 2", "SPEED 0 2 14", "SPEED 1 1 4",
    ]


def test_spinner_and_switch_run_no_tick_of_c():
    spec = spec_of(cpus=2, policy="FCFS", features={"spinlock": {"spin": 5, "count": "TOTAL"},
                                                    "switchcost": {"cost": 1, "migrate": 0},
                                                    "speed": {"speeds": [2, 2, 1, 1]}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,O1,C3,Z1,C1
        SPAWN at=0 name=bbb prio=5 prog=C1,O1,C2
        SPAWN at=2 name=ccc prio=5 prog=C2
    """)
    # Tick 1: aaa (CPU 0) takes spin lock 1, and bbb (CPU 1) spins. aaa runs C3 in ticks 1 and 2 (2 + 1) and
    # releases the lock at 3; bbb spins in ticks 1 and 2 without running C2, takes the lock at 3 and runs C2 in tick
    # 3. aaa runs its last C1 in tick 3. Both exit at 4, and bbb releases the lock it still holds. ccc waits until
    # tick 4 and takes CPU 0 with a switch of 1 tick after aaa,
    # which passes in tick 4; it runs C2 in tick 5.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 SPIN_LOCK aaa 1", "1 SPIN bbb 1",
        "2 ARRIVE ccc", "3 SPIN_UNLOCK aaa 1", "3 SPIN_LOCK bbb 1", "4 EXIT aaa", "4 EXIT bbb",
        "4 SPIN_UNLOCK bbb 1", "4 DISPATCH ccc 0",
        "4 SWITCH ccc 1", "6 EXIT ccc",
        "END 6", "PROC aaa EXITED 4 4 0 0 0", "PROC bbb EXITED 4 4 0 2 0", "PROC ccc EXITED 6 1 2 0 1",
        "CPU 0 5 2", "CPU 1 4 1", "SPINLOCK 1 - 0 0", "SPINLOCK 2 - 0 0", "SPEED 0 2 7", "SPEED 1 2 3",
    ]


def test_speed_smoke_and_witnesses():
    smoke(["speed"], n_specs=10, n_workloads=10)
    smoke(["speed", "sjf", "hrrn", "spinlock", "switchcost", "idle", "irq", "iocost", "devices", "credit"],
          n_specs=10, n_workloads=10, seed=6)
    found = witnessed_changes("speed")
    assert found.get("add", 0) >= 8, found
    # Each spec offers the change of one CPU's speed, so the counts are split by CPU.
    assert sum(n for key, n in found.items() if key != "add") >= 8, found
