"""Closed floors on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_reroute_to_the_nearest_floor_and_shut_out():
    # aaa rides A up toward 5 when 5 closes at 2; at the end of that commands step it is rerouted to the nearest
    # open floor, 4 or 6, the lower one: 4. The lobby cannot be closed. ccc begins to wait at the closed floor 5 at
    # 3 and leaves at once. A passes 3 at 4 (its call 3 DOWN is in the opposite direction and it has work beyond),
    # lets aaa out at 4 with DOWN, then serves bbb.
    spec = spec_of(starts=(0, 7, 0), features={"floorclose": {"waiting": "LEAVE", "riders": "NEAREST"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        CALL at=0 name=bbb from=3 to=0
        CLOSEFLOOR at=2 floor=5
        CLOSEFLOOR at=2 floor=0
        CALL at=3 name=ccc from=5 to=1
        OPENFLOOR at=3 floor=4
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 3 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 3 DOWN A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CLOSEFLOOR 5", "2 CLOSEFLOOR_FAILED 0", "2 REROUTE aaa 4",
        "3 CALL ccc 5 DOWN", "3 SHUT_OUT ccc 5", "3 OPENFLOOR_FAILED 4",
        "5 OPEN A 4 DOWN", "5 ALIGHT aaa A", "5 CLOSE A 4", "5 DEPART A 4 DOWN",
        "6 OPEN A 3 DOWN", "6 BOARD bbb A", "6 CLOSE A 3", "6 DEPART A 3 DOWN",
        "9 OPEN A 0 NONE", "9 ALIGHT bbb A", "9 CLOSE A 0",
        "END 10", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 9 6 3", "PASSENGER ccc LEFT 3 0 0",
        "CAR A 0 8 4", "CAR B 7 0 0", "CLOSED 1 1 1",
    ]


def test_waiting_passengers_keep_waiting_without_a_call():
    # With KEEP, aaa keeps waiting at 4 when it closes at 1, but no longer counts: 4 DOWN goes off and loses B,
    # which halts at 5. When 4 opens again at 4, the call is on again and goes to B.
    spec = spec_of(starts=(0, 7, 0), features={"floorclose": {"waiting": "KEEP", "riders": "LOBBY"}})
    out = run(spec, """
        CALL at=0 name=aaa from=4 to=0
        CLOSEFLOOR at=1 floor=4
        OPENFLOOR at=4 floor=4
    """)
    assert out == [
        "0 CALL aaa 4 DOWN", "0 ASSIGN 4 DOWN B", "0 DEPART B 7 DOWN",
        "1 CLOSEFLOOR 4",
        "2 HALT B 5",
        "4 OPENFLOOR 4", "4 ASSIGN 4 DOWN B", "4 DEPART B 5 DOWN",
        "5 OPEN B 4 DOWN", "5 BOARD aaa B", "5 CLOSE B 4", "5 DEPART B 4 DOWN",
        "9 OPEN B 0 NONE", "9 ALIGHT aaa B", "9 CLOSE B 0",
        "END 10", "PASSENGER aaa DONE 9 5 4", "CAR A 0 0 0", "CAR B 0 7 2", "CLOSED 1 0 0",
    ]


def test_cars_pass_a_closed_floor_and_riders_go_to_the_lobby():
    # bbb, bound for 3, is rerouted to the lobby (LOBBY) when 3 closes at 2. A passes 3 on its way up and down.
    spec = spec_of(starts=(0, 7, 0), features={"floorclose": {"waiting": "LEAVE", "riders": "LOBBY"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=6
        CALL at=0 name=bbb from=0 to=3
        CLOSEFLOOR at=2 floor=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CLOSEFLOOR 3", "2 REROUTE bbb 0",
        "7 OPEN A 6 DOWN", "7 ALIGHT aaa A", "7 CLOSE A 6", "7 DEPART A 6 DOWN",
        "13 OPEN A 0 NONE", "13 ALIGHT bbb A", "13 CLOSE A 0",
        "END 14", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 13 1 12", "CAR A 0 12 3", "CAR B 7 0 0",
        "CLOSED 1 0 1",
    ]


def test_smoke():
    smoke(["floorclose"])
    smoke(["floorclose", "redirect", "errands", "service", "fire", "earthquake", "lockout", "parking", "inspection"],
          n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("floorclose")
    assert found.get("add", 0) >= 8, found
    for key, n in found.items():
        assert n >= 3, (key, found)
    assert len(found) == 3, found
