"""Cancel on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def cancel(riders, **more):
    return dict({"cancel": {"riders": riders}}, **more)


def test_waiting_passenger_cancelled_and_failed_commands():
    # A comes down from 7 for aaa. At tick 2, aaa is cancelled at once: the call (0, UP) goes off and A, which reached
    # 5, loses it; at tick 3 A reaches 4 with no work and halts. The second CANCEL of aaa fails (terminated), so does
    # the CANCEL of zzz (no such passenger). Wait 2 (ticks 0 and 1).
    spec = spec_of(starts=(7, 7, 7), features=cancel("NEXT"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CANCEL at=2 name=aaa
        CANCEL at=3 name=aaa
        CANCEL at=3 name=zzz
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "2 CANCELLED aaa",
        "3 HALT A 4", "3 CANCEL_FAILED aaa", "3 CANCEL_FAILED zzz",
        "END 4", "PASSENGER aaa LEFT 2 2 0", "CAR A 4 3 0", "CAR B 7 0 0", "CANCELS 1 2",
    ]


RIDE = """
    CALL at=0 name=aaa from=0 to=5
    CALL at=0 name=bbb from=0 to=3
    CANCEL at=2 name=aaa
    CANCEL at=3 name=aaa
"""


def test_pending_cancel_alights_at_the_next_opening():
    # aaa and bbb board A at 1. At 2, A is moving: aaa's cancel becomes pending, with no event; the CANCEL at 3 fails
    # (pending). A opens at 3 for bbb with UP (aaa's destination 5 is still a stop); the riders alight in boarding
    # order: aaa, cancelled right after its ALIGHT, then bbb. A then has no work.
    spec = spec_of(starts=(0, 7, 0), features=cancel("NEXT"))
    assert run(spec, RIDE) == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 CANCEL_FAILED aaa",
        "4 OPEN A 3 UP", "4 ALIGHT aaa A", "4 CANCELLED aaa", "4 ALIGHT bbb A", "4 CLOSE A 3",
        "END 5", "PASSENGER aaa LEFT 4 1 3", "PASSENGER bbb DONE 4 1 3", "CAR A 3 3 2", "CAR B 7 0 0",
        "CANCELS 1 1",
    ]


def test_fail_mode_for_riders():
    # With FAIL, both CANCEL commands fail for the rider aaa, who rides on to 5; A opens at 0, 3 and 5.
    spec = spec_of(starts=(0, 7, 0), features=cancel("FAIL"))
    out = run(spec, RIDE)
    assert "2 CANCEL_FAILED aaa" in out and "3 CANCEL_FAILED aaa" in out
    assert out[-5:] == ["PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 4 1 3", "CAR A 5 5 3", "CAR B 7 0 0",
                        "CANCELS 0 2"]


def test_rider_of_an_open_car_alights_at_once():
    # A opens at 0 at tick 0 with 3 open ticks; aaa boards at 1. At 2 the car is still open: aaa alights at once and is
    # cancelled. A closes at 3 with no work. Wait 1, ride 1.
    spec = spec_of(starts=(0, 7, 0), dwell=3, features=cancel("NEXT"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=4
        CANCEL at=2 name=aaa
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A",
        "2 ALIGHT aaa A", "2 CANCELLED aaa",
        "3 CLOSE A 0",
        "END 4", "PASSENGER aaa LEFT 2 1 1", "CAR A 0 0 1", "CAR B 7 0 0", "CANCELS 1 0",
    ]


def test_pending_cancel_dropped_at_the_destination():
    # aaa's cancel is pending from tick 2, but the next opening of A is at its destination, 2: it alights there and
    # enters DONE; no CANCELLED is written.
    spec = spec_of(starts=(0, 7, 0), features=cancel("NEXT"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        CANCEL at=2 name=aaa
    """)
    assert out[6:] == ["3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CLOSE A 2", "END 4", "PASSENGER aaa DONE 3 1 2",
                       "CAR A 2 2 2", "CAR B 7 0 0", "CANCELS 0 0"]


def test_cancel_while_away_on_an_errand():
    # aaa goes on its errand at 5 at tick 4 (see the errands tests); at tick 5 it is cancelled while AWAY and never
    # comes back. trips 1 (it entered AWAY once).
    spec = spec_of(starts=(2, 7, 0), features=cancel("FAIL", errands={"back": "ORIGIN"}))
    out = run(spec, """
        CALL at=0 name=aaa from=2 to=5 stay=3
        CANCEL at=5 name=aaa
    """)
    assert out[-8:] == ["4 ERRAND aaa 5 2", "4 CLOSE A 5", "5 CANCELLED aaa", "END 6", "PASSENGER aaa LEFT 5 1 3 1",
                        "CAR A 5 3 2", "CAR B 7 0 0", "CANCELS 1 0"]


def test_pending_cancel_meets_a_car_going_out_of_service():
    # aaa's cancel becomes pending at 2, then SERVICE (mode NOW) makes A stop at the next floor, 2, at tick 3, where
    # all riders alight: aaa is cancelled right after its ALIGHT and does not wait at 2. A goes out at its CLOSE and
    # comes back at 3 + 3 = 6; the run ends at 7.
    spec = spec_of(starts=(0, 7, 0), features=cancel("NEXT", service={"mode": "NOW"}))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        CANCEL at=2 name=aaa
        SERVICE at=2 car=A ticks=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 SERVICE A",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CANCELLED aaa", "3 CLOSE A 2", "3 OUT A 2",
        "6 BACK A",
        "END 7", "PASSENGER aaa LEFT 3 1 2", "CAR A 2 2 2 3", "CAR B 7 0 0 0", "CANCELS 1 0",
    ]


def test_cancel_smoke_and_witnesses():
    smoke(["cancel", "errands", "stairs", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("cancel", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("A CANCEL command for a rider", 0) >= 3, found
