"""Parking (see engine/features/parking.py).

The module also holds the texts and the workload helper that the features of idle cars share (parking, sleep,
uppeak, nightmode).
"""

from typing import List

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.express import express_letter, served
from staminabench.benchmarks.elevator_sim.texts import and_list

FLOORS = ("LOBBY", "SPREAD")
ARRIVALS = ("HALT", "OPEN")


def on_the_way(spec) -> str:
    """How the floor that a car is sent to gives it work on its way."""
    text = ", and as the car moves, that floor gives it work beyond the floors on its way"
    if spec.stop_any:
        text += (", so that it also stops on its way for a hall call in its direction that is not its call, by the "
                 "rules of Cars")
    return text


def end_moments(spec, first: str, extra: List[str] = ()) -> str:
    """The moments at which a car that is sent to a floor is no longer sent there."""
    moments = [first, "a hall call is assigned to it", "a passenger boards it"] + list(extra)
    if spec.has("service"):
        moments.append("a SERVICE command takes it out of service, right after its `SERVICE` event")
    return "; ".join(moments)


def arrival_text(opens: bool, floor: str, who: str) -> str:
    """What a car sent to `floor` does when it reaches it, after it is no longer sent there."""
    if opens:
        return ("It then stops there and opens its door, as for a reason to stop of Cars: it takes its direction "
                "by the rules of Cars, which give `NONE` when it has no other stop, and the passengers who wait at "
                f"{floor} may board it by the rules of Cars.")
    # Not "it halts there": a car under recall goes on or opens there by the rules of Fire, and a quake or the rule of
    # Inspection can make it stop there (in the engine, Sending.stop_reason is False and the core decides).
    return (f"Reaching {floor} is no reason to stop: the car stops there, goes on or halts by the rules of Cars. As "
            f"{who} has no riders and no calls, it halts there when it has no other stop and no rule of Cars makes "
            "it stop there.")


def unless_sent(spec) -> str:
    """The exception to a stop rule of Cars by which a car stops and opens at the floor that it is sent to, or ''
    (in the engine, the hooks `passes` of Fire and Independent come before every `stop_reason`)."""
    cars = (["under recall"] if spec.has("fire") else []) + (["an independent car"] if spec.has("independent") else [])
    return f", unless it is {and_list(cars, 'or')}" if cars else ""


def not_stopping_text(spec, floor: str, sent: str, closable: bool = False) -> str:
    """The sentences of a section whose car, `sent` (such as 'parking'), stops and opens at `floor` on the cars that
    do not stop there by that rule, and on the due cars that do, or ''. `closable`: whether `floor` can be closed."""
    texts = []
    if spec.has("maintenance"):  # a car can become due while it is sent; with LOBBY, the lobby is one of its stops
        due = (f"A car that is due for maintenance (see Maintenance) stops and opens its door at {floor} by this rule "
               "too, but no passenger may board it")
        if floor != "the lobby" and spec.param("maintenance", "where") == "LOBBY":
            due += (", and as the lobby is one of its stops, the rules of Cars give it the direction `DOWN` there "
                    "when that floor is above the lobby")
        # A due car can be under recall (Fire.passes), the express car at a floor that it does not serve
        # (Express.passes) or at a closed floor (Floorclose.passes): it then passes as any other car.
        unless = (["when it is under recall"] if spec.has("fire") else []) + (
            ["when it is the express car and does not serve that floor"]
            if sent == "parking" and unserved_express_floor(spec, spec.params("parking")) else []) + (
            ["when that floor is closed"] if closable and spec.has("floorclose") else [])
        if unless:
            due += f". Like any other car, a due car does not stop at {floor} by this rule {and_list(unless, 'or')}"
        texts.append(due + ".")
    if spec.has("fire"):
        texts.append(f"A car under recall (see Fire) does not stop at {floor} by this rule: it takes the rules of "
                     "Fire there, so that it stops there only when that floor is the recall floor (see Cars).")
    if spec.has("independent"):
        texts.append(f"An independent car (see Independent service) does not stop at {floor} by this rule, as it "
                     "stops only at the destinations of its riders: as it has no riders and no other stop, it halts "
                     "there, and it then opens its door in the departure step as an independent car with no riders. "
                     f"A car that enters independent service while it is {sent} stays {sent}.")
    if closable and spec.has("floorclose"):  # Floorclose.passes comes before Sending.stop_reason in the engine
        texts.append(f"When {floor} is closed (see Closed floors), the car does not stop there by this rule: it "
                     "takes the rules of Cars on a closed floor there.")
    return " ".join(texts)


def spread_calls(gen, low: int, high: int, chance: float) -> None:
    """Delays the calls after random points by low to high ticks each, so that cars stand idle between them."""
    shift = 0
    for call in gen.calls[1:]:
        if gen.chance(chance):
            shift += gen.rnd.randint(low, high)
        call.tick += shift


def parking_floor(spec, p, k: int) -> int:
    """The parking floor of the car at position k in car order."""
    return 0 if p["floors"] == "LOBBY" else k * spec.floors // spec.cars


def unserved_express_floor(spec, p):
    """(letter, floor) of the express car when it does not serve its parking floor, or None."""
    if not spec.has("express"):
        return None
    express = spec.params("express")
    letter = express_letter(spec, express)
    floor = parking_floor(spec, p, spec.car_names().index(letter))
    return None if floor in served(spec, express) else (letter, floor)


