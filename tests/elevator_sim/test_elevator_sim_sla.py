"""SLA (sla), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# The LOBBY run of test_elevator_sim_alarms.py (both cars at 7, capacity 2): aaa (from tick 0), bbb (from tick 1)
# and ccc (from tick 2) wait at the lobby; aaa and bbb board A at tick 7, ccc at tick 11 with ddd, who began to wait
# at tick 9. The SLA count of a passenger who began to wait at tick c is t − c + 1 after the tally step of tick t.
LOBBY = """
    CALL at=0 name=aaa from=0 to=1
    CALL at=1 name=bbb from=0 to=2
    CALL at=2 name=ccc from=0 to=3
    CALL at=9 name=ddd from=0 to=4
"""

REDIRECTED = LOBBY.replace("    CALL at=9", "    GOTO at=3 name=ccc to=5\n    CALL at=9")


def sla_spec(target, repeat, limit=3, **features):
    return spec_of(starts=(7, 7, 0), capacity=2,
                   features={**features, "sla": {"limit": limit, "target": target, "repeat": repeat}})


def late_events(out):
    return [line for line in out if line.split()[1] == "LATE"]


def sla_line(out):
    return [line for line in out if line.startswith("SLA ")]


def passenger_lines(out):
    return [line for line in out if line.startswith("PASSENGER ")]


def test_late_once_with_a_fixed_limit():
    out = run(sla_spec("FIXED", "ONCE"), LOBBY)
    # Count 3 at tick 2 for aaa, 3 for bbb, 4 for ccc; ddd boards with the count 2. Boardings: aaa, bbb and ccc late,
    # ddd on time.
    assert late_events(out) == ["2 LATE aaa 0", "3 LATE bbb 0", "4 LATE ccc 0"]
    assert sla_line(out) == ["SLA 3 1 3"]
    # The PASSENGER field lates follows wait and ride.
    assert passenger_lines(out) == ["PASSENGER aaa DONE 8 7 1 1", "PASSENGER bbb DONE 9 6 2 1",
                                    "PASSENGER ccc DONE 14 9 3 1", "PASSENGER ddd DONE 15 2 4 0"]
    # The LATE events of a tally step come last in their tick.
    assert [line for line in out if line.startswith("2 ")][-1] == "2 LATE aaa 0"


def test_late_every_multiple_of_the_limit():
    # aaa's count reaches 3 and 6 (ticks 2 and 5, it boards at tick 7 with 7); bbb's 3 and 6 (ticks 3 and 6); ccc's
    # 3, 6 and 9 (ticks 4, 7 and 10).
    out = run(sla_spec("FIXED", "EVERY"), LOBBY)
    assert late_events(out) == ["2 LATE aaa 0", "3 LATE bbb 0", "4 LATE ccc 0", "5 LATE aaa 0", "6 LATE bbb 0",
                                "7 LATE ccc 0", "10 LATE ccc 0"]
    assert sla_line(out) == ["SLA 7 1 3"]
    assert [line.split()[-1] for line in passenger_lines(out)] == ["2", "2", "3", "0"]


def test_limit_by_trip():
    # Limits 3 + d: aaa 4 (late at tick 3), bbb 5 (tick 5), ccc 6 (tick 7), ddd 7 (it boards with the count 2).
    out = run(sla_spec("TRIP", "ONCE"), LOBBY)
    assert late_events(out) == ["3 LATE aaa 0", "5 LATE bbb 0", "7 LATE ccc 0"]
    assert sla_line(out) == ["SLA 3 1 3"]
    # With the limit 5: aaa 6 (its count reaches 7), bbb 7 (it boards with 6), ccc 8 (tick 9), ddd 9.
    out = run(sla_spec("TRIP", "ONCE", limit=5), LOBBY)
    assert late_events(out) == ["5 LATE aaa 0", "9 LATE ccc 0"]
    assert sla_line(out) == ["SLA 2 2 2"]


def test_redirect_keeps_the_wait():
    # A GOTO at tick 3 gives ccc the destination 5, in the same direction: ccc keeps its place (KEEP) and its wait,
    # with the limit 3 + 3 = 6 of its CALL event, not 3 + 5: late at tick 7.
    out = run(sla_spec("TRIP", "ONCE", redirect={"same": "KEEP"}), REDIRECTED)
    assert "3 GOTO ccc 5" in out
    assert late_events(out) == ["3 LATE aaa 0", "5 LATE bbb 0", "7 LATE ccc 0"]
    # AGAIN: ccc begins to wait again at tick 3, with a new wait and the limit 3 + 5 = 8: its count is 8 at tick 10.
    out = run(sla_spec("TRIP", "ONCE", redirect={"same": "AGAIN"}), REDIRECTED)
    assert late_events(out) == ["3 LATE aaa 0", "5 LATE bbb 0", "10 LATE ccc 0"]


def test_a_passenger_who_gives_up_is_not_late():
    # aaa's patience runs out in the tally step of tick 2, before its SLA count would reach 3. Without aaa, bbb and
    # ccc board A at tick 7; A opens at 2 at tick 9 and at 3 at tick 10 (direction NONE), comes back for ddd (whose
    # call it got at tick 9) and opens at the lobby at tick 13: ddd is late at tick 11 (count 3).
    out = run(sla_spec("FIXED", "ONCE", patience={"limit": 20, "counts": "ALL"}),
              LOBBY.replace("to=1", "to=1 patience=3"))
    assert "2 GIVEUP aaa 0" in out
    assert late_events(out) == ["3 LATE bbb 0", "4 LATE ccc 0", "11 LATE ddd 0"]
    assert "13 BOARD ddd A" in out
    assert sla_line(out) == ["SLA 3 0 3"]


def test_sla_smoke_and_witnesses():
    smoke(["sla", "patience", "service", "weights", "redirect", "errands", "stairs", "balk"], n_specs=6,
          n_workloads=10)
    found = witnessed_changes("sla", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("Each wait", "A waiting passenger is"):
        assert found.get(key, 0) >= 4, found
    assert found.get("The SLA limit of every wait is", 0) + found.get("The SLA limit of a wait is", 0) >= 4, found
