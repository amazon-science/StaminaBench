"""Night mode on hand-derived workloads (expected lines derived from the texts of the Night mode section)."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def night(quiet=8, duty="A", calls="KEEP"):
    return {"nightmode": {"quiet": quiet, "duty": duty, "calls": calls}}


def test_the_duty_car_takes_the_first_call_of_the_morning():
    # The last CALL is at 0, so the night begins at the tally of 8 (8 - 0 >= 8); car A is the duty car and B, idle
    # with no stops, rests (ticks of rest at the tallies 8 and 9). bbb's CALL at 10 is assigned during the night,
    # so only to A, although B is nearer; the night ends at the tally of 10.
    spec = spec_of(starts=(0, 7, 0), features=night())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        CALL at=10 name=bbb from=6 to=7
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CLOSE A 2",
        "8 NIGHT B",
        "10 CALL bbb 6 UP", "10 ASSIGN 6 UP A", "10 DEPART A 2 UP", "10 DAY",
        "14 OPEN A 6 UP", "14 BOARD bbb A", "14 CLOSE A 6", "14 DEPART A 6 UP",
        "15 OPEN A 7 NONE", "15 ALIGHT bbb A", "15 CLOSE A 7",
        "END 16", "PASSENGER aaa DONE 3 1 2", "PASSENGER bbb DONE 15 4 1", "CAR A 7 7 4 0", "CAR B 7 0 0 2",
    ]


def test_the_duty_car_nearest_to_the_lobby():
    # LOBBY: at the tally of 8, A is at 6 and B at 0, so B is the duty car and A rests (ticks 8 to 11). bbb's call
    # at 12 goes to B, the only car that can take it, although A is nearer.
    spec = spec_of(starts=(7, 0, 0), features=night(duty="LOBBY"))
    out = run(spec, """
        CALL at=0 name=aaa from=7 to=6
        CALL at=12 name=bbb from=5 to=4
    """)
    assert out == [
        "0 CALL aaa 7 DOWN", "0 ASSIGN 7 DOWN A", "0 OPEN A 7 DOWN",
        "1 BOARD aaa A", "1 CLOSE A 7", "1 DEPART A 7 DOWN",
        "2 OPEN A 6 NONE", "2 ALIGHT aaa A", "2 CLOSE A 6",
        "8 NIGHT A",
        "12 CALL bbb 5 DOWN", "12 ASSIGN 5 DOWN B", "12 DEPART B 0 UP", "12 DAY",
        "17 OPEN B 5 DOWN", "17 BOARD bbb B", "17 CLOSE B 5", "17 DEPART B 5 DOWN",
        "18 OPEN B 4 NONE", "18 ALIGHT bbb B", "18 CLOSE B 4",
        "END 19", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 18 5 1", "CAR A 6 1 2 4", "CAR B 4 6 2 0",
    ]


MOVE_WORKLOAD = """
    CALL at=0 name=aaa from=0 to=1
    CALL at=0 name=bbb from=2 to=1
