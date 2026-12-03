"""Sleep on hand-derived workloads (expected lines derived from the texts of the Sleep section)."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

HEAD = ["0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP", "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 OPEN A 1 NONE", "2 ALIGHT aaa A", "2 CLOSE A 1", "2 SLEEP B"]


def sleep(after=3, wake=2, calls="AVOID"):
    return {"sleep": {"after": after, "wake": wake, "calls": calls}}


def test_sleeping_cars_wake_after_the_wake_ticks():
    # B, idle at 4 with no work, has the sleep count 3 at the tally of 2 and falls asleep; A, idle at 1 from tick
    # 2, falls asleep at the tally of 4. At 6 both sleep, so with AVOID both can take bbb's call, and B is the
    # nearest. B begins to wake in the departure step of 6 (ready tick 8), wakes at 8 and departs in that step. Its
    # ticks asleep are the tallies 2 to 7; A sleeps from the tally of 4 to the end, 8 ticks, and the run ends with
    # A asleep, as a sleeping car is IDLE.
    spec = spec_of(starts=(0, 4, 0), features=sleep())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=6 name=bbb from=3 to=5
    """)
    assert out == HEAD + [
        "4 SLEEP A",
        "6 CALL bbb 3 UP", "6 ASSIGN 3 UP B",
        "8 WAKE B", "8 DEPART B 4 DOWN",
        "9 OPEN B 3 UP", "9 BOARD bbb B", "9 CLOSE B 3", "9 DEPART B 3 UP",
        "11 OPEN B 5 NONE", "11 ALIGHT bbb B", "11 CLOSE B 5",
        "END 12", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 11 3 2", "CAR A 1 1 2 8", "CAR B 5 3 2 6",
    ]


def test_avoid_gives_the_call_to_the_awake_car():
    # At 3, B sleeps and A is awake (its count is 2). With AVOID, A can take bbb's call, so B cannot, although B
    # is nearer: A departs at once.
    spec = spec_of(starts=(0, 4, 0), features=sleep())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=3 name=bbb from=3 to=5
    """)
    assert out == HEAD + [
        "3 CALL bbb 3 UP", "3 ASSIGN 3 UP A", "3 DEPART A 1 UP",
        "5 OPEN A 3 UP", "5 BOARD bbb A", "5 CLOSE A 3", "5 DEPART A 3 UP",
        "7 OPEN A 5 NONE", "7 ALIGHT bbb A", "7 CLOSE A 5",
        "END 8", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 7 2 2", "CAR A 5 5 4 0", "CAR B 4 0 0 6",
    ]


def test_any_gives_the_call_to_the_nearest_sleeping_car():
    # With ANY, the sleeping B is the nearest and takes the call at 3; it begins to wake at 3 (ready tick 5). A
    # falls asleep at the tally of 4, and B wakes and departs at 5.
    spec = spec_of(starts=(0, 4, 0), features=sleep(calls="ANY"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=3 name=bbb from=3 to=5
    """)
    assert out == HEAD + [
        "3 CALL bbb 3 UP", "3 ASSIGN 3 UP B",
        "4 SLEEP A",
        "5 WAKE B", "5 DEPART B 4 DOWN",
        "6 OPEN B 3 UP", "6 BOARD bbb B", "6 CLOSE B 3", "6 DEPART B 3 UP",
        "8 OPEN B 5 NONE", "8 ALIGHT bbb B", "8 CLOSE B 5",
        "END 9", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 8 3 2", "CAR A 1 1 2 5", "CAR B 5 3 2 3",
    ]


