"""Reassign on hand-derived workloads: the three modes, the better cars, the ROUND turn, smoke and witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def reassign(mode, gap=3):
    return {"reassign": {"mode": mode, "gap": gap}}


def test_away_takes_a_passed_call_for_an_idle_car():
    # A carries aaa from 0 to 6. bbb's call (3, DOWN) goes to A at tick 2 (A at 1, distance 2; B at 7, distance 4).
    # At tick 4 A reaches 3 and goes on: the call is in the opposite direction and A has work beyond 3. A now moves
    # away from 3 (3 is its floor), so in the assignment step of tick 4 the better cars are those that do not move
    # away from 3: B, idle. NEAREST among [B] gives B: REASSIGN, then ASSIGN. B departs down at 4 and opens at 3 at
    # tick 8 with DOWN, the direction of its call; A opens at 6 at tick 7 with NONE.
    spec = spec_of(starts=(0, 7, 0), features=reassign("AWAY"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=6
        CALL at=2 name=bbb from=3 to=1
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL bbb 3 DOWN", "2 ASSIGN 3 DOWN A",
        "4 REASSIGN 3 DOWN A B", "4 ASSIGN 3 DOWN B", "4 DEPART B 7 DOWN",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 CLOSE A 6",
        "8 OPEN B 3 DOWN", "8 BOARD bbb B", "8 CLOSE B 3", "8 DEPART B 3 DOWN",
        "10 OPEN B 1 NONE", "10 ALIGHT bbb B", "10 CLOSE B 1",
        "END 11", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 10 6 2", "CAR A 6 6 2 1", "CAR B 1 6 2 0",
    ]


def test_away_keeps_the_call_while_the_other_car_moves_away_too():
    # A carries aaa up from 0, B carries ccc up from 4. bbb's call (2, DOWN) goes to A at tick 2 (distance 1 against
    # 3). At tick 3 A passes 2 and moves away from it, but B, moving up from 6, moves away from 2 too: no better car,
    # A keeps the call. At tick 4 B opens at 7 for ccc: an open car does not move away, so B is a better car and gets
    # the call. B closes at 4 with NONE and departs down toward 2, its only stop.
    spec = spec_of(starts=(0, 4, 0), features=reassign("AWAY"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=6
        CALL at=0 name=ccc from=4 to=7
        CALL at=2 name=bbb from=2 to=1
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL ccc 4 UP", "0 ASSIGN 0 UP A", "0 ASSIGN 4 UP B", "0 OPEN A 0 UP", "0 OPEN B 4 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 BOARD ccc B", "1 CLOSE B 4", "1 DEPART A 0 UP", "1 DEPART B 4 UP",
        "2 CALL bbb 2 DOWN", "2 ASSIGN 2 DOWN A",
        "4 OPEN B 7 NONE", "4 ALIGHT ccc B", "4 REASSIGN 2 DOWN A B", "4 ASSIGN 2 DOWN B", "4 CLOSE B 7",
        "4 DEPART B 7 DOWN",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 CLOSE A 6",
        "9 OPEN B 2 DOWN", "9 BOARD bbb B", "9 CLOSE B 2", "9 DEPART B 2 DOWN",
        "10 OPEN B 1 NONE", "10 ALIGHT bbb B", "10 CLOSE B 1",
        "END 11", "PASSENGER aaa DONE 7 1 6", "PASSENGER ccc DONE 4 1 3", "PASSENGER bbb DONE 10 7 1",
        "CAR A 6 6 2 1", "CAR B 1 9 4 0",
    ]


def test_far_reassigns_and_moves_the_round_turn():
    # ROUND gives aaa's call (6, UP) to A at 0. At tick 1 A is at 1 (distance 5) and B at 7 (distance 1): B is nearer
    # by 4, at least the gap 3, so the check gives the call to B by ROUND among [B]. That counts as a ROUND
    # assignment, so bbb's call (0, UP), assigned in the same step after the checks, goes to the car after B: A. A,
    # moving with no work, halts at 2 at tick 2, then departs down for its call at 0.
    spec = spec_of(starts=(0, 7, 0), policy="ROUND", features=reassign("FAR", 3))
    out = run(spec, """
        CALL at=0 name=aaa from=6 to=7
        CALL at=1 name=bbb from=0 to=2
    """)
    assert out == [
        "0 CALL aaa 6 UP", "0 ASSIGN 6 UP A", "0 DEPART A 0 UP",
        "1 CALL bbb 0 UP", "1 REASSIGN 6 UP A B", "1 ASSIGN 6 UP B", "1 ASSIGN 0 UP A", "1 DEPART B 7 DOWN",
        "2 HALT A 2", "2 OPEN B 6 UP", "2 BOARD aaa B", "2 CLOSE B 6", "2 DEPART A 2 DOWN", "2 DEPART B 6 UP",
        "3 OPEN B 7 NONE", "3 ALIGHT aaa B", "3 CLOSE B 7",
        "4 OPEN A 0 UP", "4 BOARD bbb A", "4 CLOSE A 0", "4 DEPART A 0 UP",
        "6 OPEN A 2 NONE", "6 ALIGHT bbb A", "6 CLOSE A 2",
        "END 7", "PASSENGER aaa DONE 3 2 1", "PASSENGER bbb DONE 6 3 2", "CAR A 2 6 2 1", "CAR B 7 2 2 0",
    ]


def test_far_needs_the_whole_gap():
    # The same workload with the gap 4: B is nearer by 4 at tick 1, enough; with the gap 5 it is not, so A keeps the
    # call and goes up to 6 itself.
    assert "1 REASSIGN 6 UP A B" in run(spec_of(starts=(0, 7, 0), policy="ROUND", features=reassign("FAR", 4)),
                                        "CALL at=0 name=aaa from=6 to=7")
    out = run(spec_of(starts=(0, 7, 0), policy="ROUND", features=reassign("FAR", 5)), "CALL at=0 name=aaa from=6 to=7")
    assert "REASSIGN" not in " ".join(out) and "6 OPEN A 6 UP" in out


def test_full_gives_the_left_behind_call_to_a_car_with_room():
    # Capacity 2 and keep: aaa and bbb fill A at tick 1, ccc stays and (0, UP) stays A's call. At tick 2 A has 2
    # riders, so the better cars are those with fewer than 2 riders: B, which gets the call and opens at once at its
    # floor in the departure step.
    spec = spec_of(capacity=2, keep=True, features=reassign("FULL"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        CALL at=0 name=bbb from=0 to=5
        CALL at=0 name=ccc from=0 to=5
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 REASSIGN 0 UP A B", "2 ASSIGN 0 UP B", "2 OPEN B 0 UP",
        "3 BOARD ccc B", "3 CLOSE B 0", "3 DEPART B 0 UP",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 ALIGHT bbb A", "6 CLOSE A 5",
        "8 OPEN B 5 NONE", "8 ALIGHT ccc B", "8 CLOSE B 5",
        "END 9", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 6 1 5", "PASSENGER ccc DONE 8 3 5",
        "CAR A 5 5 2 1", "CAR B 5 5 2 0",
    ]


def test_full_skips_a_car_going_out_of_service():
    # As above, but B goes out of service at tick 2 (command step, before the assignment): it cannot take the call,
    # so A has no better car and keeps it; A comes back for ccc after delivering its riders.
    spec = spec_of(capacity=2, keep=True, features={**reassign("FULL"), "service": {"mode": "EMPTY"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        CALL at=0 name=bbb from=0 to=5
        CALL at=0 name=ccc from=0 to=5
        SERVICE at=2 car=B ticks=20
    """)
    assert "REASSIGN" not in " ".join(out)
    assert "2 OUT B 0" in out and "CAR A 5 15 4 0 0" in out


def test_reassign_smoke_and_witnesses():
    smoke(["reassign"], n_specs=10, n_workloads=10)
    smoke(["reassign", "patience", "service", "weights"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("reassign", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 10, found