"""


def test_move_the_calls_of_the_other_cars_go_to_the_duty_car():
    # LEAST and 2 ticks per floor: bbb's call (2, DOWN) goes to B, which has no call, and B comes down from 7. When
    # the night begins at the tally of 8, B is at 3 and loses the call (MOVE); A, the duty car, gets it at 9 and
    # departs. B reaches 2 at 10 with no stop and halts there, then rests (ticks 10 to 13), while A, which reaches
    # 2 at 11, takes bbb.
    spec = spec_of(starts=(0, 7, 0), travel=2, policy="LEAST", features=night(calls="MOVE"))
    assert run(spec, MOVE_WORKLOAD) == [
        "0 CALL aaa 0 UP", "0 CALL bbb 2 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 2 DOWN B", "0 OPEN A 0 UP",
        "0 DEPART B 7 DOWN",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 OPEN A 1 NONE", "3 ALIGHT aaa A", "3 CLOSE A 1",
        "9 ASSIGN 2 DOWN A", "9 DEPART A 1 UP",
        "10 HALT B 2", "10 NIGHT B",
        "11 OPEN A 2 DOWN", "11 BOARD bbb A", "11 CLOSE A 2", "11 DEPART A 2 DOWN",
        "13 OPEN A 1 NONE", "13 ALIGHT bbb A", "13 CLOSE A 1",
        "END 14", "PASSENGER aaa DONE 3 1 2", "PASSENGER bbb DONE 13 11 2", "CAR A 1 3 4 0", "CAR B 2 5 0 4",
    ]


def test_keep_the_other_cars_serve_their_calls():
    # KEEP: B keeps bbb's call through the night and stops for it at 10.
    spec = spec_of(starts=(0, 7, 0), travel=2, policy="LEAST", features=night(calls="KEEP"))
    out = run(spec, MOVE_WORKLOAD)
    assert "9 ASSIGN 2 DOWN A" not in out
    assert out[out.index("3 CLOSE A 1") + 1:out.index("3 CLOSE A 1") + 4] == [
        "10 OPEN B 2 DOWN", "10 BOARD bbb B", "10 CLOSE B 2"]


def test_when_the_duty_car_cannot_take_a_call_a_resting_car_takes_it():
    # B rests from the tally of 8. A, the duty car, goes out of service at 9 (IDLE, no riders). At 10, during the
    # night, A cannot take bbb's call, so B can: it gets the call, stops resting (its ticks of rest are the tallies
    # 8 and 9) and departs. The night ends at the tally of 10. A, out of service, keeps the run going until it comes
    # back at 14.
    spec = spec_of(starts=(0, 5, 0), features={"service": {"mode": "NOW"}, **night()})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        SERVICE at=9 car=A ticks=5
        CALL at=10 name=bbb from=4 to=6
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 OPEN A 1 NONE", "2 ALIGHT aaa A", "2 CLOSE A 1",
        "8 NIGHT B",
        "9 SERVICE A", "9 OUT A 1",
        "10 CALL bbb 4 UP", "10 ASSIGN 4 UP B", "10 DEPART B 5 DOWN", "10 DAY",
        "11 OPEN B 4 UP", "11 BOARD bbb B", "11 CLOSE B 4", "11 DEPART B 4 UP",
        "13 OPEN B 6 NONE", "13 ALIGHT bbb B", "13 CLOSE B 6",
        "14 BACK A",
        "END 15", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 13 1 2", "CAR A 1 1 2 5 0", "CAR B 6 3 2 0 2",
    ]


def test_a_resting_car_does_not_park():
    # Parking SPREAD with 8 floors: A parks at 0, B at 4. B delivers aaa at the lobby at 8 and is idle there when
    # the night begins in that tally; it rests. Its parking count is 2 at the tally of 9, but it does not park while
    # resting. The night ends at the tally of 11 (bbb's CALL, assigned to A, the duty car); the cars park before the
    # night ends in a tally step, so B parks at the tally of 12 and the run goes on until it reaches 4.
    spec = spec_of(starts=(0, 7, 0), features={"parking": {"after": 2, "floors": "SPREAD", "arrive": "HALT"},
                                               **night()})
    out = run(spec, """
        CALL at=0 name=aaa from=7 to=0
        CALL at=11 name=bbb from=1 to=2
    """)
    assert out == [
        "0 CALL aaa 7 DOWN", "0 ASSIGN 7 DOWN B", "0 OPEN B 7 DOWN",
        "1 BOARD aaa B", "1 CLOSE B 7", "1 DEPART B 7 DOWN",
        "8 OPEN B 0 NONE", "8 ALIGHT aaa B", "8 CLOSE B 0", "8 NIGHT B",
        "11 CALL bbb 1 UP", "11 ASSIGN 1 UP A", "11 DEPART A 0 UP", "11 DAY",
        "12 OPEN A 1 UP", "12 BOARD bbb A", "12 CLOSE A 1", "12 DEPART A 1 UP", "12 PARK B 4",
        "13 OPEN A 2 NONE", "13 ALIGHT bbb A", "13 CLOSE A 2", "13 DEPART B 0 UP",
        "14 PARK A 0",
        "15 DEPART A 2 DOWN",
        "17 HALT A 0", "17 HALT B 4",
        "END 18", "PASSENGER aaa DONE 8 1 7", "PASSENGER bbb DONE 13 1 1", "CAR A 0 4 2 1 0", "CAR B 4 11 2 1 3",
    ]


def test_a_resting_car_is_not_sent_to_the_lobby():
    # B rests from the tally of 8. The CALLs at 10 put three passengers at the lobby: the call goes to A, the duty
    # car; at the tally of 10 the group enters up-peak before the night ends, and B, still resting, is not sent.
    # A takes two of them at 11 (capacity 2), so up-peak lasts, and B, no longer resting, is sent to the lobby at
    # the tally of 11; it opens there at 17 and takes ddd. A new night begins at the tally of 18 (18 - 10 >= 8), and
    # B rests again once it is idle at 3.
    spec = spec_of(starts=(0, 5, 0), capacity=2, features={"uppeak": {"on": 2, "mode": "OPEN", "hold": 1},
                                                           **night()})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=10 name=bbb from=0 to=6
        CALL at=10 name=ccc from=0 to=7
        CALL at=10 name=ddd from=0 to=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 OPEN A 1 NONE", "2 ALIGHT aaa A", "2 CLOSE A 1",
        "8 NIGHT B",
        "10 CALL bbb 0 UP", "10 CALL ccc 0 UP", "10 CALL ddd 0 UP", "10 ASSIGN 0 UP A", "10 DEPART A 1 DOWN",
        "10 PEAK UP", "10 DAY",
        "11 OPEN A 0 UP", "11 BOARD bbb A", "11 BOARD ccc A", "11 CLOSE A 0", "11 DEPART A 0 UP", "11 LOBBY B",
        "12 ASSIGN 0 UP A", "12 DEPART B 5 DOWN",
        "17 OPEN A 6 UP", "17 ALIGHT bbb A", "17 OPEN B 0 NONE", "17 CLOSE A 6", "17 BOARD ddd B",
        "17 CLOSE B 0", "17 DEPART A 6 UP", "17 DEPART B 0 UP", "17 PEAK OFF",
        "18 OPEN A 7 NONE", "18 ALIGHT ccc A", "18 CLOSE A 7",
        "20 OPEN B 3 NONE", "20 ALIGHT ddd B", "20 CLOSE B 3", "20 NIGHT B",
        "END 21", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 17 1 6", "PASSENGER ccc DONE 18 1 7",
        "PASSENGER ddd DONE 20 7 3", "CAR A 7 9 5 0", "CAR B 3 8 2 3", "PEAKS 1 7",
    ]


def test_nightmode_smoke_and_witnesses():
    smoke(["nightmode", "uppeak", "sleep", "parking", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("nightmode", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("The duty car of a night is", 0) >= 5, found
    assert found.get("A night", 0) >= 5, found
