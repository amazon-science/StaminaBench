"""Transfers on hand-derived workloads."""

from staminabench.benchmarks.elevator_sim.describe import describe_spec
from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def transfers(trips, board):
    return {"transfers": {"trips": trips, "board": board}}


def test_transfer_at_the_sky_lobby_and_board_the_same_car():
    # 8 floors: the sky lobby is floor 4. aaa's trip from 1 to 6 crosses it, so its destination is 4 and 6 is its
    # onward floor; its CALL keeps the direction UP. A takes the call, departs up and opens at 1 at tick 1 (its call
    # in its direction); aaa boards. At 4 (tick 4) A opens with NONE, aaa alights and transfers: TRANSFER, then a new
    # CALL at 4 for 6. A gets the call, takes UP from aaa in the doors step and aaa boards it again (ANY). It arrives
    # at 6 at tick 6. Wait 1 (tick 0), ride 5 (ticks 1 to 5), transfers 1.
    spec = spec_of(starts=(0, 7, 0), features=transfers("ALL", "ANY"))
    out = run(spec, "CALL at=0 name=aaa from=1 to=6")
    assert out == [
        "0 CALL aaa 1 UP", "0 ASSIGN 1 UP A", "0 DEPART A 0 UP",
        "1 OPEN A 1 UP", "1 BOARD aaa A", "1 CLOSE A 1", "1 DEPART A 1 UP",
        "4 OPEN A 4 NONE", "4 ALIGHT aaa A", "4 TRANSFER aaa", "4 CALL aaa 4 UP", "4 ASSIGN 4 UP A",
        "4 BOARD aaa A", "4 CLOSE A 4", "4 DEPART A 4 UP",
        "6 OPEN A 6 NONE", "6 ALIGHT aaa A", "6 CLOSE A 6",
        "END 7", "PASSENGER aaa DONE 6 1 5 1", "CAR A 6 6 3", "CAR B 7 0 0",
    ]


def test_transfer_may_not_board_the_car_it_left():
    # The same trip with OTHER: at tick 4 aaa may not board A, so in the doors step nobody may board A, which keeps
    # the direction NONE and closes; the call of 4 UP loses A at the close (keep off). The restriction ends with the
    # CLOSE: at tick 5 the call goes to A again, which opens in the departure step, and aaa boards at 6. Wait 3
    # (ticks 0, 4 and 5), ride 3 + 2.
    spec = spec_of(starts=(0, 7, 0), features=transfers("ALL", "OTHER"))
    out = run(spec, "CALL at=0 name=aaa from=1 to=6")
    assert out == [
        "0 CALL aaa 1 UP", "0 ASSIGN 1 UP A", "0 DEPART A 0 UP",
        "1 OPEN A 1 UP", "1 BOARD aaa A", "1 CLOSE A 1", "1 DEPART A 1 UP",
        "4 OPEN A 4 NONE", "4 ALIGHT aaa A", "4 TRANSFER aaa", "4 CALL aaa 4 UP", "4 ASSIGN 4 UP A", "4 CLOSE A 4",
        "5 ASSIGN 4 UP A", "5 OPEN A 4 UP",
        "6 BOARD aaa A", "6 CLOSE A 4", "6 DEPART A 4 UP",
        "8 OPEN A 6 NONE", "8 ALIGHT aaa A", "8 CLOSE A 6",
        "END 9", "PASSENGER aaa DONE 8 3 5 1", "CAR A 6 6 4", "CAR B 7 0 0",
    ]


