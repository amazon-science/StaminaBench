"""Lobbyhold (see engine/features/lobbyhold.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.crowding import counted

WHENS = ("STANDBY", "ALWAYS")
FILLS = (2, 3)
HOLDS = (2, 3, 4)


def times(n: int) -> str:
    return "once" if n == 1 else f"{n} times"


class LobbyholdDef(FeatureDef):
    NAME = "lobbyhold"
    TITLE = "Lobby hold"
    ADDED = "A car that is open at the lobby going up now waits there for more riders before it closes its door"

    def sample_params(self, spec, rnd):
        return {"fill": rnd.choice(FILLS), "hold": rnd.choice(HOLDS), "when": rnd.choice(WHENS)}

    def param_changes(self, spec, p, rnd):
        if p["when"] == "STANDBY":
            when = ParamChange("when", "ALWAYS", "A car at the lobby now waits for more riders whether another car "
                                                 "is idle or not")
        else:
            when = ParamChange("when", "STANDBY", "A car at the lobby now waits for more riders only while another "
                                                  "car is idle")
        fill = 5 - p["fill"]
        hold = rnd.choice([v for v in HOLDS if v != p["hold"]])
        return [when,
                ParamChange("fill", fill, f"A car at the lobby now waits until it has {fill} riders, instead of "
                                          f"{p['fill']}"),
                ParamChange("hold", hold, f"A car at the lobby now waits at most {times(hold)} per opening, instead "
                                          f"of {times(p['hold'])}")]

    def section(self, spec, p):
        fill = (f"its riders count (see Cars) is less than {p['fill']}" if counted(spec) else
                f"it has fewer than {p['fill']} riders")
        conditions = [
            "it is at the lobby, floor 0, and its direction is `UP`;",
            f"{fill};",
            f"it has written fewer than {p['hold']} `LOBBYWAIT` events since its last `OPEN` event;",
            "none of its calls is a hall call of a floor other than the lobby;",
        ]
        if spec.has("independent"):
            conditions.append("it is not an independent car (see Independent service);")
        if spec.has("fire"):
            conditions.append("it is not under recall (see Fire), as no passenger may board a car under recall;")
        if p["when"] == "STANDBY":
            conditions.append("at least one other car of the group is `IDLE` at that moment, in the middle of the "
                              "doors step: a car whose turn came earlier in the step and that closed its door in it "
                              "is `IDLE`;")
        conditions[-1] = conditions[-1][:-1] + "."
        head = ("A car that is open at the lobby going up waits there for more riders. In a doors step in which the "
                "open ticks of an `OPEN` car reach 0, after the boarding and after every rule of the other sections "
                "on its open ticks in that step, the car does not close its door when all of these hold:")
        wait = ("Instead it waits: the simulator writes `LOBBYWAIT <car>`, and its open ticks become 1, so that it is "
                "still open in the next doors step, where passengers can board it and its open ticks go down again "
                "by the rules of Cars. Otherwise it closes its door as the Cars section says. A car whose direction "
                f"is `NONE` does not wait. So a car waits at most {times(p['hold'])} after one `OPEN` event.")
        extra = []
        if spec.has("doortime"):
            extra.append("A car that reopens (see Doortime) writes no `OPEN` event, so the `LOBBYWAIT` events that it "
                         "wrote since its last `OPEN` event still count.")
        if spec.has("nudging"):
            extra.append("The open tick that a car gets when it waits is an open tick like any other for the rules "
                         "of Nudging, so a car that waits can nudge in the next doors step.")
        parts = [head + "\n\n" + "\n".join(f"- {c}" for c in conditions), wait]
        if extra:
            parts.append(" ".join(extra))
        return "\n\n".join(parts)

    def door_rules(self, spec, p):
        return ["A car that is open at the lobby with the direction `UP` can wait there for more riders instead of "
                "closing its door (see Lobby hold)."]

    def events(self, spec, p):
        return [Event("LOBBYWAIT", "car", "The car, open at the lobby, kept its door open to wait for more riders.")]

    def car_fields(self, spec, p):
        return ["`<lobbywaits>` is the number of `LOBBYWAIT` events of the car"]

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        for call in gen.calls:  # passengers come to the lobby one by one, so that a car waits for them
            if gen.chance(0.6):
                call.origin, call.dest = 0, gen.other_floor(0)
