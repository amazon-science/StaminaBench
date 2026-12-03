"""Floor log (floorlog), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# 8 floors, A at 0 and B at 7. OPEN events: 0 OPEN A 0 UP, 4 OPEN A 3 UP (aaa alights), 4 OPEN B 5 DOWN (ccc
# boards), 6 OPEN A 5 NONE (bbb alights), 9 OPEN B 0 NONE (ccc alights); no HALT event; END 10.
CORE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=5
    CALL at=2 name=ccc from=5 to=0
"""

# bbb (patience 1) calls at 6 UP and gets B, which departs from 7 at tick 0; bbb gives up in the tally step of tick
# 0, so B, with no stop left, halts at 6 at tick 1. 0 OPEN A 0 UP; aaa boards at tick 1 and A opens at 3 at tick 4
# with the direction NONE (aaa alights); END 5.
HALTS = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=6 to=7 patience=1
"""


def floor_lines(out):
    return [line for line in out if line.startswith("FLOORLOG ")]


def floorlog(order, floors, extra=None):
    return spec_of(starts=(0, 7, 0), features=dict(extra or {}, floorlog={"order": order, "floors": floors}))


def test_every_floor_from_floor_0_up():
    # Floor 0: one OPEN UP, one OPEN NONE, ccc alights; floor 3: one OPEN UP, aaa alights; floor 5: one OPEN DOWN,
    # one OPEN NONE, bbb alights. The other floors get lines of zeros.
    assert floor_lines(run(floorlog("FLOOR", "ALL"), CORE)) == [
        "FLOORLOG 0 1 0 1 0 1", "FLOORLOG 1 0 0 0 0 0", "FLOORLOG 2 0 0 0 0 0", "FLOORLOG 3 1 0 0 0 1",
        "FLOORLOG 4 0 0 0 0 0", "FLOORLOG 5 0 1 1 0 1", "FLOORLOG 6 0 0 0 0 0", "FLOORLOG 7 0 0 0 0 0"]


def test_busiest_floors_first():
    # BUSY: floors 0 and 5 have 2 OPEN events each (floor 0 first, the lower), then floor 3 with 1, then the floors
    # with none, from the lowest up. USED leaves out the floors whose five counts are all 0.
    assert floor_lines(run(floorlog("BUSY", "USED"), CORE)) == [
        "FLOORLOG 0 1 0 1 0 1", "FLOORLOG 5 0 1 1 0 1", "FLOORLOG 3 1 0 0 0 1"]
    assert floor_lines(run(floorlog("BUSY", "ALL"), CORE))[3:] == [
        "FLOORLOG 1 0 0 0 0 0", "FLOORLOG 2 0 0 0 0 0", "FLOORLOG 4 0 0 0 0 0", "FLOORLOG 6 0 0 0 0 0",
        "FLOORLOG 7 0 0 0 0 0"]


def test_halts_count_and_keep_a_floor_in_the_log():
    # Floor 6 has a HALT and no OPEN event: with USED it keeps its line, and with BUSY it comes after the floors
    # with an OPEN event (0 and 3 have one each, 0 first).
    patience = {"patience": {"limit": 9, "counts": "ALL"}}
    out = run(floorlog("FLOOR", "USED", patience), HALTS)
    assert "1 HALT B 6" in out and "4 OPEN A 3 NONE" in out
    assert floor_lines(out) == ["FLOORLOG 0 1 0 0 0 0", "FLOORLOG 3 0 0 1 0 1", "FLOORLOG 6 0 0 0 1 0"]
    assert floor_lines(run(floorlog("BUSY", "USED", patience), HALTS)) == [
        "FLOORLOG 0 1 0 0 0 0", "FLOORLOG 3 0 0 1 0 1", "FLOORLOG 6 0 0 0 1 0"]


def test_alighting_before_the_destination_counts():
    # SERVICE (NOW) at tick 2 for A, which moves with aaa toward 5: A stops at floor 2 at tick 3 with the direction
    # NONE and aaa alights there, before its destination, and waits at 2 again. B (halted at 6 at tick 1, after bbb
    # gave up) comes down for aaa: it opens at 2 at tick 7 with the direction UP (the call 2 UP), and at 5 at tick 10
    # with NONE, where aaa alights. Floor 2: OPEN NONE (A), OPEN UP (B), 1 alight; floor 5: OPEN NONE, 1 alight.
    spec = floorlog("FLOOR", "USED", {"patience": {"limit": 9, "counts": "ALL"}, "service": {"mode": "NOW"}})
    workload = """
        CALL at=0 name=aaa from=0 to=5 patience=20
        CALL at=0 name=bbb from=6 to=7 patience=1
        SERVICE at=2 car=A ticks=3
    """
    out = run(spec, workload)
    assert "3 OPEN A 2 NONE" in out and "3 ALIGHT aaa A" in out and "7 OPEN B 2 UP" in out
    assert floor_lines(out) == ["FLOORLOG 0 1 0 0 0 0", "FLOORLOG 2 1 0 1 0 1", "FLOORLOG 5 0 0 1 0 1",
                                "FLOORLOG 6 0 0 0 1 0"]


def test_floorlog_smoke_and_witnesses():
    smoke(["floorlog", "patience", "service", "weights", "doortime", "fire", "groups", "stairs"], n_specs=6,
          n_workloads=10)
    found = witnessed_changes("floorlog", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("The `FLOORLOG` lines", "The floor log"):
        assert found.get(key, 0) >= 5, found
