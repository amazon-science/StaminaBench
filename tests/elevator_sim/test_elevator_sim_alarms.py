"""Crowd alarms (alarms), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# Both cars start at 7, capacity 2. The lobby call goes to A at tick 0 (a tie, car order); A departs DOWN and opens
# at the lobby at tick 7, where aaa and bbb board and ccc has no room; the call loses A as A closes (keep is off).
# A opens at 1 at tick 8 (the call goes to A again then) and at 2 at tick 9, comes back and opens at the lobby at
# tick 11, where ccc and ddd board. The waiting line of the lobby: 1 passenger at tick 0, 2 at tick 1, 3 from tick 2
# until the doors step of tick 7, 1 from then on, 2 from the commands step of tick 9 until the doors step of tick
# 11, and 0 after.
LOBBY = """
    CALL at=0 name=aaa from=0 to=1
    CALL at=1 name=bbb from=0 to=2
    CALL at=2 name=ccc from=0 to=3
    CALL at=9 name=ddd from=0 to=4
"""


def alarm_spec(check, clear, alarm=2):
    return spec_of(starts=(7, 7, 0), capacity=2, features={"alarms": {"alarm": alarm, "check": check, "clear": clear}})


def alarm_lines(out):
    return [line for line in out if line.startswith("ALARMS ")]


def crowd_events(out):
    return [line for line in out if line.split()[1] == "CROWD"]


def quiet_floors():
    return [f"ALARMS {floor} 0 0 0" for floor in range(1, 8)]


def test_commands_check_and_below():
    out = run(alarm_spec("COMMANDS", "BELOW"), LOBBY)
    # Checks at the end of the commands steps: n = 1 at tick 0, 2 at tick 1 (CROWD), 3 at ticks 2 to 7 (the check of
    # tick 7 comes before the boarding), 1 at tick 8 (the alarm goes off), 2 at ticks 9 to 11 (CROWD again at 9), 0
    # from tick 12. On after the checks of ticks 1 to 7 and 9 to 11: 10. Most: 3.
    assert crowd_events(out) == ["1 CROWD 0 2", "9 CROWD 0 2"]
    assert out[out.index("1 CALL bbb 0 UP") + 1] == "1 CROWD 0 2"
    assert alarm_lines(out) == ["ALARMS 0 2 10 3"] + quiet_floors()


def test_commands_check_and_empty():
    # The alarm stays on through the check of tick 8 (1 passenger) until the check of tick 12 (none): on at ticks 1
    # to 11, one CROWD event.
    out = run(alarm_spec("COMMANDS", "EMPTY"), LOBBY)
    assert crowd_events(out) == ["1 CROWD 0 2"]
    assert alarm_lines(out) == ["ALARMS 0 1 11 3"] + quiet_floors()


def test_tally_check():
    # Checks in the tally steps: n = 1 at tick 0, 2 at tick 1, 3 at ticks 2 to 6, 1 at ticks 7 and 8 (after the
    # boarding of tick 7), 2 at ticks 9 and 10, 0 at tick 11. BELOW: CROWD at 1 and 9, on at ticks 1 to 6 and 9, 10.
    out = run(alarm_spec("TALLY", "BELOW"), LOBBY)
    assert crowd_events(out) == ["1 CROWD 0 2", "9 CROWD 0 2"]
    assert alarm_lines(out) == ["ALARMS 0 2 8 3"] + quiet_floors()
    # The CROWD event of a tally step comes after the events of the departure step: the last event of tick 1.
    assert [line for line in out if line.startswith("1 ")][-1] == "1 CROWD 0 2"
    # EMPTY: on from tick 1 to tick 10.
    out = run(alarm_spec("TALLY", "EMPTY"), LOBBY)
    assert crowd_events(out) == ["1 CROWD 0 2"]
    assert alarm_lines(out) == ["ALARMS 0 1 10 3"] + quiet_floors()


def test_threshold():
    # Threshold 3: only the check of tick 2 (3 passengers) raises the alarm, and with BELOW it goes off at the check
    # of tick 8; ticks 2 to 7 count as on.
    out = run(alarm_spec("COMMANDS", "BELOW", alarm=3), LOBBY)
    assert crowd_events(out) == ["2 CROWD 0 3"]
    assert alarm_lines(out) == ["ALARMS 0 1 6 3"] + quiet_floors()


def test_alarms_smoke_and_witnesses():
    smoke(["alarms", "patience", "service", "weights", "groups", "balk", "errands"], n_specs=6, n_workloads=10)
    found = witnessed_changes("alarms", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("The crowd alarms are", "The crowd alarm of a floor", "The threshold of the crowd alarms is"):
        assert found.get(key, 0) >= 4, found
