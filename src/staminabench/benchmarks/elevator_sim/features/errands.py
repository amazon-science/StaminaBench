"""Errands (see engine/features/errands.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange

BACKS = ("ORIGIN", "LOBBY")


def back_text(p) -> str:
    if p["back"] == "ORIGIN":
        return "the floor `from` of its CALL command"
    return "the lobby, or, when its destination is the lobby, the floor `from` of its CALL command"


class ErrandsDef(FeatureDef):
    NAME = "errands"
    TITLE = "Errands"
    ADDED = ("Passengers can now have errands with the new CALL key `stay`: such a passenger stays at its destination "
             "for some ticks and then travels back")

    def sample_params(self, spec, rnd):
        return {"back": rnd.choice(BACKS)}

    def param_changes(self, spec, p, rnd):
        if p["back"] == "ORIGIN":
            return [ParamChange("back", "LOBBY", "A passenger back from its errand now travels to the lobby, or to "
                                                 "the floor of its CALL command when its errand was at the lobby, "
                                                 "instead of always to the floor of its CALL command")]
        return [ParamChange("back", "ORIGIN", "A passenger back from its errand now travels to the floor of its CALL "
                                              "command, instead of to the lobby")]

    def section(self, spec, p):
        how = "when it alights there"
        after = "`ALIGHT`"
        if spec.has("stairs"):
            how += " or when its walk ends there (see Stairs)"
            after = "`ALIGHT` or `ARRIVE`"
        text = [
            "A passenger whose CALL command has the key `stay` has an errand of that many ticks. The floor that such "
            f"a passenger goes back to, when it arrives at its destination, is {back_text(p)}"
            + (", where its destination is the one it has when it arrives, which a GOTO command may have changed."
               if spec.has("redirect") else "."),
            f"When a passenger with an errand arrives at its destination, {how}, it goes on its errand, unless the "
            "floor that it goes back to is its destination: then it enters the state `DONE` as usual. A passenger "
            f"who goes on its errand does not enter the state `DONE`: right after its {after} event, the simulator "
            "writes `ERRAND <passenger> <floor> <back>`, with its destination and the floor that it goes back to; the "
            "floor that it goes back to becomes its destination, and the passenger enters the state `AWAY` at the "
            "floor of its errand. A passenger goes on its errand at most once, and then it has no errand any more: "
            "when it arrives at its destination again, it enters the state `DONE` as usual.",
            "A passenger who goes on its errand at tick t, with an errand of s ticks, comes back at tick t + s, in "
            "the commands step, after the commands of that tick: it begins to wait at the floor of its errand, as "
            "a passenger who has just arrived there (see Passengers), with a new waiting number and its `CALL` "
            "event, to travel to its destination. Passengers who come back at the same tick do so one after another "
            "in the order in which they were created. A passenger who is `AWAY` neither waits nor rides: its wait "
            "time and its ride time do not grow while it is away. It has not terminated, so the simulation does not "
            "end while it is away (see Ticks).",
        ]
        meets = []
        if spec.has("patience"):
            meets.append("A passenger who comes back waits by the rules of Patience like any passenger who begins to "
                         "wait, with the same patience as on its first trip (see Patience).")
        return "\n\n".join(text + ([" ".join(meets)] if meets else []))

    def call_keys(self, spec, p):
        return [("stay=<ticks>", "The key `stay`, when present, is a number of ticks, 1 or more, and gives the "
                                 "passenger an errand (see Errands).")]

    def events(self, spec, p):
        return [Event("ERRAND", "passenger, floor, back", "The passenger went on its errand at the floor, and it will "
                                                          "travel to the floor back afterwards.")]

    def states(self, spec, p):
        return [("AWAY", "it is on an errand at a floor")]

    def passenger_rules(self, spec, p):
        return ["A passenger also begins to wait at a floor when it comes back from an errand (see Errands)."]

    def alight_rules(self, spec, p):
        return ["A rider with an errand who alights at its destination may go on its errand instead of entering the "
                "state `DONE` (see Errands)."]

    def step_notes(self, spec, p):
        return {"COMMANDS": ["After the commands of tick t, the passengers whose errand ends at tick t come back "
                             "(see Errands)."]}

    def passenger_fields(self, spec, p):
        return ["`<trips>` is the number of times that the passenger entered the state `AWAY` or the state `DONE`"]

    def call_fields(self, gen, p, name, focus):
        if gen.chance(0.5 if focus else 0.15):
            return [f"stay={gen.rnd.randint(1, 8)}"]
        return []
