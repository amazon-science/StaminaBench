"""Redirect on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def redirect(same, **more):
    return dict({"redirect": {"same": same}}, **more)


def test_waiting_passenger_turns_around():
    # A comes down from 7 for (3, UP). At tick 2 aaa's new destination 1 turns it DOWN: it leaves the waiting line, the
    # call (3, UP) goes off and A loses it, and aaa begins to wait again (CALL). The new call (3, DOWN) goes to A, at 5
    # (B is at 7). A stops at 3 at tick 4 for its call in its direction and opens with DOWN.
    spec = spec_of(starts=(7, 7, 7), features=redirect("KEEP"))
    out = run(spec, """
        CALL at=0 name=aaa from=3 to=5
        GOTO at=2 name=aaa to=1
    """)
    assert out == [
        "0 CALL aaa 3 UP", "0 ASSIGN 3 UP A", "0 DEPART A 7 DOWN",
        "2 GOTO aaa 1", "2 CALL aaa 3 DOWN", "2 ASSIGN 3 DOWN A",
        "4 OPEN A 3 DOWN", "4 BOARD aaa A", "4 CLOSE A 3", "4 DEPART A 3 DOWN",
        "6 OPEN A 1 NONE", "6 ALIGHT aaa A", "6 CLOSE A 1",
        "END 7", "PASSENGER aaa DONE 6 4 2 1", "CAR A 1 6 2", "CAR B 7 0 0",
    ]


SAME_WAY = """
    CALL at=0 name=aaa from=3 to=5
    GOTO at=2 name=aaa to=6
"""


def test_same_direction_keep():
    # KEEP: aaa keeps its place and the call keeps A. A reaches 3 at tick 4 going DOWN and stops for its call in the
    # opposite direction, having no work below; it opens with UP and takes aaa to 6.
    spec = spec_of(starts=(7, 7, 7), features=redirect("KEEP"))
    assert run(spec, SAME_WAY) == [
        "0 CALL aaa 3 UP", "0 ASSIGN 3 UP A", "0 DEPART A 7 DOWN",
        "2 GOTO aaa 6",
        "4 OPEN A 3 UP", "4 BOARD aaa A", "4 CLOSE A 3", "4 DEPART A 3 UP",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 CLOSE A 6",
        "END 8", "PASSENGER aaa DONE 7 4 3 1", "CAR A 6 7 2", "CAR B 7 0 0",
    ]


def test_same_direction_again():
    # AGAIN: aaa leaves and begins to wait again; as it was the only passenger of (3, UP), the call goes off, loses A
    # and comes on again with no car; the assignment step of tick 2 gives it to A again (at 5, nearer than B).
    spec = spec_of(starts=(7, 7, 7), features=redirect("AGAIN"))
    assert run(spec, SAME_WAY)[3:6] == ["2 GOTO aaa 6", "2 CALL aaa 3 UP", "2 ASSIGN 3 UP A"]


def test_rider_turned_back_and_an_idle_car_opens():
    # aaa rides A up from 0. At tick 3 (A just reached 2) its destination becomes 1: at 4, A has no work beyond 3
    # upward and halts at 3; then, in the commands step of tick 4, aaa's destination becomes 3, the floor of the idle
    # A. In the departure step of tick 4, A opens there, before the choice of that step: no work, no call, so NONE;
    # aaa alights. A closes at 5. Ride 3 (ticks 1 to 3), two GOTO events.
    spec = spec_of(starts=(0, 7, 0), features=redirect("KEEP"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        GOTO at=3 name=aaa to=1
        GOTO at=4 name=aaa to=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 GOTO aaa 1",
        "4 HALT A 3", "4 GOTO aaa 3", "4 OPEN A 3 NONE", "4 ALIGHT aaa A",
        "5 CLOSE A 3",
        "END 6", "PASSENGER aaa DONE 4 1 3 2", "CAR A 3 3 2", "CAR B 7 0 0",
    ]


def test_rider_turned_back_reverses():
    # Without the second GOTO, A halts at 3 at tick 4 and departs down in the same tick (work beyond in the opposite
    # direction), and opens at 1 at tick 6.
    spec = spec_of(starts=(0, 7, 0), features=redirect("AGAIN"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        GOTO at=3 name=aaa to=1
    """)
    assert out[6:] == ["3 GOTO aaa 1", "4 HALT A 3", "4 DEPART A 3 DOWN", "6 OPEN A 1 NONE", "6 ALIGHT aaa A",
                       "6 CLOSE A 1", "END 7", "PASSENGER aaa DONE 6 1 5 1", "CAR A 1 5 2", "CAR B 7 0 0"]


