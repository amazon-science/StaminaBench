"""Bypass on hand-derived workloads: KEEP and DROP, the loaded cars that take no call, the meeting with Reassign,
smoke and witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    CALL at=0 name=aaa from=0 to=6
    CALL at=0 name=bbb from=0 to=6
    CALL at=1 name=ccc from=3 to=5
"""


def bypass(load, calls):
    return {"bypass": {"load": load, "calls": calls}}


def test_full_car_keeps_the_call_it_bypasses():
    # Capacity 2, FULL. ccc's call (3, UP) goes to A at tick 1, in the assignment step before the doors step, while
    # A has no rider yet; then aaa and bbb fill A. At tick 4 A reaches 3, its call of 3 in its direction is a reason
    # that is a hall call, no rider goes to 3 and A is loaded: BYPASS, and with KEEP the call stays A's. A goes on to
    # 6, opens there with DOWN (its call at 3 is below), and stops at 3 at tick 10 for its call in the opposite
    # direction, with no work below, now that it is empty.
    spec = spec_of(capacity=2, starts=(0, 7, 0), features=bypass("FULL", "KEEP"))
    assert run(spec, WORKLOAD) == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL ccc 3 UP", "1 ASSIGN 3 UP A", "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "4 BYPASS A 3",
        "7 OPEN A 6 DOWN", "7 ALIGHT aaa A", "7 ALIGHT bbb A", "7 CLOSE A 6", "7 DEPART A 6 DOWN",
        "10 OPEN A 3 UP", "10 BOARD ccc A", "10 CLOSE A 3", "10 DEPART A 3 UP",
        "12 OPEN A 5 NONE", "12 ALIGHT ccc A", "12 CLOSE A 5",
        "END 13", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 7 1 6", "PASSENGER ccc DONE 12 9 2",
        "CAR A 5 11 4 1", "CAR B 7 0 0 0",
    ]


def test_nearly_full_car_drops_the_call_and_cannot_take_it_back():
    # Capacity 3, NEARLY: A with 2 riders is loaded. At tick 4 it bypasses 3 and with DROP the call loses A at once.
    # In the assignment step of tick 4, NEAREST would pick A (at 3), but a loaded car cannot take a hall call: B gets
    # it, departs down from 7 and opens at 3 at tick 8.
    spec = spec_of(capacity=3, starts=(0, 7, 0), features=bypass("NEARLY", "DROP"))
    assert run(spec, WORKLOAD) == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL ccc 3 UP", "1 ASSIGN 3 UP A", "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "4 BYPASS A 3", "4 ASSIGN 3 UP B", "4 DEPART B 7 DOWN",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 ALIGHT bbb A", "7 CLOSE A 6",
        "8 OPEN B 3 UP", "8 BOARD ccc B", "8 CLOSE B 3", "8 DEPART B 3 UP",
        "10 OPEN B 5 NONE", "10 ALIGHT ccc B", "10 CLOSE B 5",
        "END 11", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 7 1 6", "PASSENGER ccc DONE 10 7 2",
        "CAR A 6 6 2 1", "CAR B 5 6 2 0",
    ]


def test_full_threshold_does_not_bypass_with_room():
    # Capacity 3, FULL: A with 2 riders has room and is not loaded, so it stops at 3 for ccc.
    out = run(spec_of(capacity=3, starts=(0, 7, 0), features=bypass("FULL", "DROP")), WORKLOAD)
    assert "BYPASS" not in " ".join(out) and "4 OPEN A 3 UP" in out


def test_bypassed_call_is_then_reassigned():
    # FULL and KEEP with Reassign AWAY: after the BYPASS at tick 4, A goes on and moves away from 3, its floor. In the
    # assignment step of the same tick the call has a better car, B, idle and not loaded: REASSIGN. B opens at 3 at
    # tick 8; A opens at 6 with NONE, as it has no call left.
    spec = spec_of(capacity=2, starts=(0, 7, 0),
                   features={"reassign": {"mode": "AWAY", "gap": 3}, **bypass("FULL", "KEEP")})
    assert run(spec, WORKLOAD) == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL ccc 3 UP", "1 ASSIGN 3 UP A", "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "4 BYPASS A 3", "4 REASSIGN 3 UP A B", "4 ASSIGN 3 UP B", "4 DEPART B 7 DOWN",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 ALIGHT bbb A", "7 CLOSE A 6",
        "8 OPEN B 3 UP", "8 BOARD ccc B", "8 CLOSE B 3", "8 DEPART B 3 UP",
        "10 OPEN B 5 NONE", "10 ALIGHT ccc B", "10 CLOSE B 5",
        "END 11", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 7 1 6", "PASSENGER ccc DONE 10 7 2",
        "CAR A 6 6 2 1 1", "CAR B 5 6 2 0 0",
    ]


def test_stop_any_reason_is_bypassed_too():
    # stop_any, capacity 3, NEARLY. ccc calls at tick 2, when A already has 2 riders and is loaded: A cannot take the
    # call, so B gets it although A (at 1) is nearer. At tick 4 A reaches 3 with room for one more and work beyond,
    # so the stop_any reason holds for B's call; A is loaded and bypasses 3 instead.
    spec = spec_of(capacity=3, starts=(0, 7, 0), stop_any=True, features=bypass("NEARLY", "KEEP"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=6
        CALL at=0 name=bbb from=0 to=6
        CALL at=2 name=ccc from=3 to=5
    """)
    assert out[out.index("2 CALL ccc 3 UP"):out.index("4 BYPASS A 3") + 1] == [
        "2 CALL ccc 3 UP", "2 ASSIGN 3 UP B", "2 DEPART B 7 DOWN", "4 BYPASS A 3"]


def test_bypass_smoke_and_witnesses():
    smoke(["bypass"], n_specs=10, n_workloads=10)
    smoke(["bypass", "reassign", "callage", "patience", "service", "weights"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("bypass", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 12, found
