"""Lockout on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def _three_calls(check):
    spec = spec_of(starts=(0, 7, 0), features={"lockout": {"floors": "TOP", "check": check}})
    return run(spec, """
        CALL at=0 name=aaa from=0 to=7
        CALL at=0 name=bbb from=7 to=0 badge=1
        CALL at=0 name=ccc from=7 to=2
    """)


def test_trips_without_a_badge_are_refused_right_after_their_call():
    # The secured floor is 7. With BOTH, aaa (to 7) and ccc (from 7) have no badge and are refused right after their
    # CALL events; bbb has a badge and rides B down to the lobby.
    assert _three_calls("BOTH") == [
        "0 CALL aaa 0 UP", "0 DENIED aaa", "0 CALL bbb 7 DOWN", "0 CALL ccc 7 DOWN", "0 DENIED ccc",
        "0 ASSIGN 7 DOWN B", "0 OPEN B 7 DOWN",
        "1 BOARD bbb B", "1 CLOSE B 7", "1 DEPART B 7 DOWN",
        "8 OPEN B 0 NONE", "8 ALIGHT bbb B", "8 CLOSE B 0",
        "END 9", "PASSENGER aaa LEFT 0 0 0", "PASSENGER bbb DONE 8 1 7", "PASSENGER ccc LEFT 0 0 0",
        "CAR A 0 0 0", "CAR B 0 7 2", "DENIALS 2",
    ]


def test_check_to_lets_trips_from_a_secured_floor_go():
    # With TO, only aaa is refused: ccc boards B together with bbb at 7 and alights at 2.
    out = _three_calls("TO")
    assert out[:6] == ["0 CALL aaa 0 UP", "0 DENIED aaa", "0 CALL bbb 7 DOWN", "0 CALL ccc 7 DOWN",
                       "0 ASSIGN 7 DOWN B", "0 OPEN B 7 DOWN"]
    assert "1 BOARD ccc B" in out and "6 ALIGHT ccc B" in out and out[-1] == "DENIALS 1"


def test_goto_to_a_secured_floor_refuses_the_passenger():
    # Secured floors 6 and 7 (TOP2). The GOTO at 1 would send aaa, who waits at 0 without a badge, to 6: aaa is
    # refused first, its call goes off and loses A, and the GOTO fails as aaa has terminated.
    spec = spec_of(starts=(0, 7, 0), features={"lockout": {"floors": "TOP2", "check": "TO"},
                                               "redirect": {"same": "KEEP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=0 name=bbb from=7 to=1
        GOTO at=1 name=aaa to=6
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 7 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 7 DOWN B", "0 OPEN A 0 UP",
        "0 OPEN B 7 DOWN",
        "1 DENIED aaa", "1 GOTO_FAILED aaa", "1 CLOSE A 0", "1 BOARD bbb B", "1 CLOSE B 7", "1 DEPART B 7 DOWN",
        "7 OPEN B 1 NONE", "7 ALIGHT bbb B", "7 CLOSE B 1",
        "END 8", "PASSENGER aaa LEFT 1 1 0 0", "PASSENGER bbb DONE 7 1 6 0", "CAR A 0 0 1", "CAR B 1 6 2",
        "DENIALS 1",
    ]


def test_errand_back_to_a_secured_floor_is_refused():
    # With TO, aaa may leave the secured floor 7 without a badge. Its errand at 5 sends it back to 7, the floor of its
    # CALL command: when it comes back at 3 + 2 = 5, it is refused right after its CALL event.
    spec = spec_of(starts=(7, 0, 0), features={"lockout": {"floors": "TOP", "check": "TO"},
                                               "errands": {"back": "ORIGIN"}})
    out = run(spec, "CALL at=0 name=aaa from=7 to=5 stay=2")
    assert out == [
        "0 CALL aaa 7 DOWN", "0 ASSIGN 7 DOWN A", "0 OPEN A 7 DOWN",
        "1 BOARD aaa A", "1 CLOSE A 7", "1 DEPART A 7 DOWN",
        "3 OPEN A 5 NONE", "3 ALIGHT aaa A", "3 ERRAND aaa 5 7", "3 CLOSE A 5",
        "5 CALL aaa 5 UP", "5 DENIED aaa",
        "END 6", "PASSENGER aaa LEFT 5 1 2 1", "CAR A 5 2 2", "CAR B 0 0 0", "DENIALS 1",
    ]


def test_smoke():
    smoke(["lockout"])
    smoke(["lockout", "redirect", "errands", "fire", "balk", "floorclose", "stairs"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("lockout")
    assert found.get("add", 0) >= 8, found
    for key, n in found.items():
        assert n >= 3, (key, found)
    assert len(found) >= 3, found
