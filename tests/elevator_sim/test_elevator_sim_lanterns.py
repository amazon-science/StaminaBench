"""Lanterns (lanterns), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# The CORE run of test_elevator_sim_carstats.py: 0 OPEN A 0 UP (for its call 0 UP); 4 OPEN A 3 UP (aaa alights, A
# has no call there), OPEN B 5 DOWN (for its call 5 DOWN); 6 OPEN A 5 NONE (bbb alights); 9 OPEN B 0 NONE (ccc
# alights). No passenger waits where a car opens with the direction NONE.
CORE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=5
    CALL at=2 name=ccc from=5 to=0
"""

# A takes aaa and ccc at the lobby (tick 1); bbb's call 3 DOWN goes to A at tick 1 (A at 0 is nearer than B at 7).
# A opens at 3 at tick 4 for ccc with the direction UP (aaa still rides to 5), so its call 3 DOWN is not in its
# direction; bbb does not board, and the call loses A as A closes (keep is off). At tick 5 the call goes to A again
# (A at 4). A opens at 5 at tick 6 with the direction DOWN (aaa alights), at 3 at tick 8 with the direction DOWN for
# its call (bbb boards) and at 1 at tick 10 with NONE (bbb alights).
AHEAD = """
    CALL at=0 name=aaa from=0 to=5
    CALL at=0 name=ccc from=0 to=3
    CALL at=1 name=bbb from=3 to=1
"""


def lantern_events(out):
    return [line for line in out if line.split()[1] in ("LANTERN", "CHIME")]


def report_lines(out):
    return [line for line in out if line.startswith("LANTERNS ")]


def lantern_spec(lantern, chime, **core):
    return spec_of(starts=(0, 7, 0), features={"lanterns": {"lantern": lantern, "chime": chime}}, **core)


def test_chimes_for_calls_and_no_lantern_at_openings():
    out = run(lantern_spec("DOORS", "CALL"), CORE)
    # A chimes at 0 (its call 0 UP), B at 5 (its call 5 DOWN), after the OPEN event; no car takes a direction in a
    # doors step.
    assert lantern_events(out) == ["0 CHIME A 0", "4 CHIME B 5"]
    assert out[out.index("4 OPEN B 5 DOWN") + 1] == "4 CHIME B 5"
    assert report_lines(out) == ["LANTERNS A 0 0 1", "LANTERNS B 0 0 1"]


def test_lanterns_at_every_opening_with_a_direction():
    out = run(lantern_spec("OPEN", "CALL"), CORE)
    # LANTERN after the ALIGHT events and after CHIME; the openings with the direction NONE write none.
    assert lantern_events(out) == ["0 CHIME A 0", "0 LANTERN A 0 UP", "4 LANTERN A 3 UP", "4 CHIME B 5",
                                   "4 LANTERN B 5 DOWN"]
    i = out.index("4 OPEN A 3 UP")
    assert out[i:i + 6] == ["4 OPEN A 3 UP", "4 ALIGHT aaa A", "4 LANTERN A 3 UP", "4 OPEN B 5 DOWN", "4 CHIME B 5",
                            "4 LANTERN B 5 DOWN"]
    assert report_lines(out) == ["LANTERNS A 2 0 1", "LANTERNS B 0 1 1"]


def test_lantern_when_an_open_car_takes_a_direction():
    # ddd begins to wait at 5 at tick 6, where A has just opened with the direction NONE; its call goes to A (the
    # nearest). In the doors step A takes the direction DOWN of ddd: LANTERN right before BOARD. It does so also
    # when the doors step comes before the assignment step (the call then goes off without a car).
    workload = CORE + "    CALL at=6 name=ddd from=5 to=2\n"
    out = run(lantern_spec("DOORS", "CALL"), workload)
    tick6 = [line for line in out if line.startswith("6 ")]
    assert tick6 == ["6 OPEN A 5 NONE", "6 ALIGHT bbb A", "6 CALL ddd 5 DOWN", "6 ASSIGN 5 DOWN A",
                     "6 LANTERN A 5 DOWN", "6 BOARD ddd A", "6 CLOSE A 5", "6 DEPART A 5 DOWN"]
    out = run(lantern_spec("DOORS", "CALL", assign_first=False), workload)
    tick6 = [line for line in out if line.startswith("6 ")]
    assert tick6 == ["6 OPEN A 5 NONE", "6 ALIGHT bbb A", "6 CALL ddd 5 DOWN", "6 LANTERN A 5 DOWN",
                     "6 BOARD ddd A", "6 CLOSE A 5", "6 DEPART A 5 DOWN"]


def test_chime_only_ahead():
    # CALL: A chimes at 0 (tick 0), at 3 at tick 4 (its call 3 DOWN, though it opens UP) and at 3 at tick 8.
    out = run(lantern_spec("OPEN", "CALL"), AHEAD)
    assert lantern_events(out) == ["0 CHIME A 0", "0 LANTERN A 0 UP", "4 CHIME A 3", "4 LANTERN A 3 UP",
                                   "6 LANTERN A 5 DOWN", "8 CHIME A 3", "8 LANTERN A 3 DOWN"]
    assert report_lines(out) == ["LANTERNS A 2 2 3", "LANTERNS B 0 0 0"]
    # AHEAD: at tick 4 the call 3 UP is not its call, so A does not chime there.
    out = run(lantern_spec("DOORS", "AHEAD"), AHEAD)
    assert lantern_events(out) == ["0 CHIME A 0", "8 CHIME A 3"]
    assert report_lines(out) == ["LANTERNS A 0 0 2", "LANTERNS B 0 0 0"]


def test_with_door_times_and_fire():
    # Doortime: A begins to open at tick 0 (OPENING, no event of Lanterns); its door is open in the doors step of
    # tick 1, with its OPEN event, then CHIME and LANTERN.
    spec = spec_of(starts=(0, 7, 0), features={"doortime": {"opening": 1, "closing": 1, "reopen": "OFF"},
                                               "lanterns": {"lantern": "OPEN", "chime": "CALL"}})
    out = run(spec, CORE)
    assert out[:6] == ["0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0", "1 OPEN A 0 UP",
                       "1 CHIME A 0"]
    assert out[6] == "1 LANTERN A 0 UP"
    # Fire with the recall floor at the lobby: A, idle at the lobby, opens there at tick 0 with the direction NONE
    # and is parked; aaa cannot board it during fire service, so A takes no direction. After CLEAR at tick 3, A is
    # an ordinary open car: aaa's call goes to A, and in the doors step A takes the direction UP of aaa.
    spec = spec_of(starts=(0, 7, 0), features={"fire": {"floor": "LOBBY", "riders": "WAIT"},
                                               "lanterns": {"lantern": "DOORS", "chime": "CALL"}})
    out = run(spec, """
        FIRE at=0
        CALL at=1 name=aaa from=0 to=4
        CLEAR at=3
    """)
    assert lantern_events(out) == ["3 LANTERN A 0 UP"]
    tick3 = [line for line in out if line.startswith("3 ")]
    assert tick3 == ["3 CLEAR", "3 ASSIGN 0 UP A", "3 LANTERN A 0 UP", "3 BOARD aaa A", "3 CLOSE A 0",
                     "3 DEPART A 0 UP"]


def test_lanterns_smoke_and_witnesses():
    smoke(["lanterns", "patience", "service", "weights", "doortime", "fire", "nudging", "independent"], n_specs=6,
          n_workloads=10)
    found = witnessed_changes("lanterns", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("A car", "A car that opens its door"):
        assert found.get(key, 0) >= 4, found
