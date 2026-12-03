"""Stairs (see engine/features/stairs.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list, ticks_text

TRIPS = ("ALL", "DOWN")


def floors_text(n: int) -> str:
    return "1 floor" if n == 1 else f"{n} floors"


def walk_text(p) -> str:
    if p["trips"] == "DOWN":
        return f"A walk of a trip of d floors takes {p['per']} × d ticks."
    return (f"A walk of a trip of d floors takes {p['per']} × d ticks when the direction of the passenger is `DOWN`, "
            f"and {p['per'] + 1} × d ticks when it is `UP`.")


def arrive_exceptions(spec) -> str:
    """The rules of other sections on a passenger who arrives at its destination by the stairs (the hooks
    `arrive_instead` of Couriers, Transfers and Errands, which Stairs.arrive asks), or ''."""
    rules = [rule for name, rule in (
        ("couriers", "a courier on its first leg finishes that leg there (see Couriers)"),
        ("transfers", "a passenger who is going to transfer transfers there (see Transfers)"),
        ("errands", "a passenger with an errand may go on its errand there (see Errands)")) if spec.has(name)]
    if not rules:
        return ""
    return ", unless the rules of other sections on a passenger who arrives at its destination say otherwise: " + \
        and_list(rules)


def per_summary(p, per: int) -> str:
    if p["trips"] == "DOWN":
        return f"A walk down the stairs now takes {ticks_text(per)} per floor, instead of {ticks_text(p['per'])}"
    return (f"A walk down the stairs now takes {ticks_text(per)} per floor and a walk up {ticks_text(per + 1)}, "
            f"instead of {ticks_text(p['per'])} and {ticks_text(p['per'] + 1)}")


class StairsDef(FeatureDef):
    NAME = "stairs"
    TITLE = "Stairs"
    ADDED = "Waiting passengers with short trips now take the stairs when they have waited long enough"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"reach": rnd.choice((1, 2)), "after": rnd.randint(3, 6), "per": rnd.choice((2, 3)),
                "trips": rnd.choice(TRIPS)}

    def param_changes(self, spec, p, rnd):
        trips = ParamChange("trips", "DOWN", "Waiting passengers now take the stairs only for trips down, never for "
                                             "trips up") if p["trips"] == "ALL" else \
            ParamChange("trips", "ALL", "Waiting passengers now take the stairs for trips up too, not only for trips "
                                        "down")
        reach = 2 if p["reach"] == 1 else 1
        after = rnd.choice([v for v in range(3, 7) if v != p["after"]])
        per = 3 if p["per"] == 2 else 2
        return [trips,
                ParamChange("reach", reach, f"The trips that waiting passengers may walk are now those of at most "
                                            f"{floors_text(reach)}, instead of {floors_text(p['reach'])}"),
                ParamChange("after", after, f"A waiting passenger who may walk now takes the stairs when its wait at "
                                            f"its floor reaches {ticks_text(after)}, instead of "
                                            f"{ticks_text(p['after'])}"),
                ParamChange("per", per, per_summary(p, per))]

    def section(self, spec, p):
        direction = " and its direction is `DOWN`" if p["trips"] == "DOWN" else ""
        after = ["In the tally step, after the wait times grow"]
        if spec.has("patience"):
            after.append(" and after the passengers whose patience has run out have given up (see Patience)")
        return (f"The trip of a waiting passenger is the distance between the floor where it waits and its "
                f"destination. A waiting passenger may walk when its trip is at most {floors_text(p['reach'])}"
                f"{direction}. A waiting passenger's wait at its floor is the number of tally steps, the current one "
                "included, in which it has waited at that floor since it last began to wait.\n\n"
                + "".join(after) + ", every waiting passenger who may walk and whose wait at its floor is at least "
                f"{p['after']} takes the stairs, one after another in the order of their waiting numbers, "
                "the smallest first: the simulator writes `WALK <passenger> <floor>`, with the floor where it waits, "
                "and the passenger leaves the waiting line, so that its hall call goes off when it was the last "
                "passenger of the call (see Hall calls), and enters the state `WALKING`.\n\n"
                f"{walk_text(p)} A passenger who takes the stairs at tick t for a walk of k ticks arrives at its "
                "destination at tick t + k, at the end of the motion step, after the cars: the simulator writes "
                "`ARRIVE <passenger> <floor>`, with its destination, and the passenger enters the state `DONE`"
                + arrive_exceptions(spec) + ". "
                "Passengers who arrive at the same tick do so one after another in the order in which they were "
                "created. A walking passenger neither waits nor rides: its wait time and its ride time do not grow "
                "while it walks. It has not terminated, so the simulation does not end while it walks (see Ticks).")

    def events(self, spec, p):
        return [Event("WALK", "passenger, floor", "The passenger left the waiting line of the floor to take the "
                                                  "stairs."),
                Event("ARRIVE", "passenger, floor", "The passenger arrived at the floor by the stairs.")]

    def states(self, spec, p):
        return [("WALKING", "it walks to its destination by the stairs")]

    def step_notes(self, spec, p):
        return {"MOTION": ["Then the passengers whose walk ends at tick t arrive (see Stairs)."],
                "TALLY": ["Then waiting passengers who have waited long enough take the stairs (see Stairs)."]}

    def passenger_fields(self, spec, p):
        return ["`<walked>` is the number of floors that the passenger walked by the stairs: the sum of the trips "
                "of its walks, 0 when it never took the stairs; a walk counts from its `WALK` event on, also when "
                "the passenger is still walking at the end"]

    def shape_calls(self, gen, p, focus):
        for call in gen.calls:
            if gen.chance(0.5 if focus else 0.15):
                k = gen.rnd.randint(1, p["reach"] + 1)  # sometimes a floor too far
                floors = [f for f in (call.origin - k, call.origin + k) if 0 <= f < gen.spec.floors]
                call.dest = gen.rnd.choice(floors)
