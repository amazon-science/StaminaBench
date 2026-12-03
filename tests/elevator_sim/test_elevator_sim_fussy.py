"""Fussy passengers on hand-derived workloads: refusals, the call losing its car at once or at the close, the cars
that cannot take a fussy call, smoke and witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def fussy(call="DROP", crowd=2):
    return {"fussy": {"call": call, "crowd": crowd}}


TRIO = """
    CALL at=0 name=aaa from=0 to=5
    CALL at=0 name=bbb from=0 to=5
    CALL at=0 name=ccc from=0 to=6 fussy=1
"""


def test_drop_refuses_a_full_car_and_the_call_goes_to_the_other_car():
    # A opens at the lobby with 2 open ticks. At tick 1 aaa and bbb board; ccc has room but A has 2 riders: REFUSE,
    # and with DROP (0, UP) loses A at once. At tick 2 the call is a fussy call and A is too full for it, so it goes
    # to B although A is nearer; ccc refuses A again in the doors step, and A closes. B comes down from 7 and opens
    # at 0 at tick 9 for its call in the opposite direction, empty, so ccc boards it.
    spec = spec_of(starts=(0, 7, 0), dwell=2, features=fussy())
    assert run(spec, TRIO) == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A", "1 REFUSE ccc A",
        "2 ASSIGN 0 UP B", "2 REFUSE ccc A", "2 CLOSE A 0", "2 DEPART A 0 UP", "2 DEPART B 7 DOWN",
        "7 OPEN A 5 NONE", "7 ALIGHT aaa A", "7 ALIGHT bbb A",
        "8 CLOSE A 5",
        "9 OPEN B 0 UP", "9 BOARD ccc B",
        "10 CLOSE B 0", "10 DEPART B 0 UP",
        "16 OPEN B 6 NONE", "16 ALIGHT ccc B",
        "17 CLOSE B 6",
        "END 18", "PASSENGER aaa DONE 7 1 6 0", "PASSENGER bbb DONE 7 1 6 0", "PASSENGER ccc DONE 16 9 7 2",
        "CAR A 5 5 2", "CAR B 6 13 2",
    ]


def test_keep_holds_the_car_until_it_closes():
    # KEEP: the call stays A's after the refusals of ticks 1 and 2, and loses A when A closes at tick 2 (keep is
    # off). At tick 3 A, at 1 with 2 riders, cannot take the fussy call: it goes to B.
    spec = spec_of(starts=(0, 7, 0), dwell=2, features=fussy(call="KEEP"))
    assert run(spec, TRIO)[5:14] == [
        "1 BOARD aaa A", "1 BOARD bbb A", "1 REFUSE ccc A",
        "2 REFUSE ccc A", "2 CLOSE A 0", "2 DEPART A 0 UP",
        "3 ASSIGN 0 UP B", "3 DEPART B 7 DOWN",
        "7 OPEN A 5 NONE",
    ]


def test_keep_loses_the_car_at_the_close_even_when_calls_keep_their_car():
    # keep is on, so a call that is still on keeps its car when the car closes, but a call whose fussy passenger
    # refused the car loses it right after the CLOSE event. B gets it at tick 2.
    spec = spec_of(starts=(0, 7, 0), keep=True, features=fussy(call="KEEP"))
    assert run(spec, TRIO)[5:12] == [
        "1 BOARD aaa A", "1 BOARD bbb A", "1 REFUSE ccc A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP B", "2 DEPART B 7 DOWN",
    ]


def test_a_passenger_without_room_does_not_refuse():
    # Capacity 2, too full from 1 rider: aaa boards, fff refuses (1 rider), bbb boards, and ccc has no room in the
    # full car, so it does not refuse. The call, with fff and ccc, both fussy, goes to B at tick 2. B opens at 0 at
    # tick 9: fff boards the empty car, and ccc then refuses B, which has 1 rider; with DROP the call loses B, and at
    # tick 10 it goes to A, idle at 3 with no riders (B has 1).
    spec = spec_of(starts=(0, 7, 0), capacity=2, features=fussy(crowd=1))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=0 name=fff from=0 to=3 fussy=1
        CALL at=0 name=bbb from=0 to=3
        CALL at=0 name=ccc from=0 to=3 fussy=1
    """)
    assert out[6:12] == ["1 BOARD aaa A", "1 REFUSE fff A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
                         "2 ASSIGN 0 UP B"]
    assert out[17:24] == ["9 OPEN B 0 UP", "9 BOARD fff B", "9 REFUSE ccc B", "9 CLOSE B 0", "9 DEPART B 0 UP",
                          "10 ASSIGN 0 UP A", "10 DEPART A 3 DOWN"]
    assert out[-6:-2] == ["PASSENGER aaa DONE 4 1 3 0", "PASSENGER fff DONE 12 9 3 1",
                          "PASSENGER bbb DONE 4 1 3 0", "PASSENGER ccc DONE 16 13 3 1"]


def test_fussy_smoke_and_witnesses():
    smoke(["fussy"], n_specs=10, n_workloads=10)
    smoke(["fussy", "groups", "weights", "boardtime", "wheelchair", "reassign", "callage", "nightmode", "bypass",
           "redirect", "doortime"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("fussy", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 12, found
