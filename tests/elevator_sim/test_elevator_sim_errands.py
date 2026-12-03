"""Errands on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def errands(back):
    return {"errands": {"back": back}}


def test_errand_and_trip_back_to_the_call_floor():
    # A is at 2 and opens there for aaa at tick 0; aaa boards at 1 and A reaches 5 at tick 4, where aaa alights and
    # goes on its errand of 3 ticks: ERRAND right after its ALIGHT, back to 2 (ORIGIN). It comes back at tick 7, after
    # the commands, waits at 5 to go DOWN, A (at 5) gets the call and opens in the departure step; aaa boards at 8 and
    # arrives at 2 at tick 11, DONE. Its wait is 1 + 1, its ride 3 + 3, and it entered AWAY and DONE: trips 2.
    spec = spec_of(starts=(2, 7, 0), features=errands("ORIGIN"))
    out = run(spec, "CALL at=0 name=aaa from=2 to=5 stay=3")
    assert out == [
        "0 CALL aaa 2 UP", "0 ASSIGN 2 UP A", "0 OPEN A 2 UP",
        "1 BOARD aaa A", "1 CLOSE A 2", "1 DEPART A 2 UP",
        "4 OPEN A 5 NONE", "4 ALIGHT aaa A", "4 ERRAND aaa 5 2", "4 CLOSE A 5",
        "7 CALL aaa 5 DOWN", "7 ASSIGN 5 DOWN A", "7 OPEN A 5 DOWN",
        "8 BOARD aaa A", "8 CLOSE A 5", "8 DEPART A 5 DOWN",
        "11 OPEN A 2 NONE", "11 ALIGHT aaa A", "11 CLOSE A 2",
        "END 12", "PASSENGER aaa DONE 11 2 6 2", "CAR A 2 6 4", "CAR B 7 0 0",
    ]


def test_back_to_the_lobby_after_the_commands_of_the_tick():
    # The same errand with LOBBY: aaa goes back to the lobby. At tick 7, the CALL command of bbb takes effect first
    # (waiting number 2), then aaa comes back (waiting number 3); both board A at 8 in waiting order and alight at 0
    # at 13 in boarding order. bbb has no errand: trips 1.
    spec = spec_of(starts=(2, 7, 0), features=errands("LOBBY"))
    out = run(spec, """
        CALL at=0 name=aaa from=2 to=5 stay=3
        CALL at=7 name=bbb from=5 to=0
    """)
    assert out == [
        "0 CALL aaa 2 UP", "0 ASSIGN 2 UP A", "0 OPEN A 2 UP",
        "1 BOARD aaa A", "1 CLOSE A 2", "1 DEPART A 2 UP",
        "4 OPEN A 5 NONE", "4 ALIGHT aaa A", "4 ERRAND aaa 5 0", "4 CLOSE A 5",
        "7 CALL bbb 5 DOWN", "7 CALL aaa 5 DOWN", "7 ASSIGN 5 DOWN A", "7 OPEN A 5 DOWN",
        "8 BOARD bbb A", "8 BOARD aaa A", "8 CLOSE A 5", "8 DEPART A 5 DOWN",
        "13 OPEN A 0 NONE", "13 ALIGHT bbb A", "13 ALIGHT aaa A", "13 CLOSE A 0",
        "END 14", "PASSENGER aaa DONE 13 2 8 2", "PASSENGER bbb DONE 13 1 5 1", "CAR A 0 8 4", "CAR B 7 0 0",
    ]


def test_errand_at_the_lobby_goes_back_to_the_call_floor():
    # With LOBBY, an errand at the lobby goes back to the floor of the CALL command, 3. aaa arrives at 0 at tick 4,
    # comes back at 4 + 2 = 6 and rides from 0 to 3 (ticks 7 to 10).
    spec = spec_of(starts=(3, 7, 0), features=errands("LOBBY"))
    out = run(spec, "CALL at=0 name=aaa from=3 to=0 stay=2")
    assert out == [
        "0 CALL aaa 3 DOWN", "0 ASSIGN 3 DOWN A", "0 OPEN A 3 DOWN",
        "1 BOARD aaa A", "1 CLOSE A 3", "1 DEPART A 3 DOWN",
        "4 OPEN A 0 NONE", "4 ALIGHT aaa A", "4 ERRAND aaa 0 3", "4 CLOSE A 0",
        "6 CALL aaa 0 UP", "6 ASSIGN 0 UP A", "6 OPEN A 0 UP",
        "7 BOARD aaa A", "7 CLOSE A 0", "7 DEPART A 0 UP",
        "10 OPEN A 3 NONE", "10 ALIGHT aaa A", "10 CLOSE A 3",
        "END 11", "PASSENGER aaa DONE 10 2 6 2", "CAR A 3 6 4", "CAR B 7 0 0",
    ]


def test_errand_after_a_walk_and_patience_on_the_trip_back():
    # aaa (patience 4) walks 1 floor down in the tally step of tick 2, when its wait at the floor is 3 and its
    # patience count 3; the call goes off, and A, which came down for it, halts at 4 at tick 3. The walk takes 2 ticks:
    # at tick 4, right after its ARRIVE, aaa goes on its errand, back to 3. It comes back at tick 5 and waits at 2 to go
    # UP (a trip up, so it may not walk); A, at 4, gets the call, departs down, passes 3 at tick 6 and stops at 2 at
    # tick 7 for its call in the opposite direction, opening with UP. aaa boards in the doors step of tick 7. Its
    # patience count started again from 0 at tick 5, so it is 2 at tick 6 and it never gives up; a count that went on
    # from its first wait would have reached 4 at tick 5. Wait 3 + 2, ride 1, walked 1, trips 2.
    spec = spec_of(starts=(7, 7, 7), features={
        "patience": {"limit": 4, "counts": "ALL"},
        "stairs": {"reach": 1, "after": 3, "per": 2, "trips": "DOWN"},
        "errands": {"back": "ORIGIN"}})
    out = run(spec, "CALL at=0 name=aaa from=3 to=2 stay=1")
    assert out == [
        "0 CALL aaa 3 DOWN", "0 ASSIGN 3 DOWN A", "0 DEPART A 7 DOWN",
        "2 WALK aaa 3",
        "3 HALT A 4",
        "4 ARRIVE aaa 2", "4 ERRAND aaa 2 3",
        "5 CALL aaa 2 UP", "5 ASSIGN 2 UP A", "5 DEPART A 4 DOWN",
        "7 OPEN A 2 UP", "7 BOARD aaa A", "7 CLOSE A 2", "7 DEPART A 2 UP",
        "8 OPEN A 3 NONE", "8 ALIGHT aaa A", "8 CLOSE A 3",
        "END 9", "PASSENGER aaa DONE 8 5 1 1 2", "CAR A 3 6 2", "CAR B 7 0 0", "GAVEUP 0",
    ]


def test_errands_smoke_and_witnesses():
    smoke(["errands", "stairs", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("errands", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("A passenger back from its errand", 0) >= 3, found
