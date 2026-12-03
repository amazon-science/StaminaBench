"""Passing (passing): PASS and REVERSE events and the PASSED lines, on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# B starts at 4. aaa rides A from 0 to 6. At tick 2 (A at 1, moving UP), bbb calls at 3 UP and ccc at 4 DOWN; B is
# nearer to both (1 and 0 against 2 and 3) and gets both, opens at 4 DOWN, takes ccc at 3 and departs DOWN.
# Tick 4: A reaches 3 (bbb waits there UP, but the call is B's and stop_any is off) and goes on; B reaches 3, where
# only bbb waits, UP, and goes on since it has work below. Tick 6: B opens at 1 UP (ccc alights; 3U is above), and
# departs UP. Tick 7: A opens at 6 NONE. Tick 8: B opens at 3 UP and takes bbb; it opens at 7 at tick 12.
WORKLOAD = """
    CALL at=0 name=aaa from=0 to=6
    CALL at=2 name=bbb from=3 to=7
    CALL at=2 name=ccc from=4 to=1
"""


def passing_lines(out):
    return [line for line in out if " PASS " in line or " REVERSE " in line or line.startswith("PASSED ")]


def run_mode(passes, reverse, workload=WORKLOAD, starts=(0, 4, 0), **features):
    features["passing"] = {"pass": passes, "reverse": reverse}
    return run(spec_of(starts=starts, features=features), workload)


def test_every_floor_passed_and_reverse_after_travel():
    # A goes on at 1 to 5 (ticks 2 to 6); B goes on at 3 and 2 (ticks 4, 5), then at 2 (tick 7) and 4, 5, 6 (ticks 9
    # to 11). B's DEPART at tick 6 is UP after its previous DEPART, DOWN at tick 3: REVERSE right after it. Its
    # DEPART at 8 is UP again. A's events come before B's in each motion step.
    out = run_mode("ALL", "TRAVEL")
    assert out[out.index("6 DEPART B 1 UP") + 1] == "6 REVERSE B 1 UP"
    assert passing_lines(out) == [
        "2 PASS A 1", "3 PASS A 2", "4 PASS A 3", "4 PASS B 3", "5 PASS A 4", "5 PASS B 2", "6 PASS A 5",
        "6 REVERSE B 1 UP", "7 PASS B 2", "9 PASS B 4", "10 PASS B 5", "11 PASS B 6",
        "PASSED A 0 1 1 1 1 1 0 0", "PASSED B 0 0 2 1 1 1 1 0",
    ]


def test_only_floors_with_passengers_waiting_in_the_direction():
    # With WAITING, only A at 3 at tick 4 passes: bbb waits there UP, A moves UP, and it does not matter that the
    # call is B's. B at 3 at tick 4 moves DOWN while bbb waits UP: no PASS. With OPEN, B's DEPART UP at tick 6 comes
    # after its OPEN at 1 with UP, and its DEPART at 3 after an OPEN with DOWN at 4: no REVERSE.
    assert passing_lines(run_mode("WAITING", "OPEN")) == [
        "4 PASS A 3", "PASSED A 0 0 0 1 0 0 0 0", "PASSED B 0 0 0 0 0 0 0 0"]


def test_reverse_after_open_without_departure():
    # A at 3 gets 3 UP (xxx) and 1 DOWN (yyy) at tick 0 and opens at 3 with UP, the direction of its call of that
    # floor. xxx gives up in the tally step of tick 0, so at tick 1 nobody boards; A closes, and with no work above
    # departs DOWN: the opposite of the UP of its last OPEN. With TRAVEL it is the first DEPART of A: no REVERSE. A
    # goes on at 2 at tick 2, opens at 1 DOWN at tick 3 for yyy and departs DOWN again.
    workload = """
        CALL at=0 name=xxx from=3 to=5 patience=1
        CALL at=0 name=yyy from=1 to=0
    """
    patience = {"limit": 9, "counts": "ALL"}
    out = run_mode("ALL", "OPEN", workload, starts=(3, 7, 0), patience=patience)
    assert out[:7] == ["0 CALL xxx 3 UP", "0 CALL yyy 1 DOWN", "0 ASSIGN 3 UP A", "0 ASSIGN 1 DOWN A",
                       "0 OPEN A 3 UP", "0 GIVEUP xxx 3", "1 CLOSE A 3"]
    assert passing_lines(out) == ["1 REVERSE A 3 DOWN", "2 PASS A 2", "PASSED A 0 0 1 0 0 0 0 0",
                                  "PASSED B 0 0 0 0 0 0 0 0"]
    out = run_mode("ALL", "TRAVEL", workload, starts=(3, 7, 0), patience=patience)
    assert passing_lines(out) == ["2 PASS A 2", "PASSED A 0 0 1 0 0 0 0 0", "PASSED B 0 0 0 0 0 0 0 0"]


def test_service_stop_is_not_a_pass():
    # See test_elevator_sim_waitstats.py: A, going out of service, goes on at 1 (tick 2) and stops at 2 (tick 3); B
    # halts at 6 (tick 1), then goes on at 5, 4, 3 (ticks 4 to 6), stops at 2 at tick 7 and departs UP after its
    # DEPART DOWN of tick 3 (REVERSE), goes on at 3 and 4, and opens at 5. A's DEPART after coming back: none.
    workload = """
        CALL at=0 name=aaa from=0 to=5 patience=20
        CALL at=0 name=bbb from=6 to=7 patience=1
        SERVICE at=2 car=A ticks=3
    """
    out = run_mode("ALL", "TRAVEL", workload, starts=(0, 7, 0), patience={"limit": 9, "counts": "ALL"},
                   service={"mode": "NOW"})
    assert out[out.index("2 PASS A 1") + 1] == "2 SERVICE A"
    assert passing_lines(out) == [
        "2 PASS A 1", "4 PASS B 5", "5 PASS B 4", "6 PASS B 3", "7 REVERSE B 2 UP", "8 PASS B 3", "9 PASS B 4",
        "PASSED A 0 1 0 0 0 0 0 0", "PASSED B 0 0 0 2 2 1 0 0",
    ]


def test_passing_smoke_and_witnesses():
    smoke(["passing", "patience", "service", "weights"], n_specs=6, n_workloads=10)
    found = witnessed_changes("passing", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("A car that goes on past a floor", "A `DEPART` event is"):
        assert found.get(key, 0) >= 5, found
