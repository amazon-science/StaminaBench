"""Wrongway (see engine/features/wrongway.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

MODES = ("ALWAYS", "TIRED")


class WrongwayDef(FeatureDef):
    NAME = "wrongway"
    TITLE = "Wrong way"
    ADDED = ("A waiting passenger can now board a car that goes the other way when nobody waits in the car's "
             "direction")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES), "after": rnd.randint(3, 6)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "ALWAYS":
            return [ParamChange("mode", "TIRED", f"Only a passenger who has waited at its floor for at least "
                                                 f"{p['after']} ticks now boards a car the wrong way")]
        after = rnd.choice([v for v in range(2, 8) if v != p["after"]])
        return [ParamChange("mode", "ALWAYS", "Every waiting passenger now may board a car the wrong way, however "
                                              "long it has waited"),
                ParamChange("after", after, f"A passenger now boards a car the wrong way once it has waited at its "
                                            f"floor for {after} ticks instead of {p['after']}")]

    def section(self, spec, p):
        who = "the passengers who wait at its floor in the opposite direction and who may board it"
        if p["mode"] == "TIRED":
            who = (f"the passengers who wait at its floor in the opposite direction, who may board it and whose wait "
                   f"at the floor is at least {p['after']}")
        order = ["VIP" if spec.has("vip") and spec.param("vip", "mode") == "FIRST" else "",
                 "Line order" if spec.has("lineorder") else ""]
        see = and_list(["Cars"] + [o for o in order if o])
        text = [
            "In a doors step in which a car is open, after it took a direction by the rules of Cars, when no "
            "passenger who waits at its floor in its direction may board it, " + who + " board it the wrong way: "
            f"they try to board it one by one, in the order in which passengers try to board (see {see}), by the "
            "same rules on room as the passengers in its direction. Whether a passenger in its direction may board "
            "the car is decided once, at the start of the boarding of the car in that doors step: when such a "
            "passenger waits there, nobody boards the car the wrong way in that step, even when no passenger in "
            "its direction boards it.",
            "For each passenger who boards the wrong way, the simulator writes `BOARD <passenger> <car>` and right "
            "after it `WRONGWAY <passenger> <car>`"
            + (", before any other event of that boarding: when the boarding also makes the simulator write a "
               "`SERVED` event (see Call log), that event comes right after the `WRONGWAY` event"
               if spec.has("callog") else "")
            + ". The passenger leaves the waiting line and becomes a rider of the "
            "car, as for any boarding, and when it was the last passenger of its hall call, the call of its floor in "
            "the opposite direction of the car, the call goes off. Its destination is one of the stops of the car at "
            "once, and the car takes its directions and its stops by the rules of Cars and Ticks, as for any rider: "
            "it goes on in its direction while it has work beyond its floor in that direction, so that the passenger "
            "rides away from its destination until the car turns.",
            "Passengers who could board the wrong way do not make a car stop, open or take a direction, and they "
            "change no rule on hall calls. A car whose direction is `NONE` in the doors step takes the direction of "
            "a passenger who may board it (see Cars), so nobody boards it the wrong way.",
        ]
        text.append("A rider who boarded the wrong way is a wrong-way rider until it alights or terminates. When a "
                    "car that has a wrong-way rider closes its door, right after its `CLOSE` event and after its "
                    "calls of that floor lose it when they do (see Cars), when its direction is not `NONE`, it has no "
                    "work beyond its floor in its direction and it has work beyond its floor in the opposite "
                    "direction, its direction becomes the opposite direction, with no event. So it does not open its "
                    "door again for its calls of that floor, which its riders may keep others from boarding: it "
                    "turns and delivers its riders first.")
        if p["mode"] == "TIRED":
            text.append("The wait at the floor of a waiting passenger is the number of tally steps in which it has "
                        "waited at that floor since it last began to wait; it is 0 each time it begins to wait.")
        if spec.has("boardtime"):
            text.append("The passengers who board the wrong way count toward the rate of Boardtime, and the "
                        "passengers who wait in the opposite direction of the car are not passengers who wait in "
                        "its direction for the rule of Boardtime on a cut boarding (see Boardtime).")
        text.append("A rider rides away from its destination each time its car, moving, reaches a floor that is "
                    "farther from the rider's destination than the floor that the car reached or departed from just "
                    "before. This is counted for every rider of the car at the moment when the car reaches the floor, "
                    "before it stops there or goes on, with the destination that the rider has at that moment.")
        return "\n\n".join([text[0], text[1], " ".join(text[2:-1]), text[-1]])

    def events(self, spec, p):
        return [Event("WRONGWAY", "passenger, car", "The passenger boarded the car, which goes the other way.")]

    def door_rules(self, spec, p):
        return ["A car with a rider who boarded the wrong way can turn as it closes its door (see Wrong way)."]

    def boarding_rules(self, spec, p):
        return ["When no passenger in its direction may board it, passengers in the opposite direction may board it "
                "the wrong way (see Wrong way)."]

    def passenger_fields(self, spec, p):
        return ["`<away>` is the number of floors that the passenger rode away from its destination (see Wrong way)"]
