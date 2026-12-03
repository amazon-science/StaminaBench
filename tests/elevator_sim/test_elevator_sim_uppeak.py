"""Up-peak on hand-derived workloads (expected lines derived from the texts of the Up-peak section)."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

LOBBY_CROWD = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=4
    CALL at=0 name=ccc from=0 to=5
"""
# Common to both modes: A opens at the lobby for the call (0, UP) in the departure step of 0, before the tally in
# which the group enters up-peak (3 wait at the lobby), so its open ticks are the usual 1. In the same tally B, idle
# at 5 with no stops, is sent to the lobby. Capacity 2: ccc stays, and the call loses A when A closes at 1; it gets
# A again at 2 (floor 1 against B's floor 4). B keeps being sent: the call went to A.
HEAD = [
    "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP", "0 PEAK UP",
    "0 LOBBY B",
    "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP", "1 DEPART B 5 DOWN",
    "2 ASSIGN 0 UP A",
    "4 OPEN A 3 UP", "4 ALIGHT aaa A", "4 CLOSE A 3", "4 DEPART A 3 UP",
    "5 OPEN A 4 DOWN", "5 ALIGHT bbb A", "5 CLOSE A 4", "5 DEPART A 4 DOWN",
]


def uppeak(on=2, mode="OPEN", hold=1):
    return {"uppeak": {"on": on, "mode": mode, "hold": hold}}


def test_open_a_car_sent_to_the_lobby_opens_there():
    # OPEN: B reaches the lobby at 6, is no longer sent and opens with NONE; it takes the direction of ccc, who
    # boards it, so the call goes off and A loses it. The lobby is empty at the tally of 6: PEAK OFF. A, moving
    # down with no stop, halts at the next floor, 2. Up-peak was counted in the tallies 0 to 5.
    spec = spec_of(starts=(0, 5, 0), capacity=2, features=uppeak())
    assert run(spec, LOBBY_CROWD) == HEAD + [
        "6 OPEN B 0 NONE", "6 BOARD ccc B", "6 CLOSE B 0", "6 DEPART B 0 UP", "6 PEAK OFF",
        "7 HALT A 2",
        "11 OPEN B 5 NONE", "11 ALIGHT ccc B", "11 CLOSE B 5",
        "END 12", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 5 1 4", "PASSENGER ccc DONE 11 6 5",
        "CAR A 2 6 3", "CAR B 5 10 2", "PEAKS 1 6",
    ]


def test_hold_a_car_sent_to_the_lobby_halts_and_lobby_openings_last_longer():
    # HOLD: B halts at the lobby at 6 and stays idle there (the call is A's). A comes back for ccc and opens at the
    # lobby at 9 during up-peak, with 1 + 1 open ticks: ccc boards at 9, the group leaves up-peak at the tally of
    # 9, and A closes at 10. Up-peak was counted in the tallies 0 to 8.
    spec = spec_of(starts=(0, 5, 0), capacity=2, features=uppeak(mode="HOLD", hold=1))
    assert run(spec, LOBBY_CROWD) == HEAD + [
        "6 HALT B 0",
        "9 OPEN A 0 UP", "9 BOARD ccc A", "9 PEAK OFF",
        "10 CLOSE A 0", "10 DEPART A 0 UP",
        "15 OPEN A 5 NONE", "15 ALIGHT ccc A", "15 CLOSE A 5",
        "END 16", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 5 1 4", "PASSENGER ccc DONE 15 9 6",
        "CAR A 5 13 5", "CAR B 0 5 0", "PEAKS 1 9",
    ]


def test_a_sleeping_car_sent_to_the_lobby_wakes():
    # Both cars sleep by tick 4. At 5 the lobby call goes to A (ANY, nearest), which begins to wake; at the tally
    # of 5 the group enters up-peak and B, sleeping with no stop, is sent to the lobby. B begins to wake at 6 and
    # wakes and departs at 7, before the tally of 7 in which the lobby is empty: PEAK OFF ends its sending, and B,
    # moving with no stop, halts at 4 at 8. It falls asleep again at the tally of 10.
    spec = spec_of(starts=(0, 5, 0), features={"sleep": {"after": 3, "wake": 1, "calls": "ANY"}, **uppeak()})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=5 name=bbb from=0 to=3
        CALL at=5 name=ccc from=0 to=4
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 OPEN A 1 NONE", "2 ALIGHT aaa A", "2 CLOSE A 1", "2 SLEEP B",
        "4 SLEEP A",
        "5 CALL bbb 0 UP", "5 CALL ccc 0 UP", "5 ASSIGN 0 UP A", "5 PEAK UP", "5 LOBBY B",
        "6 WAKE A", "6 DEPART A 1 DOWN",
        "7 OPEN A 0 UP", "7 BOARD bbb A", "7 BOARD ccc A", "7 CLOSE A 0", "7 DEPART A 0 UP", "7 WAKE B",
        "7 DEPART B 5 DOWN", "7 PEAK OFF",
        "8 HALT B 4",
        "10 OPEN A 3 UP", "10 ALIGHT bbb A", "10 CLOSE A 3", "10 DEPART A 3 UP", "10 SLEEP B",
        "11 OPEN A 4 NONE", "11 ALIGHT ccc A", "11 CLOSE A 4",
        "END 12", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 10 2 3", "PASSENGER ccc DONE 11 2 4",
        "CAR A 4 6 5 2", "CAR B 4 1 0 7", "PEAKS 1 2",
    ]


def test_uppeak_smoke_and_witnesses():
    smoke(["uppeak", "parking", "sleep", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("uppeak", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("In up-peak, a car sent to the lobby", 0) >= 5, found
    assert found.get("The group", 0) >= 5, found
