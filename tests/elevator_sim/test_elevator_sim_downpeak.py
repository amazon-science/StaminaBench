"""Down-peak on hand-derived workloads (expected lines derived from the texts of the Down-peak section)."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def downpeak(on=2, floor="TOP", arrive="HALT"):
    return {"downpeak": {"on": on, "floor": floor, "arrive": arrive}}


WORKLOAD = """
    CALL at=0 name=aaa from=5 to=0
    CALL at=0 name=bbb from=3 to=0
"""


def test_top_floor_halt_and_the_end_of_down_peak():
    # Both down calls go to A (equally near, car order), so 2 down calls are on at the tally of 0: DOWNPEAK ON, and
    # B, idle at 0 with no stops, is sent to the top floor 7. A takes aaa at 5 (its call in the opposite direction,
    # no work beyond) and bbb at 3; the down call of 3 goes off at tick 7, so no down call is on at the tally of 7:
    # DOWNPEAK OFF, and B is no longer sent. B, moving with no stop, halts at the next floor it reaches, 7, at 8.
    # The group counted 7 ticks of down-peak (tallies 0 to 6) and wrote one UPPER event.
    out = run(spec_of(features=downpeak()), WORKLOAD)
    assert out == [
        "0 CALL aaa 5 DOWN", "0 CALL bbb 3 DOWN", "0 ASSIGN 5 DOWN A", "0 ASSIGN 3 DOWN A", "0 DEPART A 0 UP",
        "0 DOWNPEAK ON", "0 UPPER B 7",
        "1 DEPART B 0 UP",
        "5 OPEN A 5 DOWN", "5 BOARD aaa A", "5 CLOSE A 5", "5 DEPART A 5 DOWN",
        "7 OPEN A 3 DOWN", "7 BOARD bbb A", "7 CLOSE A 3", "7 DEPART A 3 DOWN", "7 DOWNPEAK OFF",
        "8 HALT B 7",
        "10 OPEN A 0 NONE", "10 ALIGHT aaa A", "10 ALIGHT bbb A", "10 CLOSE A 0",
        "END 11", "PASSENGER aaa DONE 10 5 5", "PASSENGER bbb DONE 10 7 3", "CAR A 0 10 3", "CAR B 7 7 0",
        "DOWNPEAKS 1 7 1",
    ]


def test_the_express_car_goes_to_the_highest_floor_it_serves():
    # The express car B serves the lobby and the even floors, so it cannot take the calls of 5 and 3, and its
    # down-peak floor is 6, the highest floor it serves. It passes 1, 3 and 5 and reaches 6 at tick 7, where it is
    # no longer sent and halts, as reaching that floor is no reason to stop. A is first in car order in the motion
    # step of 7, so its OPEN comes before B's HALT.
    spec = spec_of(features={**downpeak(), "express": {"car": "LAST", "serves": "EVEN", "low": 2}})
    out = run(spec, WORKLOAD)
    assert out == [
        "0 CALL aaa 5 DOWN", "0 CALL bbb 3 DOWN", "0 ASSIGN 5 DOWN A", "0 ASSIGN 3 DOWN A", "0 DEPART A 0 UP",
        "0 DOWNPEAK ON", "0 UPPER B 6",
        "1 DEPART B 0 UP",
        "5 OPEN A 5 DOWN", "5 BOARD aaa A", "5 CLOSE A 5", "5 DEPART A 5 DOWN",
        "7 OPEN A 3 DOWN", "7 HALT B 6", "7 BOARD bbb A", "7 CLOSE A 3", "7 DEPART A 3 DOWN", "7 DOWNPEAK OFF",
        "10 OPEN A 0 NONE", "10 ALIGHT aaa A", "10 ALIGHT bbb A", "10 CLOSE A 0",
        "END 11", "PASSENGER aaa DONE 10 5 5", "PASSENGER bbb DONE 10 7 3", "CAR A 0 10 3", "CAR B 6 6 0",
        "DOWNPEAKS 1 7 1",
    ]


def test_highest_down_call_and_opening_at_the_floor():
    # Three cars at 0; both calls go to A. At the tally of 0 the highest floor with a down call on is 5: B and C are
    # sent there. A takes aaa at 5 at tick 5, so when B and C reach 5 at 6 they stop and open with NONE (no other
    # stop) and close at once, as nobody waits there. At the tally of 6 the highest down call on is that of 2:
    # both are sent to 2. bbb boards A at 8, no down call is left at the tally of 8 (DOWNPEAK OFF), and B and C halt
    # at the next floor they reach, 3. Down-peak lasted the tallies 0 to 7, 8 ticks, with 4 UPPER events.
    spec = spec_of(cars=3, features=downpeak(floor="HIGHEST", arrive="OPEN"))
    out = run(spec, """
        CALL at=0 name=aaa from=5 to=0
        CALL at=0 name=bbb from=2 to=0
    """)
    assert out == [
        "0 CALL aaa 5 DOWN", "0 CALL bbb 2 DOWN", "0 ASSIGN 5 DOWN A", "0 ASSIGN 2 DOWN A", "0 DEPART A 0 UP",
        "0 DOWNPEAK ON", "0 UPPER B 5", "0 UPPER C 5",
        "1 DEPART B 0 UP", "1 DEPART C 0 UP",
        "5 OPEN A 5 DOWN", "5 BOARD aaa A", "5 CLOSE A 5", "5 DEPART A 5 DOWN",
        "6 OPEN B 5 NONE", "6 OPEN C 5 NONE", "6 CLOSE B 5", "6 CLOSE C 5", "6 UPPER B 2", "6 UPPER C 2",
        "7 DEPART B 5 DOWN", "7 DEPART C 5 DOWN",
        "8 OPEN A 2 DOWN", "8 BOARD bbb A", "8 CLOSE A 2", "8 DEPART A 2 DOWN", "8 DOWNPEAK OFF",
        "9 HALT B 3", "9 HALT C 3",
        "10 OPEN A 0 NONE", "10 ALIGHT aaa A", "10 ALIGHT bbb A", "10 CLOSE A 0",
        "END 11", "PASSENGER aaa DONE 10 5 5", "PASSENGER bbb DONE 10 8 2", "CAR A 0 10 3", "CAR B 3 7 1",
        "CAR C 3 7 1", "DOWNPEAKS 1 8 4",
    ]


def test_up_peak_wins():
    # At the tally of 0 two passengers wait at the lobby (PEAK UP) and two down calls are on (DOWNPEAK ON), but no
    # car is sent for down-peak during up-peak, and up-peak sends no car that is at the lobby, so B stays. At the
    # tally of 1 nobody waits at the lobby: the rules of Up-peak come first and write PEAK OFF, so the group is no
    # longer in up-peak when the rules of Down-peak send B to the top floor in the same step. A serves all the
    # passengers; the last down call goes off at 8 (DOWNPEAK OFF) and B halts at the next floor, 7.
    spec = spec_of(features={"uppeak": {"on": 2, "mode": "OPEN", "hold": 1}, **downpeak()})
    out = run(spec, """
        CALL at=0 name=ppp from=0 to=3
        CALL at=0 name=qqq from=0 to=2
        CALL at=0 name=ddd from=6 to=0
        CALL at=0 name=eee from=5 to=0
    """)
    assert out == [
        "0 CALL ppp 0 UP", "0 CALL qqq 0 UP", "0 CALL ddd 6 DOWN", "0 CALL eee 5 DOWN", "0 ASSIGN 0 UP A",
        "0 ASSIGN 6 DOWN A", "0 ASSIGN 5 DOWN A", "0 OPEN A 0 UP", "0 PEAK UP", "0 DOWNPEAK ON",
        "1 BOARD ppp A", "1 BOARD qqq A", "1 CLOSE A 0", "1 DEPART A 0 UP", "1 PEAK OFF", "1 UPPER B 7",
        "2 DEPART B 0 UP",
        "3 OPEN A 2 UP", "3 ALIGHT qqq A", "3 CLOSE A 2", "3 DEPART A 2 UP",
        "4 OPEN A 3 UP", "4 ALIGHT ppp A", "4 CLOSE A 3", "4 DEPART A 3 UP",
        "7 OPEN A 6 DOWN", "7 BOARD ddd A", "7 CLOSE A 6", "7 DEPART A 6 DOWN",
        "8 OPEN A 5 DOWN", "8 BOARD eee A", "8 CLOSE A 5", "8 DEPART A 5 DOWN", "8 DOWNPEAK OFF",
        "9 HALT B 7",
        "13 OPEN A 0 NONE", "13 ALIGHT ddd A", "13 ALIGHT eee A", "13 CLOSE A 0",
        "END 14", "PASSENGER ppp DONE 4 1 3", "PASSENGER qqq DONE 3 1 2", "PASSENGER ddd DONE 13 7 6",
        "PASSENGER eee DONE 13 8 5", "CAR A 0 12 6", "CAR B 7 7 0", "PEAKS 1 1", "DOWNPEAKS 1 8 1",
    ]


def test_downpeak_smoke_and_witnesses():
    smoke(["downpeak", "uppeak", "parking", "sleep", "nightmode", "express", "service", "patience"], n_specs=8,
          n_workloads=10)
    found = witnessed_changes("downpeak", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("In down-peak, idle cars are", "A car sent for down-peak", "The group"):
        assert found.get(key, 0) >= 3, (key, found)