def test_a_waking_car_keeps_the_run_going_and_wakes_without_a_stop():
    # B sleeps from 2 and takes bbb's call at 4 (ANY, nearest); it begins to wake (ready tick 6). bbb gives up in
    # the tally of 4, before A falls asleep in the same step, and B loses the call. At the end check of 5 nothing
    # is left but B is waking, so the run goes on; B wakes at 6 with no stop and stays idle.
    spec = spec_of(starts=(0, 4, 0), features={"patience": {"limit": 10, "counts": "ALL"}, **sleep(calls="ANY")})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=4 name=bbb from=4 to=6 patience=1
    """)
    assert out == HEAD + [
        "4 CALL bbb 4 UP", "4 ASSIGN 4 UP B", "4 GIVEUP bbb 4", "4 SLEEP A",
        "6 WAKE B",
        "END 7", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb LEFT 4 1 0", "CAR A 1 1 2 3", "CAR B 4 0 0 4",
        "GAVEUP 1",
    ]


def test_a_sleeping_car_taken_out_of_service_comes_back_awake():
    # B falls asleep at 2 and goes out of service at once at 3 (IDLE, no riders): it is awake from then on, without
    # a WAKE event. It comes back at 5, so at 7 it takes bbb's call at its floor and opens at once, with no waking;
    # A, asleep from 4, is farther.
    spec = spec_of(starts=(0, 4, 0), features={"service": {"mode": "NOW"}, **sleep(wake=1, calls="ANY")})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        SERVICE at=3 car=B ticks=2
        CALL at=7 name=bbb from=4 to=5
    """)
    assert out == HEAD + [
        "3 SERVICE B", "3 OUT B 4",
        "4 SLEEP A",
        "5 BACK B",
        "7 CALL bbb 4 UP", "7 ASSIGN 4 UP B", "7 OPEN B 4 UP",
        "8 BOARD bbb B", "8 CLOSE B 4", "8 DEPART B 4 UP",
        "9 OPEN B 5 NONE", "9 ALIGHT bbb B", "9 CLOSE B 5",
        "END 10", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 9 1 1", "CAR A 1 1 2 0 6", "CAR B 5 1 2 2 1",
    ]


