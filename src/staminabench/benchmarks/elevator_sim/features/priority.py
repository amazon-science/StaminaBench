"""Priority (see engine/features/priority.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.repress import own_rules
from staminabench.benchmarks.elevator_sim.texts import later_groups

FLOORS = ("LOBBY", "ENDS")
PICKS = ("POLICY", "NEAREST")
OTHERS = ("ANY", "LAST")


def nearest_tie(spec) -> str:
    if spec.ties == "ORDER":
        return "Among equally near cars, the first in car order gets it."
    return ("Among equally near cars, an idle car comes before a car that is not idle, and among cars that are both "
            "idle or both not idle, the first in car order gets it.")


def priority_calls(spec, p) -> str:
    if p["floors"] == "LOBBY":
        return "the `UP` call of the lobby"
    return f"the `UP` call of the lobby and the `DOWN` call of floor {spec.top()}"


class PriorityDef(FeatureDef):
    NAME = "priority"
    TITLE = "Priority"
    ADDED = "The hall calls of priority floors now come first in the assignment step"

    def sample_params(self, spec, rnd):
        return {"floors": rnd.choice(FLOORS), "pick": rnd.choice(PICKS),
                "others": "LAST" if rnd.random() < 0.6 else "ANY"}

    def param_changes(self, spec, p, rnd):
        floors = ("The top floor is now a priority floor besides the lobby" if p["floors"] == "LOBBY" else
                  "The top floor is no longer a priority floor: only the lobby is")
        pick = ("A priority call now goes to the nearest car whatever the dispatch policy" if p["pick"] == "POLICY"
                else "A priority call now goes to a car by the dispatch policy, as the other calls do")
        others = ("A car with a priority call now takes another call only when every car that could take it has a "
                  "priority call" if p["others"] == "ANY" else
                  "A car with a priority call now takes the other calls as any car does")
        return [ParamChange("floors", "ENDS" if p["floors"] == "LOBBY" else "LOBBY", floors),
                ParamChange("pick", "NEAREST" if p["pick"] == "POLICY" else "POLICY", pick),
                ParamChange("others", "LAST" if p["others"] == "ANY" else "ANY", others)]

    def section(self, spec, p):
        floors = ("The lobby is the priority floor" if p["floors"] == "LOBBY" else
                  f"The lobby and the top floor, floor {spec.top()}, are the priority floors")
        return (f"{floors}. A priority call is a hall call of a priority floor: {priority_calls(spec, p)}. A car has a "
                "priority call when one of its calls is a priority call. The rules of the Dispatch policy section say "
                "how the priority calls are assigned and how they change the assignment of the other calls.")

    def order_rules(self, spec, p):
        rules = ["The priority calls (see Priority) with no car are assigned before the other calls with no car; "
                 "within each of the two groups, the calls keep the order that the rules above give."
                 + later_groups(spec, "priority")]
        if p["pick"] == "NEAREST":
            # the engine ranks by sim.distance, the floor of the car, whatever distance the policy uses
            floor = ("" if spec.policy in ("NEAREST", "LEAST") else
                     " The floor of a car is the floor where it is, or, while it moves, the floor that it last reached "
                     "or departed from"
                     + (", whatever its position in the section Sectors" if spec.policy == "SECTOR" else "") + ".")
            rule = ("A priority call is not assigned by the dispatch policy: it goes to the car whose floor is nearest "
                    "to the floor of the call among the cars that the policy would pick from by the rules of this "
                    f"section.{floor} {nearest_tie(spec)}")
            if spec.policy == "ROUND":
                rule += " Such an assignment does not count as a call assigned by the policy `ROUND`."
            rules.append(rule)
        else:
            rules.append("A priority call goes to the car that the dispatch policy picks, as any other call."
                         + own_rules(spec, "priority call"))
        if p["others"] == "LAST":
            rules.append("A call that is not a priority call goes to a car that has no priority call when it can: the "
                         "policy picks among those of the cars it would pick from by the rules above that have no "
                         "priority call, and among all of them when each of them has a priority call. A call assigned "
                         "earlier in the same step counts, so that a car that has just got a priority call has one.")
        else:
            rules.append("A car that has a priority call takes the other calls as any other car does.")
        return rules

    def report_lines(self, spec, p):
        return ["`PRIORITY <n>`, where n is the number of `ASSIGN` events of priority calls."]

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        top = gen.spec.top()
        for call in gen.calls:
            r = gen.rnd.random()
            if r < 0.3:
                call.origin, call.dest = 0, gen.other_floor(0)
            elif r < 0.45 and p["floors"] == "ENDS":
                call.origin, call.dest = top, gen.other_floor(top)
