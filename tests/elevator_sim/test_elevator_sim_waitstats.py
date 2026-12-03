"""Wait statistics (waitstats), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# A gets 0 UP at tick 0 and opens there; aaa and bbb board at tick 1 (waits of length 1 - 0 = 1 each). ccc calls at
# 5 DOWN at tick 2 and gets B (distance 2 against 4), which departs from 7, reaches 5 at tick 4 and opens there;
# ccc boards at tick 4 (length 4 - 2 = 2).
CORE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=5
    CALL at=2 name=ccc from=5 to=0
"""

# aaa waits at 0 (CALL at 0, BOARD A at 1: length 1). bbb (patience 1) calls at 6 UP and gives up in the tally step
# of tick 0: its wait counts only in calls. SERVICE (NOW) takes A, moving with aaa, out at tick 2: A stops at floor
# 2 at tick 3, aaa alights and begins to wait at 2 UP (CALL at 3), and B, which halted at 6 at tick 1, gets the call
# and comes down: it reaches 2 at tick 7 and aaa boards it (length 7 - 3 = 4).
MODELS = """
    CALL at=0 name=aaa from=0 to=5 patience=20
    CALL at=0 name=bbb from=6 to=7 patience=1
    SERVICE at=2 car=A ticks=3
"""


def floor_lines(out):
    return [line for line in out if line.startswith("FLOOR ")]


def core_run(by, floors):
    return run(spec_of(starts=(0, 7, 0), features={"waitstats": {"by": by, "floors": floors}}), CORE)


def test_lines_per_floor_with_every_floor():
    # Floor 0: 2 waits, both boarded, total 2, max 1. Floor 5: 1 wait, boarded, total 2, max 2. Every other floor of
    # the 8 floors gets a line of zeros.
    assert floor_lines(core_run("FLOOR", "ALL")) == [
        "FLOOR 0 2 2 2 1", "FLOOR 1 0 0 0 0", "FLOOR 2 0 0 0 0", "FLOOR 3 0 0 0 0", "FLOOR 4 0 0 0 0",
        "FLOOR 5 1 1 2 2", "FLOOR 6 0 0 0 0", "FLOOR 7 0 0 0 0",
    ]


def test_lines_per_floor_and_direction():
    # USED leaves out the lines whose calls is 0.
    assert floor_lines(core_run("CALL", "USED")) == ["FLOOR 0 UP 2 2 2 1", "FLOOR 5 DOWN 1 1 2 2"]
    assert floor_lines(core_run("FLOOR", "USED")) == ["FLOOR 0 2 2 2 1", "FLOOR 5 1 1 2 2"]
    # ALL per floor and direction: 0 UP, then UP and DOWN for floors 1 to 6, then 7 DOWN: 14 lines.
    lines = floor_lines(core_run("CALL", "ALL"))
    assert len(lines) == 14
    assert lines[:3] == ["FLOOR 0 UP 2 2 2 1", "FLOOR 1 UP 0 0 0 0", "FLOOR 1 DOWN 0 0 0 0"]
    assert lines[10] == "FLOOR 5 DOWN 1 1 2 2" and lines[-1] == "FLOOR 7 DOWN 0 0 0 0"


def test_waits_again_after_service_and_a_give_up():
    # aaa's two waits count apart, each at the floor of its own CALL event; bbb's wait, ended by its give-up, counts
    # only in calls.
    spec = spec_of(starts=(0, 7, 0), features={"patience": {"limit": 9, "counts": "ALL"}, "service": {"mode": "NOW"},
                                               "waitstats": {"by": "CALL", "floors": "USED"}})
    out = run(spec, MODELS)
    assert "0 GIVEUP bbb 6" in out and "3 CALL aaa 2 UP" in out and "7 BOARD aaa B" in out
    assert floor_lines(out) == ["FLOOR 0 UP 1 1 1 1", "FLOOR 2 UP 1 1 4 4", "FLOOR 6 UP 1 0 0 0"]
    spec = spec.with_param("waitstats", "by", "FLOOR")
    assert floor_lines(run(spec, MODELS)) == ["FLOOR 0 1 1 1 1", "FLOOR 2 1 1 4 4", "FLOOR 6 1 0 0 0"]


def test_wait_of_length_zero():
    # A is open at floor 0 from tick 0 (aaa's call); bbb calls at tick 1 in the commands step and boards in the doors
    # step of the same tick, with aaa: a wait of length 0.
    spec = spec_of(dwell=2, features={"waitstats": {"by": "FLOOR", "floors": "USED"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        CALL at=1 name=bbb from=0 to=3
    """)
    assert "1 BOARD bbb A" in out
    assert floor_lines(out) == ["FLOOR 0 2 2 1 1"]


def test_waitstats_smoke_and_witnesses():
    smoke(["waitstats", "patience", "service", "weights"], n_specs=6, n_workloads=10)
    found = witnessed_changes("waitstats", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("The wait statistics", 0) >= 10, found  # both changes share this start
