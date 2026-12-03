"""Which rule comes first in the departure step and in the rules that send idle cars somewhere: a sleeping car that
ECO holds, a sleeping car sent to the lobby, and a due car away from the lobby during a quake. Every expected line is
derived from the texts of the sections named in the comments."""

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.describe import describe_spec


def test_sleeping_car_that_parks_begins_to_wake_only_once_eco_no_longer_holds_it():
    # Sleep, Up-peak, Down-peak, Homing and Spread say that a sleeping car that gets a stop in a tally step begins to
    # wake "in the next departure step in which none of the rules of that step before those of Sleep applies to it",
    # and the rule of ECO comes before the rules of Sleep in the departure step (Ticks) and holds it.
    # amy's call goes to B (nearest, car order), bob's at tick 2 to C (floor 0, B is at 1). A, idle at 7 from tick 0,
    # falls asleep in the tally of tick 2 (sleep count 3) and parks in that of tick 4 (parking count 5). Recent energy
    # of the group (ticks t - 3 to t): tick 5: B's floors 1 to 4 and C's DEPART (3) and floors 1, 2 = 9 > 6, so A
    # (direction NONE, a stop other than its floor) writes ECO; tick 6: 10, tick 7: 8, tick 8: 8, tick 9: 7 (B opens
    # at 7 at tick 8, C at 6 at tick 9). At tick 10 the energy is 5: A begins to wake (ready tick 11, no event), and
    # at tick 11 it wakes and departs toward the lobby. B and C fall asleep after 3 idle tally steps (ticks 10, 11).
    spec = spec_of(floors=8, cars=3, starts=(7, 0, 0), features={
        "energy": {"start": 3, "budget": 6, "window": 4, "scope": "GROUP", "hold": "ALL"},
        "parking": {"after": 5, "arrive": "HALT", "floors": "LOBBY"},
        "sleep": {"after": 3, "wake": 1, "calls": "ANY"}})
    text = describe_spec(spec)
    assert ("its parking floor is then one of its stops, so that it begins to wake in the next departure step in "
            "which none of the rules of that step before those of Sleep applies to it, when it is still sleeping and "
            "has a stop then.") in text
    out = run(spec, """
        CALL at=0 name=amy from=0 to=7
        CALL at=2 name=bob from=0 to=6
    """)
    assert out[:29] == [
        "0 CALL amy 0 UP", "0 ASSIGN 0 UP B", "0 OPEN B 0 UP", "1 BOARD amy B", "1 CLOSE B 0", "1 DEPART B 0 UP",
        "2 CALL bob 0 UP", "2 ASSIGN 0 UP C", "2 OPEN C 0 UP", "2 SLEEP A", "3 BOARD bob C", "3 CLOSE C 0",
        "3 DEPART C 0 UP", "4 PARK A 0", "5 ECO A 7", "6 ECO A 7", "7 ECO A 7", "8 OPEN B 7 NONE", "8 ALIGHT amy B",
        "8 CLOSE B 7", "8 ECO A 7", "9 OPEN C 6 NONE", "9 ALIGHT bob C", "9 CLOSE C 6", "9 ECO A 7", "10 SLEEP B",
        "11 WAKE A", "11 DEPART A 7 DOWN", "11 SLEEP C"]


def test_sleeping_car_sent_to_the_lobby_names_the_rules_before_sleep():
    # The same sentence in Up-peak, Down-peak, Homing and Spread, rendered only with a rule before Sleep in force.
    features = {"uppeak": {"on": 2, "mode": "OPEN", "hold": 1}, "downpeak": {"on": 2, "floor": "TOP", "arrive": "HALT"},
                "homing": {"after": 2, "ties": "LOW", "full": "STAY"}, "spread": {"move": "UP", "stays": "FIRST"},
                "sleep": {"after": 3, "wake": 1, "calls": "ANY"}}
    plain = describe_spec(spec_of(features=features))
    assert "the lobby is then one of its stops, so it begins to wake in the next departure step (see Sleep)." in plain
    # Homing does not call a floor "free", a word that Spread defines for cars.
    assert "even when another floor that it can go home to is covered by no other car." in plain
    quake = describe_spec(spec_of(features={"earthquake": {"calls": "KEEP", "riders": "WAIT"}, **features}))
    later = ("so it begins to wake in the next departure step in which none of the rules of that step before those "
             "of Sleep applies to it, when it is still sleeping and has a stop then (see Sleep).")
    assert quake.count(later) == 4


def test_due_car_away_from_the_lobby_does_not_depart_during_a_quake():
    # Maintenance and Earthquake say that a due car goes into maintenance by the rules of Maintenance also while a quake
    # lasts, before the rule of the quake, but with maintenance at the lobby only a due car at the lobby does, and
    # Maintenance says that a due car elsewhere does not depart toward the lobby while a quake lasts. A (floor 3)
    # becomes due at tick 5 (k = 0); the quake lasts from tick 4 to tick 9, so A stays at 3 and departs at tick 9 after
    # QUAKE_END, halts at the lobby at tick 12 (no riders, no call) and goes into maintenance there in the departure
    # step. amy's call goes to B, as a due car cannot take a call.
    spec = spec_of(floors=7, starts=(3, 0), features={
        "maintenance": {"first": 5, "period": 40, "ticks": 3, "where": "LOBBY", "pick": "TURN"},
        "earthquake": {"calls": "KEEP", "riders": "WAIT"}})
    text = describe_spec(spec)
    assert ("A due car at the lobby goes into maintenance by these rules also while a quake lasts, but a due car that "
            "is not at the lobby does not depart toward it then, as no `IDLE` car departs while a quake lasts (see "
            "Earthquake).") in text
    assert ("The rules of that step that come before this one apply first, also during a quake: a due car at the "
            "lobby goes into maintenance by the rules of Maintenance.") in text
    out = run(spec, """
        QUAKE at=4 ticks=5
        CALL at=12 name=amy from=6 to=5
    """)
    assert out[:10] == ["4 QUAKE 9", "5 DUE A", "9 QUAKE_END", "9 DEPART A 3 DOWN", "12 HALT A 0", "12 CALL amy 6 DOWN",
                        "12 ASSIGN 6 DOWN B", "12 MAINT A 0", "12 DEPART B 0 UP", "15 MAINT_END A"]
    here = describe_spec(spec_of(features={"maintenance": {"first": 5, "period": 40, "ticks": 3, "where": "HERE",
                                                           "pick": "TURN"}}))
    assert "A car that is due for maintenance and has no riders goes into maintenance (see Maintenance)." in here
