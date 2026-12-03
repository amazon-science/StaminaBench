"""Fire (see engine/features/fire.py)."""

from staminabench.benchmarks.elevator_sim.features.base import LEFT_STATE, Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.service import arrival_text
from staminabench.benchmarks.elevator_sim.texts import and_list

FLOORS = ("LOBBY", "TOP")
RIDERS = ("LEAVE", "WAIT")


def recall_floor(spec, p) -> str:
    return "the lobby, floor 0" if p["floor"] == "LOBBY" else f"the top floor, floor {spec.top()}"


def toward(p) -> str:
    return "DOWN" if p["floor"] == "LOBBY" else "UP"


class FireDef(FeatureDef):
    NAME = "fire"
    TITLE = "Fire"
    ADDED = ("Fire service can now start and end with the new commands FIRE and CLEAR: it sends every car to the "
             "recall floor")
    RESTRICTS_CARS = True
    RESTRICTS_BOARDING = True

    def sample_params(self, spec, rnd):
        return {"floor": rnd.choice(FLOORS), "riders": rnd.choice(RIDERS)}

    def param_changes(self, spec, p, rnd):
        floor = ParamChange("floor", "TOP", "The recall floor of fire service is now the top floor instead of the "
                                            "lobby") if p["floor"] == "LOBBY" else \
            ParamChange("floor", "LOBBY", "The recall floor of fire service is now the lobby instead of the top floor")
        riders = ParamChange("riders", "WAIT", "The riders of a car that reaches the recall floor in fire service now "
                                               "wait there, instead of leaving the building") \
            if p["riders"] == "LEAVE" else \
            ParamChange("riders", "LEAVE", "The riders of a car that reaches the recall floor in fire service now "
                                           "leave the building, instead of waiting there")
        return [floor, riders]

    def section(self, spec, p):
        service = spec.has("service")
        head = ("A FIRE command starts fire service, and a CLEAR command ends it. A FIRE command while fire service "
                "is on and a CLEAR command while it is off do nothing, and the simulator writes nothing for them.")
        recall = (f"The recall floor is {recall_floor(spec, p)}. The direction toward the recall floor is "
                  f"`{toward(p)}`, and the other direction is away from it. During fire service, every car is under "
                  "recall" + (", except a car that is going out of service or is out of service (see Service)"
                              if service else "")
                  + ". A car under recall goes to the recall floor without stopping for calls or riders (see Cars "
                  "and Ticks)." + (" But an idle car under recall away from the recall floor, one of whose riders "
                                   "has its floor as its destination, opens its door there in the departure step, as "
                                   "the rule of that step on such a car comes before the rule on cars under recall "
                                   "(see Ticks); it departs toward the recall floor after it has closed its door."
                                   if spec.has("redirect") else ""))
        if spec.has("doortime"):
            close = ("begins to close its door at once, one by one in car order, by the rules of Doortime: the "
                     "simulator writes `CLOSING <car> <floor>`, and the `CLOSE` event of the car comes only at the end "
                     "of its closing ticks. A car under recall that is `OPENING` or `CLOSING` at the FIRE command goes "
                     "on opening or closing by the rules of Doortime.")
        else:
            close = "closes its door at once, one by one in car order, with its `CLOSE` event."
        start = ("When a FIRE command starts fire service, the simulator writes `FIRE`, and every hall call that is "
                 f"assigned to a car loses its car. Then every car under recall that is `OPEN` {close} During fire "
                 "service, passengers begin to wait and wait at floors as usual"
                 + (", and their patience counts grow as usual" if spec.has("patience") else "") + ".")
        pending = spec.has("cancel") and spec.param("cancel", "riders") == "NEXT"
        if p["riders"] == "LEAVE":
            riders = ("Its riders whose destination is the recall floor alight as usual (see Cars)"
                      + (", and so does a rider whose cancel is pending, who is then cancelled when the recall floor "
                         "is not its destination (see Cancel)" if pending else "")
                      + ". Then each other rider, one by one in boarding order, leaves the car and the building: the simulator writes "
                      "`EVACUATE <passenger> <car>`, and the passenger leaves the car and terminates in the state "
                      "`LEFT`.")
        else:
            riders = ("Every rider alights, one by one in boarding order, not only those whose destination is the "
                      "recall floor: the simulator writes `ALIGHT <passenger> <car>` for each. A rider whose "
                      f"destination is the recall floor {arrival_text(spec)}; any other rider begins to wait at the "
                      "recall floor, as a passenger who has just arrived there (see Passengers), right after its "
                      "`ALIGHT` event.")
            if pending:
                riders += (" A rider whose cancel is pending and whose destination is not the recall floor is "
                           "cancelled right after its `ALIGHT` event instead of waiting (see Cancel).")
        no_longer = ("when it closes its door or is no longer under recall" if service else "when it closes its door")
        park = ("A car under recall that opens its door at the recall floor takes the direction `NONE`, whatever the "
                f"rules of Cars give. {riders} Then the simulator writes `RECALL <car> <floor>`, and the car is "
                "parked: it stays `OPEN`, and in a doors step in which its open ticks reach 0, it does not close its "
                f"door, and its open ticks become 1 instead. A car is no longer parked {no_longer}, and no car is "
                "parked after fire service ends.")
        if spec.has("doortime") and spec.has("holddoor"):  # Doortime.reopen calls none of the hooks of Fire
            park += (" A `CLOSING` car under recall that a HOLD command makes reopen (see Holddoor) writes no `OPEN` "
                     "event (see Doortime), so it does not open its door for these rules, also at the recall floor: "
                     "it keeps its direction and its riders, it writes no `RECALL` event and is not parked, and as "
                     "no passenger may board it, it closes its door by the rules of Cars and of the other sections. "
                     "At the recall floor, it is parked only when it opens its door there again after its `CLOSE` "
                     "event.")
        if spec.has("nudging"):
            park += (" A parked car still nudges by the rules of Nudging, as a car whose door has been open too long: "
                     "it is then no longer parked, and it closes its door. Once it has closed its door, as a car under "
                     "recall that is idle at the recall floor, it opens its door again by the rules of the departure "
                     "step (see Ticks), takes the direction `NONE` and is parked again, with a new `RECALL` event.")
            if spec.has("doortime") and spec.has("holddoor"):
                park += (" A car that nudges is no longer parked from its `NUDGE` event on, while it is `CLOSING` "
                         "too (see Doortime). When a HOLD command makes it reopen before its `CLOSE` event (see "
                         "Holddoor), it is an open car under recall that is not parked: the rule above on the open "
                         "ticks of a parked car does not apply to it, and it closes its door by the rules of Cars and "
                         "of the other sections. It is parked again only when it opens its door again after its "
                         "`CLOSE` event.")
        parts = [head, recall, start, park]
        if spec.has("breakdowns"):
            parts.append("A broken car is under recall too, and the recall floor is one of its stops (see Cars), but "
                         "the other rules on cars under recall act on it only from its repair on (see Breakdowns): it "
                         "does not close its door at the FIRE command, and once "
                         "repaired, a car that is `OPEN` and not parked closes its door when its open ticks reach 0, "
                         "as no passenger may board it. A parked car that breaks down stays parked.")
        parts.append("When a CLEAR command ends fire service, the simulator writes `CLEAR`, and every car that is "
                     "parked gets open ticks as a car that opens (see Cars)" + (", also when it is broken" if
                                                                               spec.has("breakdowns") else "")
                     + ": it is an ordinary open car again, and passengers may board it from the next doors step on"
                     # Fire.can_board only lifts its own rule: the other can_board hooks still act on the car
                     + (" as any open car, by the rules of Cars and of the other sections on who may board a car"
                        + (", so that no passenger boards it while a quake lasts, as the rules of the quake act on it "
                           "from then on (see Earthquake)" if spec.has("earthquake") else "")
                        if any(spec.has(n) for n in ("earthquake", "express", "floorclose", "maintenance",
                                                     "transfers", "walkin")) else "") + ". "
                     "No car is under recall any longer, and the recall floor is no longer one of the stops of the "
                     "cars.")
        return "\n\n".join(parts)

    def commands(self, spec, p):
        return ["`FIRE at=<tick>` starts fire service (see Fire).", "`CLEAR at=<tick>` ends fire service (see Fire)."]

    def events(self, spec, p):
        events = [Event("FIRE", "none", "Fire service started."),
                  Event("CLEAR", "none", "Fire service ended."),
                  Event("RECALL", "car, floor", "The car was parked at the floor, the recall floor.")]
        if p["riders"] == "LEAVE":
            events.append(Event("EVACUATE", "passenger, car", "The passenger left the car and the building at the "
                                                              "recall floor."))
        return events

    def states(self, spec, p):
        return [LEFT_STATE] if p["riders"] == "LEAVE" else []

    def order_rules(self, spec, p):
        return ["During fire service, no car can take a hall call (see Fire)."]

    def stops_text(self, spec, p):
        return ["the recall floor when the car is under recall (see Fire)"]

    def stop_rules(self, spec, p):
        passing = " (see Passing)" if spec.has("passing") else ""
        others = []
        if spec.has("express"):
            others.append("the express car at a floor that it does not serve (see Express)")
        if spec.has("vip") and spec.param("vip", "mode") == "EXPRESS":
            others.append("a car with a VIP rider (see VIP)")
        if spec.has("floorclose"):
            others.append("a car at a closed floor (see Closed floors)")
        also = f" This holds also for {and_list(others)}." if others else ""
        return ["A moving car under recall (see Fire) does not look at these reasons. When the floor that it reaches is "
                f"the recall floor, it stops there and opens its door.{also} When it reaches another floor while it moves "
                "toward the recall floor, it goes on toward the next floor. When it reaches another floor while it "
                "moves away from the recall floor, it turns back without stopping: its direction becomes the "
                "direction toward the recall floor, with no event for the turn, and it goes on past that floor "
                "toward the next floor in its new direction, as any car that goes on past the floor that it "
                f"reaches{passing}."]

    def boarding_rules(self, spec, p):
        return ["No passenger may board a car under recall (see Fire)."]

    def alight_rules(self, spec, p):
        if p["riders"] == "WAIT":
            return ["When a car under recall opens its door at the recall floor, all its riders alight, also those "
                    "whose destination is another floor (see Fire)."]
        return ["When a car under recall opens its door at the recall floor, its riders who do not alight leave the "
                "car and the building (see Fire)."]

    def departure_rules(self, spec, p):
        return ["A car under recall (see Fire) opens its door at its floor when that is the recall floor, and "
                "otherwise departs toward the recall floor."]

    def report_lines(self, spec, p):
        return ["`FIRETIME <n>`, where n is the number of ticks at whose tally step fire service was on."]

    def extra_commands(self, gen, p, focus):
        commands = []
        tick = 0
        for _ in range(gen.rnd.randint(1, 2) if focus else (1 if gen.chance(0.3) else 0)):
            start = tick + gen.rnd.randint(1, 15)
            end = start + gen.rnd.randint(2, 12)
            commands += [(start, f"FIRE at={start}"), (end, f"CLEAR at={end}")]
            if gen.chance(0.15):  # a FIRE command during fire service does nothing
                again = gen.rnd.randint(start, end - 1)
                commands.append((again, f"FIRE at={again}"))
            tick = end + 1
        if commands and gen.chance(0.1):  # a CLEAR command before fire service does nothing
            first = commands[0][0]
            commands.append((first - 1, f"CLEAR at={first - 1}"))
        return commands
