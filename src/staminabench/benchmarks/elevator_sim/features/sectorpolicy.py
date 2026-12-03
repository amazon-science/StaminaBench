"""Sectorpolicy, the dispatch policy SECTOR (see engine/features/sectorpolicy.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

RANKS = ("NEAREST", "LEAST")
POSITIONS = ("FLOOR", "NEXT")


def sector_floors(spec, k: int) -> list:
    return [f for f in range(spec.floors) if f * spec.cars // spec.floors == k]


def floors_text(floors: list) -> str:
    if len(floors) == 1:
        return f"floor {floors[0]}"
    if len(floors) == 2:
        return f"floors {floors[0]} and {floors[1]}"
    return f"floors {floors[0]} to {floors[-1]}"


def sectors_text(spec) -> str:
    n, floors = spec.cars, spec.floors
    parts = and_list([f"sector {k} holds {floors_text(sector_floors(spec, k))}" for k in range(n)])
    return (f"The floors of the building are split into {n} sectors, as many as the elevator group has cars, numbered "
            f"from 0: floor f is in sector ⌊f × {n} / {floors}⌋, where {n} is the number of cars and {floors} the "
            f"number of floors. So {parts}. The sector of a hall call is the sector of its floor.")


def position_text(spec, p) -> str:
    from staminabench.benchmarks.elevator_sim.describe import floor_of_car
    if p["position"] == "FLOOR":
        text = f"Every car has a position, which is its floor. {floor_of_car()}"
    else:
        text = ("Every car has a position, a floor. The position of a car that is `MOVING` is the next floor that it "
                "reaches in its direction: the floor above its floor when its direction is `UP`, and the floor below "
                "it when its direction is `DOWN`, where the floor of a moving car is the floor that it last reached "
                "or departed from. The position of a car in any other state is its floor, the floor where it is.")
    if spec.has("breakdowns"):
        text += (" A broken car is not `MOVING`, even when it broke down between two floors: its position is the "
                 "floor that it keeps while it is broken (see Breakdowns).")
    return text


class SectorpolicyDef(FeatureDef):
    NAME = "sectorpolicy"
    TITLE = "Sectors"
    POLICIES = ("SECTOR",)
    ADDED = ("A new dispatch policy, `SECTOR`, which gives a hall call to a car in the sector of its floor when it "
             "can, is added and is now in force")

    def sample_params(self, spec, rnd):
        return {"rank": rnd.choice(RANKS), "position": rnd.choice(POSITIONS)}

    def param_changes(self, spec, p, rnd):
        position = ("The position of a moving car is now the next floor that it reaches, instead of its floor"
                    if p["position"] == "FLOOR" else
                    "The position of a moving car is now its floor, instead of the next floor that it reaches")
        changes = [ParamChange("position", "NEXT" if p["position"] == "FLOOR" else "FLOOR", position)]
        if spec.policy == "SECTOR":
            rank = ("Under the policy `SECTOR`, the cars in the sector of a call now come in the order of their "
                    "calls, the fewest first, and then by distance" if p["rank"] == "NEAREST" else
                    "Under the policy `SECTOR`, the cars in the sector of a call now come by distance only, the "
                    "nearest first")
            changes.append(ParamChange("rank", "LEAST" if p["rank"] == "NEAREST" else "NEAREST", rank))
        return changes

    def section(self, spec, p):
        return (f"{sectors_text(spec)}\n\n{position_text(spec, p)} The sector of a car is the sector of its position, "
                "and the car is in the sector of a call when its sector is the sector of the call. The distance of a "
                "car to a floor is the distance between its position and that floor.\n\n"
                "Every car has a sector count, which is 0 at tick 0. Each time a hall call is assigned to a car, "
                "whatever rule of any section assigns it, the sector count of the car grows by 1 when the car is in "
                "the sector of the call at the moment of the `ASSIGN` event.")

    def policy_text(self, spec, p):
        from staminabench.benchmarks.elevator_sim.describe import ties_text
        if p["rank"] == "NEAREST":
            inside = "the one of those cars with the smallest distance to the floor of the call"
        else:
            inside = ("the one of those cars with the fewest calls, counting the calls assigned earlier in the same "
                      "step, and among those with equally few calls, to the one with the smallest distance to the "
                      "floor of the call")
        return ("The dispatch policy is `SECTOR`, which uses the sectors, the positions and the distances of the "
                "section Sectors. When at least one of the cars that the policy picks from is in the sector of the "
                f"call, the call goes to {inside}. Otherwise, the call goes to the car with the smallest distance to "
                "the floor of the call. The positions are those that the cars have at the moment when the call is "
                f"assigned. {ties_text(spec)}")

    def car_fields(self, spec, p):
        return ["`<insector>` is the sector count of the car at the end (see Sectors)"]

    def shape_calls(self, gen, p, focus):
        if focus:
            for call in gen.calls:
                if gen.chance(0.4):
                    call.origin = gen.floor()
                    call.dest = gen.other_floor(call.origin)
