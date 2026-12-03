"""Respawning (the SPAWN key respawn=<n>: a process that exits is created again some ticks later, with a derived
name) on hand-checked workloads. Every expected output was derived from the texts of the specification, tick by
tick, as written in the comments."""

import pytest

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def respawn_spec(delay, queue="TAIL", **features):
    return spec_of(cpus=1, policy="FCFS", features={"respawn": {"delay": delay, "queue": queue}, **features})


def test_a_series_of_respawns_keeps_the_run_going():
    # kor exits at 2: kor_1 is due at 2 + 2 = 4, with 1 respawn, and the end check of 2 and 3 waits for it. kor_1 runs
    # at 4 and 5 and exits at 6: kor_2 at 8, with 0 respawns. kor_2 exits at 10, and the run ends.
    out = run(respawn_spec(2), "SPAWN at=0 name=kor prio=5 prog=C2 respawn=2")
    assert out == [
        "0 ARRIVE kor", "0 DISPATCH kor 0", "2 EXIT kor",
        "4 ARRIVE kor_1", "4 DISPATCH kor_1 0", "6 EXIT kor_1",
        "8 ARRIVE kor_2", "8 DISPATCH kor_2 0", "10 EXIT kor_2",
        "END 10", "PROC kor EXITED 2 2 0", "PROC kor_1 EXITED 6 2 0", "PROC kor_2 EXITED 10 2 0", "CPU 0 6 3",
    ]


HEAD_TAIL = """
    SPAWN at=0 name=aaa prio=5 prog=C1 respawn=1
    SPAWN at=0 name=bbb prio=5 prog=C3 respawn=1
    SPAWN at=2 name=ccc prio=5 prog=C1
"""


@pytest.mark.parametrize("queue,expected", [
    # HEAD: aaa_1 goes before ccc and runs at 4; bbb_1 (due at 5) goes before ccc again and runs at 5 to 7; ccc at 8.
    ("HEAD", ["4 EXIT bbb", "4 DISPATCH aaa_1 0", "5 EXIT aaa_1", "5 ARRIVE bbb_1", "5 DISPATCH bbb_1 0",
              "8 EXIT bbb_1", "8 DISPATCH ccc 0", "9 EXIT ccc",
              "END 9", "PROC aaa EXITED 1 1 0", "PROC bbb EXITED 4 3 1", "PROC ccc EXITED 9 1 6",
              "PROC aaa_1 EXITED 5 1 2", "PROC bbb_1 EXITED 8 3 0", "CPU 0 9 5"]),
    # TAIL: ccc runs at 4; bbb_1 (due at 5) goes behind aaa_1, which runs at 5; bbb_1 runs at 6 to 8.
    ("TAIL", ["4 EXIT bbb", "4 DISPATCH ccc 0", "5 EXIT ccc", "5 ARRIVE bbb_1", "5 DISPATCH aaa_1 0",
              "6 EXIT aaa_1", "6 DISPATCH bbb_1 0", "9 EXIT bbb_1",
              "END 9", "PROC aaa EXITED 1 1 0", "PROC bbb EXITED 4 3 1", "PROC ccc EXITED 5 1 2",
              "PROC aaa_1 EXITED 6 1 3", "PROC bbb_1 EXITED 9 3 1", "CPU 0 9 5"]),
])
def test_a_respawn_comes_after_the_commands_of_its_tick(queue, expected):
    # aaa exits at 1, so aaa_1 is due at 2, where it is created after the SPAWN of ccc. bbb runs at 1 to 3.
    out = run(respawn_spec(1, queue), HEAD_TAIL)
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "1 EXIT aaa", "1 DISPATCH bbb 0",
                   "2 ARRIVE ccc", "2 ARRIVE aaa_1"] + expected


