"""Statistics on hand-checked workloads: response, turnaround and their rounded averages."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    SPAWN at=0 name=a prio=5 prog=C3
    SPAWN at=1 name=b prio=5 prog=C2
    SPAWN at=1 name=c prio=5 prog=C1
    SPAWN at=2 name=d prio=5 prog=C1
"""


def test_fields_and_roundings():
    # FCFS: a runs 0 to 2, b 3 and 4, c 5, d 6. Responses 0, 2, 4, 4 (total 10 over 4); turnarounds 3, 4, 5, 5
    # (total 17 over 4). Nearest: ⌊24 / 8⌋ = 3 and ⌊38 / 8⌋ = 4; floor: 2 and 4; ceiling: 3 and 5.
    expected = ["PROC a EXITED 3 3 0 0 3", "PROC b EXITED 5 2 2 2 4", "PROC c EXITED 6 1 4 4 5",
                "PROC d EXITED 7 1 4 4 5", "CPU 0 7 4"]
    for rounding, line in (("NEAREST", "STATS 3 4"), ("FLOOR", "STATS 2 4"), ("CEIL", "STATS 3 5")):
        out = run(spec_of(policy="FCFS", features={"stats": {"rounding": rounding}}), WORKLOAD)
        assert out[-7:] == ["END 7"] + expected + [line]


def test_a_process_killed_before_its_first_dispatch_has_no_response():
    # b is killed at 2 while ready: response `-`, turnaround 2. Averages: responses [0] and turnarounds [4, 2].
    spec = spec_of(policy="FCFS", features={"kill": {"blocked": "NOW"}, "stats": {"rounding": "FLOOR"}})
    assert run(spec, """
        SPAWN at=0 name=a prio=5 prog=C4
        SPAWN at=0 name=b prio=5 prog=C1
        KILL at=2 name=b
    """) == ["0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "2 KILLED b", "4 EXIT a", "END 4",
             "PROC a EXITED 4 4 0 0 4", "PROC b KILLED 2 0 2 - 2", "CPU 0 4 1", "STATS 0 3"]


def test_stats_smoke():
    smoke(["stats"], n_specs=10, n_workloads=10)
    smoke(["stats", "fork", "kill", "edf"], n_specs=10, n_workloads=10)


def test_stats_changes_have_witnesses():
    found = witnessed_changes("stats")
    assert found.get("add", 0) >= 8 and found.get("The averages of the statistics are", 0) >= 12, found
