"""Zones (see engine/features/zones.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

MODES = ("STRICT", "PREFER")
ORDERS = ("UP", "DOWN")


def zone_floors(spec, p, k: int) -> range:
    """The floors other than the lobby of the zone of the k-th car in car order."""
    n, top = spec.cars, spec.top()
    size = top // n
    part = k if p["order"] == "UP" else n - 1 - k
    last = top if part == n - 1 else (part + 1) * size
    return range(part * size + 1, last + 1)


def zone_text(spec, p, k: int) -> str:
    floors = zone_floors(spec, p, k)
    if len(floors) == 1:
        others = f"floor {floors[0]}"
    elif len(floors) == 2:
        others = f"floors {floors[0]} and {floors[1]}"
    else:
        others = f"floors {floors[0]} to {floors[-1]}"
    return f"the zone of car {spec.car_names()[k]} is the lobby and {others}"


def split_text(spec, p) -> str:
    n, top = spec.cars, spec.top()
    size, rest = top // n, top % n
    parts = (f"The floors 1 to {top} are split into {n} parts of {size} floor{'s' if size > 1 else ''} each, one "
             "above the other")
    if rest:
        parts += f", and the highest part also gets the {rest} floor{'s' if rest > 1 else ''} left over at the top"
    order = ("car A gets the lowest part, and each next car in car order the part above" if p["order"] == "UP" else
             "car A gets the highest part, and each next car in car order the part below")
    zones = and_list([zone_text(spec, p, k) for k in range(n)])
    return f"{parts}. The lobby is in the zone of every car, and {order}: {zones}."


def rule_text(spec, p) -> str:
    if p["mode"] == "STRICT":
        text = ("In the assignment step, a car can take a hall call only when the floor of the call is in its zone. "
                "A call whose floor is in the zone of no car that can take it stays assigned to no car.")
        if spec.has("express"):
            text += (" When the zone of the express car holds the floor of a call that the express car cannot take "
                     "by the rules of Express, the floor counts as in the zone of every car for that call.")
        return text
    return ("In the assignment step, when at least one of the cars that can take a hall call has the floor of the "
            "call in its zone and is `IDLE`, the dispatch policy picks the car of the call among the cars that can "
            "take the call and whose zone holds its floor, as if they were the only cars that can take it. "
            "Otherwise, the policy picks among all the cars that can take the call. Whether a car is `IDLE` is "
            "decided at the moment when the call is assigned.")


class ZonesDef(FeatureDef):
    NAME = "zones"
    TITLE = "Zones"
    ADDED = "Each car now has a zone of floors, which steers the dispatch of hall calls"
    RESTRICTS_CARS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        mode = "PREFER" if p["mode"] == "STRICT" else "STRICT"
        summary = ("A car can now take only the hall calls of the floors of its zone" if mode == "STRICT" else
                   "A hall call now goes to the cars of its zone only while one of them is idle, and to any car "
                   "otherwise")
        order = "DOWN" if p["order"] == "UP" else "UP"
        where = "highest" if order == "DOWN" else "lowest"
        return [ParamChange("mode", mode, summary),
                ParamChange("order", order, f"Car A now has the {where} zone, and the next cars in car order the "
                                            f"zones {'below' if order == 'DOWN' else 'above'} it")]

    def section(self, spec, p):
        homing = (", apart from the rule of Homing on the floor where a car goes home (see Homing)"
                  if spec.has("homing") else "")
        return (f"Each car has a zone, a set of floors. {split_text(spec, p)}\n\n{rule_text(spec, p)} Zones change "
                f"nothing else{homing}: they do not change where a car stops, who may board it or where its riders "
                "go.")

    def order_rules(self, spec, p):
        if p["mode"] == "STRICT":
            also = (", or of the floors that count as in its zone by the rules of Zones" if spec.has("express")
                    else "")
            return [f"A car can take only the hall calls of the floors of its zone{also} (see Zones)."]
        return ["When at least one of the cars that can take a call is `IDLE` and has the floor of the call in its "
                "zone, the policy picks among the cars that can take the call and whose zone holds its floor, `IDLE` "
                "or not (see Zones)."]
