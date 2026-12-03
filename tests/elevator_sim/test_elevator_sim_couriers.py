"""Couriers on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def couriers(resume, pause=2):
    return {"couriers": {"resume": resume, "pause": pause}}


def test_courier_waits_again_at_once_at_its_via_floor():
    # aaa's first leg goes to its via floor 2, so it waits at 0 to go UP. A opens for it at 0 in the departure step of
    # tick 0, it boards at 1 and A reaches 2 at tick 3 (opening with NONE: no work beyond). aaa alights there, finishes
    # its first leg and (NOW) begins to wait at 2 at once for 5: CALL right after its ALIGHT. The call goes to A, the
    # nearest, which takes UP from aaa in the doors step; aaa boards, and arrives at 5 at tick 6. bbb, with no via,
    # rides B from 7 to 6. Waits: aaa 1 (tick 0), ride 5 (ticks 1 to 5); legs 2 for aaa and `-` for bbb.
    spec = spec_of(starts=(0, 7, 0), features=couriers("NOW"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5 via=2
        CALL at=0 name=bbb from=7 to=6
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 7 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 7 DOWN B", "0 OPEN A 0 UP",
        "0 OPEN B 7 DOWN",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 BOARD bbb B", "1 CLOSE B 7", "1 DEPART A 0 UP", "1 DEPART B 7 DOWN",
        "2 OPEN B 6 NONE", "2 ALIGHT bbb B", "2 CLOSE B 6",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CALL aaa 2 UP", "3 ASSIGN 2 UP A", "3 BOARD aaa A", "3 CLOSE A 2",
        "3 DEPART A 2 UP",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 CLOSE A 5",
        "END 7", "PASSENGER aaa DONE 6 1 5 2", "PASSENGER bbb DONE 2 1 1 -", "CAR A 5 5 3", "CAR B 6 1 2",
    ]


def test_courier_pauses_at_its_via_floor():
    # The via floor 3 is above both 0 and 1: aaa rides up to 3 (tick 4), pauses there for 2 ticks (PAUSED, no wait
    # or ride time), and at tick 6, at the end of the motion step, begins to wait at 3 to go DOWN to 1. A, idle at 3,
    # gets the call and opens in the departure step of tick 6 with DOWN; aaa boards at 7 and arrives at 1 at tick 9.
    # Wait 1 + 1 (ticks 0 and 6), ride 3 + 2.
    spec = spec_of(starts=(0, 7, 0), features=couriers("PAUSE", 2))
    out = run(spec, "CALL at=0 name=aaa from=0 to=1 via=3")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "4 OPEN A 3 NONE", "4 ALIGHT aaa A", "4 CLOSE A 3",
        "6 CALL aaa 3 DOWN", "6 ASSIGN 3 DOWN A", "6 OPEN A 3 DOWN",
        "7 BOARD aaa A", "7 CLOSE A 3", "7 DEPART A 3 DOWN",
        "9 OPEN A 1 NONE", "9 ALIGHT aaa A", "9 CLOSE A 1",
        "END 10", "PASSENGER aaa DONE 9 2 5 2", "CAR A 1 5 4", "CAR B 7 0 0",
    ]


def test_goto_to_the_final_destination_ends_the_trip_after_one_leg():
    # aaa rides A up toward its via floor 2; the GOTO of tick 2 gives the leg that it is on the destination 5, its
    # final destination, so A goes on past 2 and aaa's trip ends at 5 (tick 6) after one leg: legs 1, gotos 1.
    spec = spec_of(starts=(0, 7, 0), features={**couriers("NOW"), "redirect": {"same": "KEEP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5 via=2
        GOTO at=2 name=aaa to=5
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 GOTO aaa 5",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 CLOSE A 5",
        "END 7", "PASSENGER aaa DONE 6 1 5 1 1", "CAR A 5 5 2", "CAR B 7 0 0",
    ]


def test_the_errand_of_a_courier_is_at_its_final_destination():
    # As in the first test, aaa reaches its via floor 2 at tick 3 without going on its errand there. At 5 (tick 6) it
    # finishes its last leg and goes on its errand of 2 ticks, back to 0 (ORIGIN); it comes back at tick 8 after the
    # commands, A (at 5) opens for it, and it reaches 0 at tick 14. Legs 2, trips 2; wait 1 + 1, ride 5 + 5.
    spec = spec_of(starts=(0, 7, 0), features={**couriers("NOW"), "errands": {"back": "ORIGIN"}})
    out = run(spec, "CALL at=0 name=aaa from=0 to=5 via=2 stay=2")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CALL aaa 2 UP", "3 ASSIGN 2 UP A", "3 BOARD aaa A", "3 CLOSE A 2",
        "3 DEPART A 2 UP",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 ERRAND aaa 5 0", "6 CLOSE A 5",
        "8 CALL aaa 5 DOWN", "8 ASSIGN 5 DOWN A", "8 OPEN A 5 DOWN",
        "9 BOARD aaa A", "9 CLOSE A 5", "9 DEPART A 5 DOWN",
        "14 OPEN A 0 NONE", "14 ALIGHT aaa A", "14 CLOSE A 0",
        "END 15", "PASSENGER aaa DONE 14 2 10 2 2", "CAR A 0 10 5", "CAR B 7 0 0",
    ]


def test_paused_courier_waits_where_its_first_leg_ended():
    # The GOTO of tick 1 gives ann, still waiting at 0, the destination 1 for its first leg (same direction, KEEP).
    # ann boards A at 1 and A opens at 1 at tick 2; ann finishes its first leg there, not at its via floor 2, and
    # pauses there for 2 ticks. At tick 4, at the end of the motion step, it begins to wait at 1, the floor where it
    # paused, for 6. A (at 1) gets the call and opens in the departure step; ann boards at 5 and arrives at tick 10.
    # Wait 1 + 1 (ticks 0 and 4), ride 1 + 5; legs 2, gotos 1.
    spec = spec_of(starts=(0, 7, 0), features={**couriers("PAUSE", 2), "redirect": {"same": "KEEP"}})
    out = run(spec, """
        CALL at=0 name=ann from=0 to=6 via=2
        GOTO at=1 name=ann to=1
    """)
    assert out == [
        "0 CALL ann 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 GOTO ann 1", "1 BOARD ann A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 OPEN A 1 NONE", "2 ALIGHT ann A", "2 CLOSE A 1",
        "4 CALL ann 1 UP", "4 ASSIGN 1 UP A", "4 OPEN A 1 UP",
        "5 BOARD ann A", "5 CLOSE A 1", "5 DEPART A 1 UP",
        "10 OPEN A 6 NONE", "10 ALIGHT ann A", "10 CLOSE A 6",
        "END 11", "PASSENGER ann DONE 10 2 6 2 1", "CAR A 6 6 4", "CAR B 7 0 0",
    ]


def test_trip_back_from_an_errand_is_no_leg():
    # As in the GOTO test, the GOTO of tick 2 makes 5, the final destination, the destination of ann's first leg: at
    # 5 (tick 6) its trip ends after one leg and it goes on its errand there, back to 0. It comes back at tick 8 and
    # rides A down to 0 (tick 14); that trip back finishes no leg, so legs stays 1. Trips 2 (AWAY, DONE), gotos 1.
    spec = spec_of(starts=(0, 7, 0), features={**couriers("NOW"), "errands": {"back": "ORIGIN"},
                                               "redirect": {"same": "KEEP"}})
    out = run(spec, """
        CALL at=0 name=ann from=0 to=5 via=2 stay=2
        GOTO at=2 name=ann to=5
    """)
    assert out == [
        "0 CALL ann 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD ann A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 GOTO ann 5",
        "6 OPEN A 5 NONE", "6 ALIGHT ann A", "6 ERRAND ann 5 0", "6 CLOSE A 5",
        "8 CALL ann 5 DOWN", "8 ASSIGN 5 DOWN A", "8 OPEN A 5 DOWN",
        "9 BOARD ann A", "9 CLOSE A 5", "9 DEPART A 5 DOWN",
        "14 OPEN A 0 NONE", "14 ALIGHT ann A", "14 CLOSE A 0",
        "END 15", "PASSENGER ann DONE 14 2 10 1 2 1", "CAR A 0 10 4", "CAR B 7 0 0",
    ]


def test_a_later_goto_gives_back_a_last_leg():
    # The GOTO of tick 1 gives ann's first leg its final destination 5, and the GOTO of tick 2 (ann rides A) the
    # floor 3. The destination that ann has when it arrives, 3, is not its final destination: it finishes its first
    # leg at 3 (tick 4), begins to wait there at once for 5, boards A again in the same doors step (A takes UP from
    # it) and finishes its last leg at 5 at tick 6. Legs 2, gotos 2.
    spec = spec_of(starts=(0, 7, 0), features={**couriers("NOW"), "redirect": {"same": "KEEP"}})
    out = run(spec, """
        CALL at=0 name=ann from=0 to=5 via=2
        GOTO at=1 name=ann to=5
        GOTO at=2 name=ann to=3
    """)
    assert out == [
        "0 CALL ann 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 GOTO ann 5", "1 BOARD ann A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 GOTO ann 3",
        "4 OPEN A 3 NONE", "4 ALIGHT ann A", "4 CALL ann 3 UP", "4 ASSIGN 3 UP A", "4 BOARD ann A", "4 CLOSE A 3",
        "4 DEPART A 3 UP",
        "6 OPEN A 5 NONE", "6 ALIGHT ann A", "6 CLOSE A 5",
        "END 7", "PASSENGER ann DONE 6 1 5 2 2", "CAR A 5 5 3", "CAR B 7 0 0",
    ]


def test_couriers_smoke_and_witnesses():
    smoke(["couriers", "transfers", "errands", "stairs", "cancel", "redirect", "service", "balk"], n_specs=8,
          n_workloads=10)
    found = witnessed_changes("couriers", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert found.get("A courier who arrives at its via floor", 0) >= 5, found
