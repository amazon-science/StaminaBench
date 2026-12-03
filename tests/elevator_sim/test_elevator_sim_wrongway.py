"""Wrong way on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    CALL at=0 name=aaa from=0 to=5
    CALL at=0 name=ccc from=0 to=3
    CALL at=0 name=bbb from=3 to=1
"""

# A (at 0) is nearer than B (at 7) to both calls and opens at 0 for its call 0 UP in the departure step of tick 0;
# aaa and ccc board at tick 1. A passes 1 and 2 and opens at 3 at tick 4 for ccc, with UP (aaa's 5 is beyond).
# Nobody at 3 waits UP, so bbb, who waits DOWN, boards the wrong way: BOARD then WRONGWAY, and its call 3 DOWN goes off
# (A loses it). A goes on UP: reaching 4 and 5 takes bbb away from 1 (away 2). At 5 (tick 6) A opens DOWN (bbb's 1 is
# below), aaa alights, and A carries bbb down to 1 (tick 10). bbb waited in the tally steps of ticks 0 to 3.
WRONG_WAY_RUN = [
    "0 CALL aaa 0 UP", "0 CALL ccc 0 UP", "0 CALL bbb 3 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 3 DOWN A",
    "0 OPEN A 0 UP",
    "1 BOARD aaa A", "1 BOARD ccc A", "1 CLOSE A 0", "1 DEPART A 0 UP",
    "4 OPEN A 3 UP", "4 ALIGHT ccc A", "4 BOARD bbb A", "4 WRONGWAY bbb A", "4 CLOSE A 3", "4 DEPART A 3 UP",
    "6 OPEN A 5 DOWN", "6 ALIGHT aaa A", "6 CLOSE A 5", "6 DEPART A 5 DOWN",
    "10 OPEN A 1 NONE", "10 ALIGHT bbb A", "10 CLOSE A 1",
    "END 11", "PASSENGER aaa DONE 6 1 5 0", "PASSENGER ccc DONE 4 1 3 0", "PASSENGER bbb DONE 10 4 6 2",
    "CAR A 1 9 4", "CAR B 7 0 0",
]


def wrongway_run(mode, after=3):
    spec = spec_of(starts=(0, 7, 0), features={"wrongway": {"mode": mode, "after": after}})
    return run(spec, WORKLOAD)


def test_board_the_wrong_way():
    assert wrongway_run("ALWAYS") == WRONG_WAY_RUN


def test_tired_passengers_only():
    # TIRED with after 3: bbb's wait at the floor in the doors step of tick 4 is 4 (tally steps 0 to 3), so it boards
    # as with ALWAYS. With after 5 it does not: A opens at 3 with UP, nobody boards, A closes, and the call 3 DOWN,
    # still on, loses A at the close (keep off).
    assert wrongway_run("TIRED", 3) == WRONG_WAY_RUN
    out = wrongway_run("TIRED", 5)
    assert out[10:14] == ["4 OPEN A 3 UP", "4 ALIGHT ccc A", "4 CLOSE A 3", "4 DEPART A 3 UP"], out
    assert not any("WRONGWAY" in line for line in out), out


def test_nobody_boards_the_wrong_way_while_someone_may_board_in_the_direction():
    # ddd waits UP at 3 too (to 4). A boards ddd in its direction at tick 4 and bbb, waiting DOWN, does not board the
    # wrong way in that step.
    spec = spec_of(starts=(0, 7, 0), features={"wrongway": {"mode": "ALWAYS", "after": 3}})
    out = run(spec, WORKLOAD + "CALL at=0 name=ddd from=3 to=4\n")
    tick4 = [line for line in out if line.startswith("4 ")]
    assert "4 BOARD ddd A" in tick4 and not any("bbb" in line for line in tick4), out


def test_wrongway_smoke_and_witnesses():
    smoke(["wrongway", "lineorder", "vip", "groups", "weights", "boardtime", "walkin", "express", "transfers"],
          n_specs=8, n_workloads=10)
    found = witnessed_changes("wrongway", n_specs=8)
    assert found.get("add", 0) >= 6, found
    modes = sum(v for k, v in found.items() if k.startswith(("Only a passenger", "Every waiting passenger")))
    assert modes >= 6, found