def test_a_killed_process_is_not_respawned_and_a_respawn_waits_for_memory():
    # Memory of 10 units. aaa (6 units) exits at 2, freeing 0 to 5: ccc, waiting since 1, gets address 0. aaa_1 is
    # created at 3, finds only the hole at 5 (1 unit) and waits for memory. bbb is killed at 4: no respawn, and the
    # hole 5 to 9 is still too small for aaa_1. ccc exits at 5, and aaa_1 gets address 0 and runs at 5 and 6.
    spec = respawn_spec(1, "HEAD", kill={"blocked": "NOW"}, memory={"size": 10, "fit": "FIRST", "order": "STRICT"})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C2 mem=6 respawn=1
        SPAWN at=0 name=bbb prio=5 prog=C9 mem=4 respawn=1
        SPAWN at=1 name=ccc prio=5 prog=C1 mem=5
        KILL at=4 name=bbb
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 6", "0 DISPATCH aaa 0",
        "1 ARRIVE ccc", "1 MEM_WAIT ccc",
        "2 EXIT aaa", "2 ALLOC ccc 0", "2 DISPATCH bbb 0",
        "3 ARRIVE aaa_1", "3 MEM_WAIT aaa_1",
        "4 KILLED bbb", "4 DISPATCH ccc 0",
        "5 EXIT ccc", "5 ALLOC aaa_1 0", "5 DISPATCH aaa_1 0",
        "7 EXIT aaa_1",
        "END 7", "PROC aaa EXITED 2 2 0 0", "PROC bbb KILLED 4 2 2 6", "PROC ccc EXITED 5 1 2 0",
        "PROC aaa_1 EXITED 7 2 0 0", "CPU 0 7 4",
    ]


def test_a_respawn_has_the_program_of_its_spawn_command_and_a_moved_deadline():
    # The exec at 1 gives kor C1, which it runs at 1, so it exits at 2; with delay 0 kor_1 comes at 2, with the C3 of
    # the SPAWN command: it runs at 2 to 4 and exits at 5.
    out = run(respawn_spec(0, exec={"requeue": "STAY"}), """
        SPAWN at=0 name=kor prio=5 prog=C3 respawn=1
        EXEC at=1 name=kor prog=C1
    """)
    assert out == ["0 ARRIVE kor", "0 DISPATCH kor 0", "1 EXEC kor", "2 EXIT kor", "2 ARRIVE kor_1",
                   "2 DISPATCH kor_1 0", "5 EXIT kor_1", "END 5", "PROC kor EXITED 2 2 0 1",
                   "PROC kor_1 EXITED 5 3 0 0", "CPU 0 5 2"]
    # kor exits at 4, before its deadline 6. kor_1 comes at 5 with the deadline 5 + 6 − 0 = 11: it runs at 5 to 8 and
    # exits at 9 without a miss (with the deadline 6 it would have missed it at 6).
    out = run(respawn_spec(1, edf={"miss": "KILL"}), "SPAWN at=0 name=kor prio=5 prog=C4 respawn=1 deadline=6")
    assert out == ["0 ARRIVE kor", "0 DISPATCH kor 0", "4 EXIT kor", "5 ARRIVE kor_1", "5 DISPATCH kor_1 0",
                   "9 EXIT kor_1", "END 9", "PROC kor EXITED 4 4 0", "PROC kor_1 EXITED 9 4 0", "CPU 0 8 2"]


def test_respawn_smoke():
    smoke(["respawn"], n_specs=10, n_workloads=10)
    smoke(["respawn", "fork", "kill", "memory", "maxprocs", "swap", "oom", "edf", "affinity", "accounting", "stats",
           "renice", "exec", "signals", "watchdog", "orphans", "wait", "cpulimit"], n_specs=10, n_workloads=10, seed=4)


def test_respawn_changes_have_witnesses():
    found = witnessed_changes("respawn")
    assert found.get("add", 0) >= 8, found
    assert found.get("The respawn of a process that exits is", 0) >= 7, found
    assert found.get("A respawn", 0) >= 7, found
