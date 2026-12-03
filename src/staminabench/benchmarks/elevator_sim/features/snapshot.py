"""Status (see engine/features/snapshot.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

ORDERS = ("BOARDING", "NEAREST")
WAITINGS = ("FLOOR", "CALL")


def order_text(order: str) -> str:
    if order == "BOARDING":
        return "in boarding order"
    return ("sorted by the distance from the floor of the car to their destinations, the nearest first, and riders at "
            "equal distances in boarding order")


def waiting_fields(p) -> str:
    return "floor, passengers" if p["waiting"] == "FLOOR" else "floor, direction, car, passengers"


def status_fields(spec) -> str:
    return "car, state, floor, direction, riders, calls" + (", load" if spec.has("weights") else "")


class SnapshotDef(FeatureDef):
    NAME = "snapshot"
    TITLE = "Status"
    ADDED = "The new command STATUS writes the state of every car and the passengers who wait at the floors"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "waiting": rnd.choice(WAITINGS)}

    def param_changes(self, spec, p, rnd):
        order = "NEAREST" if p["order"] == "BOARDING" else "BOARDING"
        waiting = "CALL" if p["waiting"] == "FLOOR" else "FLOOR"
        return [
            ParamChange("order", order, "A `STATUS` line now lists the riders of a car "
                        + ("by the distance to their destinations, the nearest first, instead of in boarding order"
                           if order == "NEAREST" else
                           "in boarding order, instead of by the distance to their destinations")),
            ParamChange("waiting", waiting, "A STATUS command now writes a `WAITING` line "
                        + ("per floor and direction, with the car of its hall call, instead of a line per floor"
                           if waiting == "CALL" else
                           "per floor, instead of a line per floor and direction with the car of its hall call")),
        ]

    def section(self, spec, p):
        when = ("A STATUS command writes the state of the cars and of the waiting lines, and changes nothing. It takes "
                "effect in the commands step, at its place in file order (see Ticks), and shows everything as it is "
                "at that moment: after the motion step of the tick and the commands before it in file order, and "
                "before the commands after it.")
        if spec.has("service"):
            when += " A car that comes back into service at that tick has already come back (see Service)."
        when += (" Like every command, a STATUS command keeps the simulation going until it has taken effect (see "
                 "Ticks).")
        fields = ["state is the state of the car (see Cars)", "floor is the floor of the car, which is the floor where "
                  "it is, or, while it moves, the floor that it last reached or departed from",
                  "direction is its direction"] + (["load is the load of the car in kg (see Weights)"]
                                                   if spec.has("weights") else [])
        out = (" A car that is out of service is written with the state `OUT` (see Service)."
               if spec.has("service") else "")
        cars = (f"First, for each car in car order, the simulator writes `STATUS <car> <state> <floor> <direction> "
                f"<riders> <calls>{' <load>' if spec.has('weights') else ''}`, where {and_list(fields)}.{out} In "
                "riders, the "
                f"riders of the car are written by name, {order_text(p['order'])}, separated by commas without "
                "spaces, such as `kor,bab`; riders is `-` when the car has no riders. In calls, each call of the car "
                "is written as the number of its floor followed by `U` for `UP` or `D` for `DOWN`, such as `3U`; the "
                "calls are sorted by floor, the smallest first, with `U` before `D` at the same floor, and separated "
                "by commas without spaces, such as `2D,5U,5D`; calls is `-` when the car has no calls.")
        if p["waiting"] == "FLOOR":
            waiting = ("Then, for each floor from floor 0 up at which at least one passenger waits, the simulator "
                       "writes `WAITING <floor> <passengers>`, where passengers lists the names of the passengers of "
                       "the waiting line of the floor in waiting order, separated by commas without spaces. A floor "
                       "where no passenger waits gets no line.")
        else:
            waiting = ("Then, for each floor from floor 0 up, and at each floor first for `UP` and then for `DOWN`, "
                       "when at least one passenger waits at that floor in that direction, the simulator writes "
                       "`WAITING <floor> <direction> <car> <passengers>`, where car is the car to which the hall call "
                       "of that floor in that direction is assigned, or `-` when it is assigned to no car, and "
                       "passengers lists the names of the passengers who wait at that floor in that direction, in "
                       "waiting order, separated by commas without spaces. A floor and direction in which no "
                       "passenger waits get no line.")
        waiting += (" Only waiting passengers appear in these lines, and only riders in the `STATUS` lines: a "
                    "passenger in any other state, such as a terminated one, appears in no line.")
        return "\n\n".join([when, cars, waiting])

    def commands(self, spec, p):
        return ["`STATUS at=<tick>` writes the state of the cars and of the waiting lines (see Status)."]

    def events(self, spec, p):
        return [Event("STATUS", status_fields(spec), "The state of the car, written by a STATUS command (see "
                                                     "Status)."),
                Event("WAITING", waiting_fields(p), "The passengers who wait at the floor"
                      + ("" if p["waiting"] == "FLOOR" else " in the direction")
                      + ", written by a STATUS command (see Status).")]

    def extra_commands(self, gen, p, focus):
        last = max(call.tick for call in gen.calls)
        n = gen.rnd.randint(2, 4) if focus else (1 if gen.chance(0.4) else 0)
        ticks = [gen.rnd.randint(0, last + 10) for _ in range(n)]
        return [(t, f"STATUS at={t}") for t in ticks]