def floors_text(spec, p) -> str:
    if p["floors"] == "LOBBY":
        return "The parking floor of every car is the lobby, floor 0."
    n = spec.cars
    pairs = [f"floor {parking_floor(spec, p, k)} for car {c}" for k, c in enumerate(spec.car_names())]
    return (f"The parking floors are spread over the building: the parking floor of the car at position k in car "
            f"order, counting from 0 for car A, is floor ⌊k × {spec.floors} / {n}⌋, where {spec.floors} is the "
            f"number of floors and {n} the number of cars: {and_list(pairs)}.")


def park_conditions(spec, p) -> List[str]:
    """The conditions under which a car with its parking count parks, as clauses."""
    conditions = [f"its parking count is {p['after']} or more", "its parking floor is not its floor"]
    if spec.has("nightmode"):
        conditions.append("it is not resting (see Night mode)")
    return conditions


class ParkingDef(FeatureDef):
    NAME = "parking"
    TITLE = "Parking"
    ADDED = "Cars that stand idle with no work now go to their parking floor"

    def sample_params(self, spec, rnd):
        return {"after": rnd.randint(2, 5), "floors": rnd.choice(FLOORS), "arrive": rnd.choice(ARRIVALS)}

    def param_changes(self, spec, p, rnd):
        floors = ("Idle cars now park at floors spread over the building, instead of at the lobby"
                  if p["floors"] == "LOBBY" else
                  "Idle cars now all park at the lobby, instead of at floors spread over the building")
        arrive = ("A parking car that reaches its parking floor now stops and opens its door there, instead of "
                  "halting" if p["arrive"] == "HALT" else
                  "A parking car that reaches its parking floor now halts there, instead of opening its door")
        after = rnd.choice([v for v in range(2, 6) if v != p["after"]])
        return [ParamChange("floors", "SPREAD" if p["floors"] == "LOBBY" else "LOBBY", floors),
                ParamChange("arrive", "OPEN" if p["arrive"] == "HALT" else "HALT", arrive),
                ParamChange("after", after, f"A car now parks when its parking count is {after} or more, instead "
                                            f"of {p['after']} or more")]

    def section(self, spec, p):
        count = ("Every car has a parking count, which is 0 at tick 0. In the tally step (see Ticks), each car in "
                 "car order takes these two rules, one after the other. First, when the car is `IDLE`, its direction "
                 "is `NONE` and it has no stops, its parking count grows by 1; otherwise its parking count becomes 0. "
                 f"Then, when {and_list(park_conditions(spec, p))}, the "
                 "car parks: the simulator writes `PARK <car> <floor>`, with its parking floor, and the car is "
                 "parking from then on. A car at its parking floor does not park, whatever its parking count.")
        parking = ("While a car is parking, its parking floor is one of its stops (see Cars). So the departure step "
                   f"sends it toward its parking floor by the rules of that step{on_the_way(spec)}. A car stops "
                   "parking, without an event, at the first of these moments: "
                   f"{end_moments(spec, 'it reaches its parking floor')}.")
        arrival = ("When a parking car reaches its parking floor in the motion step, it stops parking at once, "
                   "before the rules of Cars decide whether it stops at that floor. "
                   + arrival_text(p["arrive"] == "OPEN", "that floor", "a parking car"))
        unserved = unserved_express_floor(spec, p)
        if p["arrive"] == "OPEN" and unserved:
            car, floor = unserved
            arrival += (f" The parking floor of car {car}, floor {floor}, is a floor that the express car does not "
                        f"serve (see Express): car {car} parks there by the rules of this section, and when it reaches "
                        f"floor {floor} while parking, it stops parking and does not stop there, by the rule of "
                        "Express, so that it halts there without opening its door when it has no other stop.")
        closable = p["floors"] == "SPREAD"  # the lobby never closes
        if p["arrive"] == "OPEN" and not_stopping_text(spec, "its parking floor", "parking", closable):
            arrival += " " + not_stopping_text(spec, "its parking floor", "parking", closable)
        end = "The simulation does not end while a car is parking (see Ticks)."
        return "\n\n".join([floors_text(spec, p), count, parking, arrival + " " + end])

    def events(self, spec, p):
        return [Event("PARK", "car, floor", "The car began to park: it goes to the floor, its parking floor.")]

    def stops_text(self, spec, p):
        return ["its parking floor while it is parking (see Parking)"]

    def stop_rules(self, spec, p):
        if p["arrive"] != "OPEN":
            return []
        unless = ("; the express car does not, when it does not serve that floor (see Express)"
                  if spec.has("express") else "")
        return [f"A car that reaches its parking floor while it is parking also stops there and opens its door (see "
                f"Parking){unless_sent(spec)}{unless}."]

    def step_notes(self, spec, p):
        return {"END": [f"Besides, before tick {spec.horizon}, the simulation does not end while a car is parking "
                        "(see Parking)."],
                "TALLY": ["Then each car counts its parking count and may park (see Parking)."]}

    def car_fields(self, spec, p):
        return ["`<parks>` is the number of `PARK` events of the car"]

    def shape_calls(self, gen, p, focus):
        if focus:
            spread_calls(gen, 4, 9, 0.3)
