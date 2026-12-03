"""VIP (see engine/features/vip.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import later_groups, stop_exceptions

MODES = ("FIRST", "EXPRESS")


class VipDef(FeatureDef):
    NAME = "vip"
    TITLE = "VIP"
    ADDED = "Passengers can now be VIP passengers, with the new CALL key `vip`"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "FIRST":
            return [ParamChange("mode", "EXPRESS", "VIP passengers now make the car that they ride stop only for "
                                                   "its riders, instead of going first")]
        return [ParamChange("mode", "FIRST", "VIP passengers now go first in the assignment and in the boarding, "
                                             "instead of making the car that they ride stop only for its riders")]

    def section(self, spec, p):
        text = ["A passenger whose CALL command has the key `vip` is a VIP passenger; the other passengers are not. "
                "A passenger stays a VIP passenger, or not, for the whole run."]
        if p["mode"] == "FIRST":
            rules = (", as far as the later rules of the Dispatch policy section on the order of the calls allow"
                     if later_groups(spec, "vip") else "")
            text.append("VIP passengers go first: hall calls in which a VIP passenger waits are assigned before the "
                        f"others{rules} (see Dispatch policy), and VIP passengers try to board before the others (see "
                        "Cars).")
        else:
            but = (", but for the exceptions that Cars names" if stop_exceptions(spec) or (
                spec.has("service") and spec.param("service", "mode") == "NOW") else "")
            text.append(f"A car with a VIP rider stops only for the destinations of its riders{but} (see Cars).")
        if spec.has("stairs"):
            text.append("VIP passengers take the stairs by the same rules as the other passengers (see Stairs).")
        if spec.has("errands"):
            text.append("A VIP passenger who comes back from its errand is a VIP passenger on its trip back too (see "
                        "Errands).")
        return " ".join(text)

    def call_keys(self, spec, p):
        return [("vip=1", "The key `vip`, when present, has the value 1, and makes the passenger a VIP passenger "
                          "(see VIP).")]

    def order_rules(self, spec, p):
        if p["mode"] != "FIRST":
            return []
        return ["VIP passengers go first (see VIP): the assignment step takes the hall calls in which at least one "
                "VIP passenger waits before the other calls. It takes first the calls that are on, assigned to no "
                "car and in which a VIP passenger waits, in the order of the waiting numbers of their first "
                "passengers, VIP or not, the smallest first, and then the other calls that are on and assigned to "
                "no car, in the same order." + later_groups(spec, "vip")]

    def boarding_rules(self, spec, p):
        if p["mode"] != "FIRST":
            return []
        text = ("VIP passengers try to board first (see VIP): the passengers who try to board an open car in a doors "
                "step do so in this order: first the VIP passengers, in waiting order, then the other passengers, "
                "in waiting order. The direction that a car with the direction `NONE` takes in the doors step is "
                "still that of the first passenger of the waiting line, VIP or not.")
        if spec.has("weights"):
            text += (" When a passenger does not fit by its weight (see Weights), the passengers after it are those "
                     "after it in this order.")
        return [text]

    def stop_rules(self, spec, p):
        if p["mode"] != "EXPRESS":
            return []
        text = ("A car with at least one VIP rider (see VIP) stops only for the destinations of its riders: when it "
                "reaches a floor that is not the destination of one of its riders, it does not stop there, whatever "
                "the other reasons to stop give: it goes on toward the next floor when it has work beyond the floor "
                "in its direction, and halts there otherwise, as below. Its calls of that floor stay its calls. The "
                "departure step does not change for a car with a VIP rider: once idle, it may open its door at its "
                "floor for one of its calls there by the rules of that step (see Ticks).")
        text += "".join(f" But {exception}, also with VIP riders." for exception in stop_exceptions(spec))
        if spec.has("service") and spec.param("service", "mode") == "NOW":
            text += (" A moving car that is going out of service with its riders still stops at the next floor it "
                     "reaches (see Service), with or without VIP riders.")
        return [text]

    def report_lines(self, spec, p):
        return ["`VIP <n> <wait> <ride>`, where n is the number of VIP passengers that have been created, wait is the "
                "sum of their wait times and ride is the sum of their ride times."]

    def call_fields(self, gen, p, name, focus):
        if gen.chance(0.35 if focus else 0.1):
            return ["vip=1"]
        return []
