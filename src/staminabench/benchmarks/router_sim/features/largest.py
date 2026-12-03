"""Largest packets first (see engine/features/largest.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest
from staminabench.benchmarks.router_sim.texts import rule_in_force

SIZES = (100, 200, 200, 300, 300, 400)


class LargestDef(FeatureDef):
    NAME = "largest"
    TITLE = "Largest packets first"
    DROPS = ("LARGEST",)
    ADDED = ("The new drop rule `LARGEST`, in which a queue drops its largest packets first to make room, is added, "
             "and the drop rule is now `LARGEST`")

    def sample_params(self, spec, rnd):
        return {"equal": rnd.choice(("ALSO", "STRICT"))}

    def param_changes(self, spec, p, rnd):
        if p["equal"] == "STRICT":
            return [ParamChange("equal", "ALSO", "Under `LARGEST`, the packets of the same size as the packet that "
                                                 "asks to enter may now be dropped too, after the larger ones")]
        return [ParamChange("equal", "STRICT", "Under `LARGEST`, only the packets larger than the packet that asks "
                                               "to enter may now be dropped")]

    def section(self, spec, p):
        return ("With this section, the drop rule can also be `LARGEST`, in which the largest packets of a queue are "
                "dropped first to make room for a packet. " + rule_in_force(spec, "drop", "LARGEST"))

    def drop_text(self, spec, p):
        if p["equal"] == "STRICT":
            which = ("the packets of the queue that are larger than the packet, those whose size is larger than its "
                     "size, may be dropped to make room")
            never = "The packets of the queue whose size is at most the size of the packet are never dropped for it."
            example = "#3, then #4, then #1, and never #2"
        else:
            which = ("the packets of the queue whose size is at least the size of the packet may be dropped to make "
                     "room")
            never = ("So the packets of the same size as the packet come after all the larger ones. The packets of "
                     "the queue that are smaller than the packet are never dropped for it.")
            example = "#3, then #4, then #1, then #2"
        return (f"The drop rule is `LARGEST`: {which}, the largest first, and of packets of equal size the last in "
                f"queue order first. {never} For example, for a packet of 200 bytes, when the queue holds, in queue "
                "order, #1 of 300 bytes, #2 of 200 bytes, #3 of 500 bytes and #4 of 300 bytes, the drop rule may "
                f"drop {example}.")

    def shape(self, gen, p, focus):
        if focus:
            congest(gen, 0.7)
            for packet in gen.packets:
                if gen.chance(0.6):
                    packet.size = gen.rnd.choice(SIZES)