def test_rider_of_an_open_car_alights_at_once():
    # Open ticks 2. A takes aaa at 0 and opens at 2 for bbb at tick 4. At tick 5 A is still open at 2 and aaa's new
    # destination is 2: it alights at once and enters DONE. A closes at 5 and takes bbb to 4,
    # where its door stays open for the doors steps of ticks 7 and 8.
    spec = spec_of(starts=(0, 7, 0), dwell=2, features=redirect("KEEP"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=0 name=bbb from=2 to=4
        GOTO at=5 name=aaa to=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 2 UP", "0 ASSIGN 0 UP A", "0 ASSIGN 2 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A",
        "2 CLOSE A 0", "2 DEPART A 0 UP",
        "4 OPEN A 2 UP", "4 BOARD bbb A",
        "5 GOTO aaa 2", "5 ALIGHT aaa A", "5 CLOSE A 2", "5 DEPART A 2 UP",
        "7 OPEN A 4 NONE", "7 ALIGHT bbb A", "8 CLOSE A 4",
        "END 9", "PASSENGER aaa DONE 5 1 4 1", "PASSENGER bbb DONE 7 4 3 0", "CAR A 4 4 3", "CAR B 7 0 0",
    ]


def test_failures():
    # zzz does not exist; aaa's `to` is its destination; bbb waits at 4, its `to`; ccc's CALL comes later; aaa at tick
    # 9 has terminated.
    spec = spec_of(starts=(7, 7, 7), features=redirect("KEEP"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=0 name=bbb from=4 to=6
        GOTO at=1 name=zzz to=2
        GOTO at=1 name=aaa to=3
        GOTO at=1 name=bbb to=4
        GOTO at=1 name=ccc to=4
        CALL at=2 name=ccc from=1 to=2
        GOTO at=30 name=aaa to=5
    """)
    assert [line for line in out if "GOTO" in line] == [
        "1 GOTO_FAILED zzz", "1 GOTO_FAILED aaa", "1 GOTO_FAILED bbb", "1 GOTO_FAILED ccc", "30 GOTO_FAILED aaa"]


def test_errand_meetings():
    # aaa goes on its errand at 5 at tick 4, back to 2 (see the errands tests). At tick 5, GOTO 5 fails (the floor of
    # its errand) and GOTO 2 fails (already its destination); at 6, GOTO 6 makes 6 its destination. It comes back at
    # 7, waits at 5 to go UP, and A takes it to 6, where it enters DONE: no second errand.
    spec = spec_of(starts=(2, 7, 0), features=redirect("KEEP", errands={"back": "ORIGIN"}))
    out = run(spec, """
        CALL at=0 name=aaa from=2 to=5 stay=3
        GOTO at=5 name=aaa to=5
        GOTO at=5 name=aaa to=2
        GOTO at=6 name=aaa to=6
    """)
    assert out[6:] == [
        "4 OPEN A 5 NONE", "4 ALIGHT aaa A", "4 ERRAND aaa 5 2", "4 CLOSE A 5",
        "5 GOTO_FAILED aaa", "5 GOTO_FAILED aaa", "6 GOTO aaa 6",
        "7 CALL aaa 5 UP", "7 ASSIGN 5 UP A", "7 OPEN A 5 UP",
        "8 BOARD aaa A", "8 CLOSE A 5", "8 DEPART A 5 UP",
        "9 OPEN A 6 NONE", "9 ALIGHT aaa A", "9 CLOSE A 6",
        "END 10", "PASSENGER aaa DONE 9 2 4 2 1", "CAR A 6 4 4", "CAR B 7 0 0",
    ]


def test_no_errand_when_the_trip_back_would_end_where_it_is():
    # aaa rides from 2 with an errand; at tick 2 its destination becomes 2, the floor it would go back to (ORIGIN). A
    # halts at 4 at tick 3 and goes back down; at 2 aaa alights and enters DONE without an errand: trips 1.
    spec = spec_of(starts=(2, 7, 0), features=redirect("KEEP", errands={"back": "ORIGIN"}))
    out = run(spec, """
        CALL at=0 name=aaa from=2 to=5 stay=3
        GOTO at=2 name=aaa to=2
    """)
    assert out == [
        "0 CALL aaa 2 UP", "0 ASSIGN 2 UP A", "0 OPEN A 2 UP",
        "1 BOARD aaa A", "1 CLOSE A 2", "1 DEPART A 2 UP",
        "2 GOTO aaa 2",
        "3 HALT A 4", "3 DEPART A 4 DOWN",
        "5 OPEN A 2 NONE", "5 ALIGHT aaa A", "5 CLOSE A 2",
        "END 6", "PASSENGER aaa DONE 5 1 4 1 1", "CAR A 2 4 2", "CAR B 7 0 0",
    ]


def test_pending_cancel_fails_and_stairs_count():
    # The GOTO of a rider whose cancel is pending fails.
    spec = spec_of(starts=(0, 7, 0), features=redirect("KEEP", cancel={"riders": "NEXT"}))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        CANCEL at=2 name=aaa
        GOTO at=3 name=aaa to=4
    """)
    assert "3 GOTO_FAILED aaa" in out


def _stairs_run(same):
    spec = spec_of(travel=2, starts=(7, 7, 7), features=redirect(same, stairs={
        "reach": 1, "after": 3, "per": 2, "trips": "ALL"}))
    return run(spec, """
        CALL at=0 name=aaa from=0 to=3
        GOTO at=4 name=aaa to=1
    """)


def test_keep_keeps_the_wait_at_the_floor():
    # KEEP: at tick 4 aaa's trip becomes 1 floor up; its wait at the floor is 5 in the tally step of tick 4, so it
    # walks then; up takes (2 + 1) × 1 = 3 ticks: it arrives at 7. A, which reached 5 at 4, halts at 4 at 6.
    assert _stairs_run("KEEP") == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "4 GOTO aaa 1", "4 WALK aaa 0",
        "6 HALT A 4",
        "7 ARRIVE aaa 1",
        "END 8", "PASSENGER aaa DONE 7 5 0 1 1", "CAR A 4 3 0", "CAR B 7 0 0",
    ]


def test_again_starts_the_wait_at_the_floor_again():
    # AGAIN: aaa begins to wait again at 4 (A gets the call again), and its wait at the floor reaches 3 at the tally
    # step of tick 6: it walks then and arrives at 9. A reached 4 at 6 and goes on (its call at 0 is still on then);
    # at 8 it reaches 3 with no work and halts.
    assert _stairs_run("AGAIN") == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "4 GOTO aaa 1", "4 CALL aaa 0 UP", "4 ASSIGN 0 UP A",
        "6 WALK aaa 0",
        "8 HALT A 3",
        "9 ARRIVE aaa 1",
        "END 10", "PASSENGER aaa DONE 9 7 0 1 1", "CAR A 3 4 0", "CAR B 7 0 0",
    ]


def test_redirect_smoke_and_witnesses():
    smoke(["redirect", "cancel", "errands", "stairs", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("redirect", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("A waiting passenger whose GOTO command keeps its direction", 0) >= 3, found
