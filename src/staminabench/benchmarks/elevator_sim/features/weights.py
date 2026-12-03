"""Weights (see engine/features/weights.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange

MODES = ("SKIP", "STOP")
LIMITS = (200, 240, 280)


def mode_text(p) -> str:
    if p["mode"] == "SKIP":
        return ("A passenger who does not fit stays in the waiting line, and the passengers after it in the waiting "
                "line still try to board, each by the same rules.")
    return ("When a passenger does not fit, the boarding of that car ends for that doors step: the passengers after "
            "it in the waiting line do not try to board it, even those who would fit.")


class WeightsDef(FeatureDef):
    NAME = "weights"
    TITLE = "Weights"
    ADDED = "Passengers now have weights, and a car has a load limit besides its capacity"

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "default": rnd.choice((60, 70, 80)), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        new = "STOP" if p["mode"] == "SKIP" else "SKIP"
        summary = ("When a passenger does not fit into a car, the boarding of that car now ends for that doors step"
                   if new == "STOP" else
                   "When a passenger does not fit into a car, the passengers after it now still try to board")
        limit = rnd.choice([v for v in LIMITS if v != p["limit"]])
        return [ParamChange("mode", new, summary),
                ParamChange("limit", limit, f"The load limit of a car is now {limit} kg instead of {p['limit']} kg")]

    def section(self, spec, p):
        return (f"Every passenger has a weight in kg: the value of the key `kg` of its CALL command, or {p['default']} "
                "when the command has no such key. The load of a car is the sum of the weights of its riders, and "
                f"its load limit is {p['limit']} kg.\n\n"
                "A waiting passenger who tries to board a car boards it only when it fits: when the load of the car "
                "plus the weight of the passenger is at most the load limit, besides the rule on the number of "
                f"riders (see Cars). {mode_text(p)} The rules of the other sections that speak of a car with fewer "
                f"than {spec.capacity} riders, or of a car that has room, do not look at its load.")

    def call_keys(self, spec, p):
        return [("kg=<weight>", "The key `kg`, when present, is the weight of the passenger in kg, from 30 to 150 "
                                "(see Weights).")]

    def boarding_rules(self, spec, p):
        return ["A passenger also boards only when it fits by its weight (see Weights)."]

    def car_fields(self, spec, p):
        return ["`<load>` is the load of the car at the end, in kg", "`<peak>` is the largest load that the car had "
                "right after a `BOARD` event, or 0 when no passenger boarded it"]

    def call_fields(self, gen, p, name, focus):
        if gen.chance(0.8 if focus else 0.5):
            return [f"kg={gen.rnd.randrange(40, 130, 10)}"]
        return []