def test_lobby_trips_only():
    # With LOBBY, only bbb's trip, from the lobby to 6, transfers; aaa's trip from 1 to 6 crosses the sky lobby but
    # does not start at the lobby. A (at 0) is nearer than B (at 7) to both calls and takes them in waiting order. It
    # opens at 0 for bbb, stops at 1 for aaa, and stops at 4 for bbb only (its destination there), opening with UP as
    # aaa's 6 is beyond. bbb transfers and boards A again (ANY), so it is now after aaa in boarding order, and they
    # alight at 6 in that order.
    spec = spec_of(starts=(0, 7, 0), features=transfers("LOBBY", "ANY"))
    out = run(spec, """
        CALL at=0 name=bbb from=0 to=6
        CALL at=0 name=aaa from=1 to=6
    """)
    assert out == [
        "0 CALL bbb 0 UP", "0 CALL aaa 1 UP", "0 ASSIGN 0 UP A", "0 ASSIGN 1 UP A", "0 OPEN A 0 UP",
        "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 OPEN A 1 UP", "2 BOARD aaa A", "2 CLOSE A 1", "2 DEPART A 1 UP",
        "5 OPEN A 4 UP", "5 ALIGHT bbb A", "5 TRANSFER bbb", "5 CALL bbb 4 UP", "5 ASSIGN 4 UP A", "5 BOARD bbb A",
        "5 CLOSE A 4", "5 DEPART A 4 UP",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 ALIGHT bbb A", "7 CLOSE A 6",
        "END 8", "PASSENGER bbb DONE 7 1 6 1", "PASSENGER aaa DONE 7 2 5 0", "CAR A 6 6 4", "CAR B 7 0 0",
    ]


WALKS = {"stairs": {"after": 1, "per": 1, "reach": 1, "trips": "ALL"}, **transfers("ALL", "OTHER"),
         "errands": {"back": "ORIGIN"}}


def test_a_transfer_after_a_walk_lifts_the_ban_of_the_last_one():
    # aaa's trip from 0 to 5 crosses the sky lobby, 4. A takes it and with 10 open ticks closes at tick 10. At 4 (tick
    # 14) aaa alights and transfers, and may not board A, which stays open until tick 23. With a wait of 1 and a trip
    # of 1, aaa walks up to 5 in 2 ticks, where it goes on its errand of 1 tick. At tick 17 it begins to wait at 5 for
    # its origin, 0, a trip that crosses the sky lobby: its destination is 4 again, it walks down in 1 tick and
    # transfers at tick 18. That transfer after its walk replaces the one at tick 14, so it may board A, still open
    # at 4, at once. Wait 3 (ticks 0, 14 and 17), ride 13 + 9, 2 transfers, 2 trips, 2 floors walked.
    out = run(spec_of(starts=(0, 7, 0), dwell=10, features=WALKS), "CALL at=0 name=aaa from=0 to=5 stay=1")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "10 CLOSE A 0", "10 DEPART A 0 UP",
        "14 OPEN A 4 NONE", "14 ALIGHT aaa A", "14 TRANSFER aaa", "14 CALL aaa 4 UP", "14 ASSIGN 4 UP A",
        "14 WALK aaa 4",
        "16 ARRIVE aaa 5", "16 ERRAND aaa 5 0",
        "17 CALL aaa 5 DOWN", "17 ASSIGN 5 DOWN A", "17 WALK aaa 5",
        "18 ARRIVE aaa 4", "18 TRANSFER aaa", "18 CALL aaa 4 DOWN", "18 ASSIGN 4 DOWN A", "18 BOARD aaa A",
        "23 CLOSE A 4", "23 DEPART A 4 DOWN",
        "27 OPEN A 0 NONE", "27 ALIGHT aaa A", "36 CLOSE A 0",
        "END 37", "PASSENGER aaa DONE 27 3 22 2 2 2", "CAR A 0 8 3", "CAR B 7 0 0",
    ]


def test_the_text_says_that_only_the_last_transfer_counts():
    last = ("Only the last transfer of a passenger counts for these rules: when it transfers again before the car "
            "that it left closes its door, the rule for its new transfer replaces the old one")
    walks = describe_spec(spec_of(features=WALKS))
    assert last + ", so that after a transfer after its walk it may board that car too." in walks
    assert last + "." in describe_spec(spec_of(features=transfers("ALL", "OTHER")))
    assert "Only the last transfer" not in describe_spec(spec_of(features=transfers("ALL", "ANY")))


def test_transfers_smoke_and_witnesses():
    smoke(["transfers", "couriers", "errands", "stairs", "redirect", "express", "zones", "service"], n_specs=8,
          n_workloads=10)
    found = witnessed_changes("transfers", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert found.get("A passenger who transfers at the sky lobby", 0) >= 5, found
    trips = sum(v for k, v in found.items() if "sky lobby" in k and "transfers at" not in k)
    assert trips >= 5, found
