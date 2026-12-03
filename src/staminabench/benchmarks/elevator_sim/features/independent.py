"""Independent (see engine/features/independent.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

BOARD = ("ALL", "ONE")


class IndependentDef(FeatureDef):
    NAME = "independent"
    TITLE = "Independent service"
    ADDED = "Cars can now be switched to independent service and back with the new command INDEP"
    RESTRICTS_CARS = True

    def sample_params(self, spec, rnd):
        return {"board": rnd.choice(BOARD)}

    def param_changes(self, spec, p, rnd):
        if p["board"] == "ALL":
            return [ParamChange("board", "ONE", "A car in independent service now carries one rider at a time")]
        return [ParamChange("board", "ALL", "A car in independent service now carries as many riders as other cars, "
                                            "instead of one at a time")]

    def section(self, spec, p):
        head = ("An INDEP command switches a car between group service and independent service; every car is in "
                "group service at tick 0. When the elevator group has no car of that letter, the simulator writes "
                "`INDEP_FAILED <car>`, and nothing else happens. When the car is in group service, it enters "
                "independent service: the simulator writes `INDEP <car> ON`, and each of the calls of the car loses "
                "its car. When it is in independent service, it goes back to group service: the simulator writes "
                "`INDEP <car> OFF`, and the rules on independent cars no longer apply to it.")
        others = []
        if spec.has("service"):
            others.append("going out of service or out of service (see Service)")
        if spec.has("fire"):
            others.append("under recall (see Fire)")
        if spec.has("maintenance"):
            others.append("due for maintenance (see Maintenance)")
        what = "A car in independent service is an independent car, whatever its state"
        if others:
            what += (f", except while it is {and_list(others, 'or')}: then the rules on independent cars do not "
                     "apply to it, and it follows the rules of those sections")
        what += "."
        quake = ", also while a quake lasts (see Earthquake)" if spec.has("earthquake") else ""
        # Earthquake.on_reach comes before Independent.passes in the engine.
        shaken = (", but while a quake lasts, it stops at the next floor that it reaches, as every moving car does "
                  "(see Earthquake)" if spec.has("earthquake") else "")
        rules = (f"An independent car takes no hall call and stops only at the destinations of its riders (see "
                 f"Cars){shaken}. "
                 "When it is idle with no riders, it opens its door at its floor in the departure step (see "
                 f"Ticks){quake}, and it waits there with its door open until passengers board it (see Cars). Then it "
                 "closes its door and goes to the destinations of its riders by the rules of Cars and Ticks.")
        if spec.has("nudging"):
            rules += (" Waiting with its door open does not keep an independent car with no riders from nudging (see "
                      "Nudging): it then closes its door, and as an idle independent car with no riders, it opens its "
                      "door again in the departure step.")
        direction = ("An independent car that has no riders at the moment when it takes its direction as it opens "
                     "its door, before any rider alights (see Cars), takes the direction `NONE`, whatever the rules "
                     "of Cars give and whatever rule made it open its door.")
        if spec.has("doortime"):
            direction += (" With the rules of Doortime, a car takes its direction at its `OPEN` event, when its door "
                          "is open (see Doortime): this rule holds for a car that is an independent car with no "
                          "riders at that event, also when it was not an independent car when its door began to "
                          "open, and not for a car that is no longer an independent car at that event.")
        return "\n\n".join([head, what + " " + rules, direction])

    def commands(self, spec, p):
        return ["`INDEP at=<tick> car=<car>` switches a car between group service and independent service (see "
                "Independent service)."]

    def workload_notes(self, spec, p):
        return ["The car of an INDEP command is one of the letters A, B and C, whether the elevator group has that car "
                "or not."]

    def events(self, spec, p):
        return [Event("INDEP", "car, `ON` or `OFF`", "The car entered independent service (`ON`) or went back to "
                                                    "group service (`OFF`)."),
                Event("INDEP_FAILED", "car", "An INDEP command named a car that the elevator group lacks.")]

    def order_rules(self, spec, p):
        return ["A car in independent service cannot take a hall call (see Independent service)."]

    def stop_rules(self, spec, p):
        return ["A moving independent car (see Independent service) stops and opens its door at the floor that it "
                "reaches only when the floor is the destination of one of its riders, whatever the other reasons "
                "to stop."]

    def door_rules(self, spec, p):
        return ["In a doors step in which the open ticks of an independent car reach 0 and it has no riders after "
                "the boarding, it does not close its door: it stays open, and its open ticks become 1 instead (see "
                "Independent service)."]

    def boarding_rules(self, spec, p):
        if p["board"] == "ONE":
            return ["A passenger has room in an independent car only when the car has no riders, so that at most one "
                    "passenger boards it in a doors step (see Independent service). This is a rule on room, not on "
                    "who may board: a passenger who waits at the floor of an independent car that has riders still "
                    "may board it, for every rule that speaks of a passenger who may board a car, but it has no room "
                    "in it."]
        return []

    def departure_rules(self, spec, p):
        return ["An independent car that has no riders opens its door at its floor, and the section Independent "
                "service gives the direction that it takes when its door opens."]

    def car_fields(self, spec, p):
        return ["`<indep>` is the number of `BOARD` events of the car while it was in independent service"]

    def extra_commands(self, gen, p, focus):
        commands = []  # INDEP commands come in pairs, so that every car is in group service at the end
        for _ in range(gen.rnd.randint(1, 2) if focus else (1 if gen.chance(0.3) else 0)):
            car = gen.rnd.choice("ABC" if gen.chance(0.1) else gen.spec.car_names())
            on = gen.rnd.randint(0, 20)
            off = on + gen.rnd.randint(3, 15)
            commands += [(on, f"INDEP at={on} car={car}"), (off, f"INDEP at={off} car={car}")]
        return commands
