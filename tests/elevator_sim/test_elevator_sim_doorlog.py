"""Door log (doorlog), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# Dwell 1, A at 0 and B at 7. A: OPEN at 0 at tick 0, aaa and bbb board at tick 1 and it closes (length 1); OPEN at
# 3 at tick 4, aaa alights, CLOSE at 4 (length 0); OPEN at 5 at tick 6, bbb alights, CLOSE at 6 (length 0). B: OPEN at
# 5 at tick 4, ccc boards, CLOSE at 4; OPEN at 0 at tick 9, ccc alights, CLOSE at 9. Only A is OPEN at a tally step,
# at tick 0, when nobody boarded or alighted. The CAR lines start with floor, floors and opens.
CORE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=5
    CALL at=2 name=ccc from=5 to=0
"""


def car_lines(out):
    return [line for line in out if line.startswith("CAR ")]


def doorlog(use, extra=None, **core):
    return spec_of(starts=(0, 7, 0), **core, features=dict(extra or {}, doorlog={"use": use}))


def test_cycles_with_boards_and_alights():
    # ANY: no cycle is wasted; the longest is A's first, 1 tick; A has 1 quiet tick (tick 0).
    assert car_lines(run(doorlog("ANY"), CORE)) == ["CAR A 5 5 3 3 0 1 1", "CAR B 0 7 2 2 0 0 0"]
    # BOARD: the cycles in which riders only alighted are wasted: A's second and third, B's second.
    assert car_lines(run(doorlog("BOARD"), CORE)) == ["CAR A 5 5 3 3 2 1 1", "CAR B 0 7 2 2 1 0 0"]


def test_longer_openings_and_quiet_ticks():
    # Dwell 2. A opens at 0 at tick 0, aaa and bbb board at tick 1, it closes at tick 2 (length 2) and departs; it
    # opens at 3 at tick 5 (aaa alights) and closes at 6, and opens at 5 at tick 8 (bbb alights) and closes at 9. B
    # gets 5 DOWN at tick 2, opens there at tick 4 (ccc boards) and closes at 5, and opens at 0 at tick 10 (ccc
    # alights) and closes at 11; END 12. A is OPEN at the tally steps of ticks 0, 1, 5 and 8, B at 4 and 10.
    # ANY: the quiet ticks are those without a BOARD or ALIGHT event of the car: A at tick 0 only, B none.
    spec = doorlog("ANY", dwell=2)
    out = run(spec, CORE)
    assert "2 CLOSE A 0" in out and "5 OPEN A 3 UP" in out and "11 CLOSE B 0" in out and "END 12" in out
    assert car_lines(out) == ["CAR A 5 5 3 3 0 2 1", "CAR B 0 7 2 2 0 1 0"]
    # BOARD: A's ticks 5 and 8 and B's tick 10 had only ALIGHT events: they are quiet too.
    assert car_lines(run(spec.with_param("doorlog", "use", "BOARD"), CORE)) == [
        "CAR A 5 5 3 3 2 2 3", "CAR B 0 7 2 2 1 1 1"]


def test_a_wasted_cycle():
    # ccc (patience 1) calls at the lobby; A gets the call and opens at tick 0, ccc gives up in the tally step of
    # tick 0, and A closes at tick 1 with nobody on board: a wasted cycle of length 1, and a quiet tick at tick 0.
    spec = doorlog("ANY", {"patience": {"limit": 9, "counts": "ALL"}})
    assert car_lines(run(spec, "CALL at=0 name=ccc from=0 to=3 patience=1")) == [
        "CAR A 0 0 1 1 1 1 1", "CAR B 7 0 0 0 0 0 0"]


def test_cycles_with_doortime():
    # Opening and closing take 1 tick each. A begins to open at 0 at tick 0 and is OPEN in the doors step of tick 1,
    # aaa and bbb board at tick 2, it begins to close and closes at tick 3: length 3 − 1 = 2. It opens at 3 and 5 in
    # the doors steps of ticks 6 and 10 (aaa and bbb alight) and closes at ticks 8 and 12: lengths 2. B is OPEN at 5
    # in the doors step of tick 4, ccc boards at tick 5, CLOSE at 6; it opens at 0 at tick 11 (ccc alights), CLOSE
    # at 13. OPEN at tally steps: A at ticks 1, 6 and 10, B at 4 and 11; the quiet ones are A's tick 1 and B's tick
    # 4. The doortime field doors comes first: A is OPENING or CLOSING at the tally steps of ticks 0, 2, 7 and 11, B
    # at 5 and 12.
    spec = doorlog("ANY", {"doortime": {"opening": 1, "closing": 1, "reopen": "OFF"}})
    out = run(spec, CORE)
    assert "1 OPEN A 0 UP" in out and "3 CLOSE A 0" in out and "13 CLOSE B 0" in out
    assert car_lines(out) == ["CAR A 5 5 3 4 3 0 2 1", "CAR B 0 7 2 2 2 0 2 1"]


def test_doorlog_smoke_and_witnesses():
    smoke(["doorlog", "patience", "service", "weights", "doortime", "fire", "breakdowns", "holddoor",
           "independent", "nudging"], n_specs=6, n_workloads=10)
    found = witnessed_changes("doorlog", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("The door log", 0) >= 5, found
