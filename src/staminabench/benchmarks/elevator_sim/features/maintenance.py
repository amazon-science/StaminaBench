"""Maintenance (see engine/features/maintenance.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.breakdowns import before_commands
from staminabench.benchmarks.elevator_sim.texts import and_list, ticks_text

WHERE = ("HERE", "LOBBY")
PICK = ("TURN", "WORN")


def pick_text(p) -> str:
    if p["pick"] == "TURN":
        return ("At the k-th due tick, counting from k = 0 at tick {first}, the car that becomes due is the car at "
                "position k mod n in car order, where n is the number of cars of the elevator group and car A is at "
                "position 0; when that car is already due or in maintenance, no car becomes due at that tick."
                .format(first=p["first"]))
    return ("The car that becomes due is the car that reached the most floors while moving since its last `MAINT` "
            "event, or since tick 0 when it had none, among the cars that are neither due nor in maintenance; among "
            "cars that reached equally many floors, the first in car order. When every car is due or in maintenance, "
            "no car becomes due at that tick.")


class MaintenanceDef(FeatureDef):
    NAME = "maintenance"
    TITLE = "Maintenance"
    ADDED = "Cars are now due for maintenance at regular ticks, and a due car goes out of group service for some ticks"
    RESTRICTS_CARS = True
    RESTRICTS_BOARDING = True

    def sample_params(self, spec, rnd):
        return {"first": rnd.randint(5, 15), "period": rnd.randint(25, 40), "ticks": rnd.randint(3, 6),
                "where": rnd.choice(WHERE), "pick": rnd.choice(PICK)}

    def param_changes(self, spec, p, rnd):
        where = ParamChange("where", "LOBBY", "A car due for maintenance now goes to the lobby for it, instead of "
                                              "having it where it is") if p["where"] == "HERE" else \
            ParamChange("where", "HERE", "A car due for maintenance now has it where it is, instead of going to the "
                                         "lobby for it")
        pick = ParamChange("pick", "WORN", "The car that becomes due for maintenance is now the one that travelled "
                                           "the most floors since its last maintenance, instead of the cars in turn") \
            if p["pick"] == "TURN" else \
            ParamChange("pick", "TURN", "The cars now become due for maintenance in turn, instead of the one that "
                                        "travelled the most floors since its last maintenance")
        first = rnd.choice([v for v in range(5, 16) if v != p["first"]])
        period = rnd.choice([v for v in range(25, 41, 5) if v != p["period"]])
        ticks = rnd.choice([v for v in range(3, 7) if v != p["ticks"]])
        return [where, pick,
                ParamChange("first", first, f"The first due tick of maintenance is now tick {first} instead of tick "
                                            f"{p['first']}"),
                ParamChange("period", period, f"The due ticks of maintenance now come every {period} ticks instead "
                                              f"of every {p['period']} ticks"),
                ParamChange("ticks", ticks, f"The maintenance of a car now lasts {ticks_text(ticks)} instead of "
                                            f"{ticks_text(p['ticks'])}")]

    def section(self, spec, p):
        first, period = p["first"], p["period"]
        due = (f"The due ticks of maintenance are tick {first} and every {period} ticks after it: ticks {first}, "
               f"{first + period}, {first + 2 * period}, and so on. At the start of the commands step of a due tick, "
               "before the commands of that tick (see Ticks), one car can become due for maintenance. "
               + pick_text(p) + " When a car becomes due, the simulator writes `DUE <car>`, and each of the calls of "
               "the car loses its car.")
        where = (", and once it has no riders, the lobby is one of its stops, so that it goes there" if
                 p["where"] == "LOBBY" else "")
        delivers = (f"A due car delivers its riders by the rules of Cars{where}. It goes into maintenance "
                    + ("at the lobby " if p["where"] == "LOBBY" else "at its floor ")
                    + "in the departure step (see Ticks): the simulator writes `MAINT <car> <floor>`, with its floor, the car "
                    "is no longer due, it enters the state `MAINT`, and its direction becomes `NONE`. A car in "
                    "maintenance stays at its floor with its door closed and takes none of the rules of the Ticks section on cars "
                    "that are `IDLE`, `MOVING` or `OPEN`, while the tally rules that other sections give for every car, "
                    "or for a car in any other state, apply to it. A "
                    f"car that goes into maintenance at tick t ends it at the start of the commands step of tick t + "
                    f"{p['ticks']}, before the commands of that tick: the simulator writes `MAINT_END <car>`, and "
                    "the car becomes `IDLE` at its floor, with the direction `NONE`.")
        parts = [due, delivers]
        if spec.has("service"):
            parts.append("A due car that is going out of service goes out of service by the rules of Service and "
                         "stays due; it goes into maintenance after it comes back. A SERVICE command for a car in "
                         "maintenance writes `SERVICE <car>` as Service says, and the car is going out of service: "
                         "its maintenance goes on, and it goes out of service in the departure step of the tick at "
                         "which its maintenance ends, instead of the choice of that step.")
        meetings = []
        if spec.has("breakdowns"):
            meetings.append("A due car that breaks down stays due, and a broken car can become due.")
        if spec.has("fire"):
            meetings.append("During fire service, a due car is under recall like the other cars (see Fire), so that "
                            "it goes into maintenance only after fire service ends, and a car in maintenance stays in "
                            "maintenance.")
        if spec.has("earthquake"):
            # Maintenance.depart_instead comes before Earthquake.depart_instead, which holds a due car elsewhere
            meetings.append("A due car at the lobby goes into maintenance by these rules also while a quake lasts, "
                            "but a due car that is not at the lobby does not depart toward it then, as no `IDLE` "
                            "car departs while a quake lasts (see Earthquake)." if p["where"] == "LOBBY" else
                            "A due car goes into maintenance by these rules also while a quake lasts (see "
                            "Earthquake).")
        if meetings:
            parts.append(" ".join(meetings))
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("DUE", "car", "The car became due for maintenance."),
                Event("MAINT", "car, floor", "The car went into maintenance at the floor."),
                Event("MAINT_END", "car", "The maintenance of the car ended.")]

    def car_states(self, spec, p):
        return [("MAINT", "it is in maintenance, stopped at a floor with its door closed (see Maintenance)")]

    def order_rules(self, spec, p):
        return ["A car that is due for maintenance or in maintenance cannot take a hall call (see Maintenance)."]

    def stops_text(self, spec, p):
        if p["where"] == "LOBBY":
            return ["the lobby when the car is due for maintenance and has no riders (see Maintenance)"]
        return []

    def boarding_rules(self, spec, p):
        return ["No passenger may board a car that is due for maintenance (see Maintenance)."]

    def departure_rules(self, spec, p):
        conditions = ["has no riders"]
        if p["where"] == "LOBBY":
            conditions.append("is at the lobby")
        if spec.has("service"):
            conditions.append("is not going out of service")
        if spec.has("fire"):
            conditions.append("is not under recall")
        return [f"A car that is due for maintenance{',' if len(conditions) > 1 else ' and'} {and_list(conditions)} "
                "goes into maintenance (see Maintenance)."]

    def step_notes(self, spec, p):
        return {"COMMANDS": [before_commands(spec, self.NAME, "the cars whose maintenance ends at tick t end it, in "
                                                             "car order, and then, when t is a due tick, a car can "
                                                             "become due for maintenance (see Maintenance).")]}

    def car_fields(self, spec, p):
        return ["`<maint>` is the number of ticks at whose tally step the car was in maintenance"]