def test_a_sleeping_car_that_parks_wakes_first():
    # Parking after 5 at the lobby, sleep after 3 with 1 wake tick. B falls asleep at the tally of 2 and parks at
    # the tally of 4 (parking count 5); in the same tally A falls asleep. B begins to wake at 5 and wakes and
    # departs at 6; A parks at the tally of 6, wakes and departs at 8. bbb's call at 10 goes to A, awake and
    # nearest; B falls asleep again at the tally of 12, at the lobby, where it does not park.
    spec = spec_of(starts=(0, 4, 0), features={"parking": {"after": 5, "floors": "LOBBY", "arrive": "HALT"},
                                               **sleep(wake=1, calls="ANY")})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=10 name=bbb from=0 to=1
    """)
    assert out == HEAD + [
        "4 PARK B 0", "4 SLEEP A",
        "6 WAKE B", "6 DEPART B 4 DOWN", "6 PARK A 0",
        "8 WAKE A", "8 DEPART A 1 DOWN",
        "9 HALT A 0",
        "10 HALT B 0", "10 CALL bbb 0 UP", "10 ASSIGN 0 UP A", "10 OPEN A 0 UP",
        "11 BOARD bbb A", "11 CLOSE A 0", "11 DEPART A 0 UP",
        "12 OPEN A 1 NONE", "12 ALIGHT bbb A", "12 CLOSE A 1", "12 SLEEP B",
        "END 13", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 12 1 1", "CAR A 1 3 4 1 4", "CAR B 0 4 0 1 5",
    ]


def test_eco_holds_a_sleeping_car_before_the_sleep_rules():
    # Energy GROUP: a DEPART costs 2, a floor 1; the recent energy at tick t is the use of ticks t - 3 to t, budget 3.
    # The ECO rule comes before the rules of Sleep. B falls asleep at the tally of 3 and gets ccc's call (5, UP) at
    # 4: it would depart (direction NONE, a stop other than its floor and no call of its floor), and the recent
    # energy is 6 at 4, 4 at 5, then 5, 4, 4, 5 as A carries bbb, so B writes ECO and does not begin to wake. At 10
    # the energy is 3: B begins to wake (ready tick 12). A departs at 11 for ddd (energy 2 before it, 4 after it),
    # so B, waking before its ready tick, writes ECO at 11; it is held until 16 (energy 4 at 12, 3 at 13 for A, then
    # 5, 6, 5, 4 for B) and wakes at 17, the first departure step in which ECO does not hold it (energy 2).
    spec = spec_of(starts=(0, 4, 0), features={
        "energy": {"start": 2, "budget": 3, "window": 4, "scope": "GROUP", "hold": "ALL"},
        **sleep(after=4, wake=2, calls="ANY")})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=3 name=bbb from=0 to=3
        CALL at=4 name=ccc from=5 to=6
        CALL at=11 name=ddd from=2 to=0
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 OPEN A 1 NONE", "2 ALIGHT aaa A", "2 CLOSE A 1",
        "3 CALL bbb 0 UP", "3 ASSIGN 0 UP A", "3 DEPART A 1 DOWN", "3 SLEEP B",
        "4 OPEN A 0 UP", "4 CALL ccc 5 UP", "4 ASSIGN 5 UP B", "4 BOARD bbb A", "4 CLOSE A 0", "4 ECO A 0",
        "4 ECO B 4",
        "5 ECO A 0", "5 ECO B 4",
        "6 DEPART A 0 UP", "6 ECO B 4",
        "7 ECO B 4",
        "8 ECO B 4",
        "9 OPEN A 3 NONE", "9 ALIGHT bbb A", "9 CLOSE A 3", "9 ECO B 4",
        "11 CALL ddd 2 DOWN", "11 ASSIGN 2 DOWN A", "11 DEPART A 3 DOWN", "11 ECO B 4",
        "12 OPEN A 2 DOWN", "12 BOARD ddd A", "12 CLOSE A 2", "12 ECO A 2", "12 ECO B 4",
        "13 DEPART A 2 DOWN", "13 ECO B 4",
        "14 ECO B 4",
        "15 OPEN A 0 NONE", "15 ALIGHT ddd A", "15 CLOSE A 0", "15 ECO B 4",
        "16 ECO B 4",
        "17 WAKE B", "17 DEPART B 4 UP",
        "18 OPEN B 5 UP", "18 BOARD ccc B", "18 CLOSE B 5", "18 ECO B 5", "18 SLEEP A",
        "19 DEPART B 5 UP",
        "20 OPEN B 6 NONE", "20 ALIGHT ccc B", "20 CLOSE B 6",
        "END 21", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 9 1 5", "PASSENGER ccc DONE 20 14 2",
        "PASSENGER ddd DONE 15 1 3", "CAR A 0 8 6 18 3", "CAR B 6 2 2 6 14", "ENERGY 24 16",
    ]


def test_the_zone_preference_comes_before_the_awake_preference():
    # Zones PREFER with 8 floors: A's zone is the lobby and 1 to 3, B's the lobby and 4 to 7. B sleeps at 5 from
    # the tally of 2; A is awake and idle at 2 at tick 4. For bbb's call (6, UP), the rule of Zones leaves B alone
    # (an idle car whose zone holds 6), and the awake preference picks among the cars that Zones leaves: B gets
    # the call although A is awake.
    spec = spec_of(starts=(0, 5, 0), features={"zones": {"mode": "PREFER", "order": "UP"},
                                               **sleep(after=3, wake=1, calls="AVOID")})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        CALL at=4 name=bbb from=6 to=7
    """)
    assert out[:out.index("END 8")] == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 SLEEP B",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CLOSE A 2",
        "4 CALL bbb 6 UP", "4 ASSIGN 6 UP B",
        "5 WAKE B", "5 DEPART B 5 UP", "5 SLEEP A",
        "6 OPEN B 6 UP", "6 BOARD bbb B", "6 CLOSE B 6", "6 DEPART B 6 UP",
        "7 OPEN B 7 NONE", "7 ALIGHT bbb B", "7 CLOSE B 7",
    ]
    assert out[out.index("END 8") + 1:out.index("END 8") + 3] == ["PASSENGER aaa DONE 3 1 2",
                                                                  "PASSENGER bbb DONE 7 2 1"]


def test_sleep_smoke_and_witnesses():
    smoke(["sleep", "parking", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("sleep", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("A car", 0) >= 5, found
    assert found.get("A sleeping car", 0) + found.get("Sleeping cars", 0) >= 9, found
