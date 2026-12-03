"""Newest packets first (see engine/features/newest.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest
from staminabench.benchmarks.router_sim.texts import rule_in_force


class NewestDef(FeatureDef):
    NAME = "newest"
    TITLE = "Newest packets first"
    DROPS = ("NEWEST",)
    ADDED = ("The new drop rule `NEWEST`, in which a queue drops its last packets in queue order first to make room, "
             "is added, and the drop rule is now `NEWEST`")

    def sample_params(self, spec, rnd):
        return {"prio": rnd.choice(("ANY", "SAME"))}

    def param_changes(self, spec, p, rnd):
        if p["prio"] == "ANY":
            return [ParamChange("prio", "SAME", "Under `NEWEST`, a packet may now make only the packets whose "
                                                "priority is not better than its own be dropped")]
        return [ParamChange("prio", "ANY", "Under `NEWEST`, a packet may now make packets of any priority be "
                                           "dropped")]

    def section(self, spec, p):
        return ("With this section, the drop rule can also be `NEWEST`, in which the last packets of a queue in queue "
                "order are dropped first to make room for a packet. " + rule_in_force(spec, "drop", "NEWEST"))

    def drop_text(self, spec, p):
        if p["prio"] == "ANY":
            return ("The drop rule is `NEWEST`: the packets of the queue may be dropped to make room, the last in "
                    "queue order first, whatever their priorities.")
        return ("The drop rule is `NEWEST`: the packets of the queue whose priority is not better than the priority "
                "of the packet, those whose `prio` is at least the `prio` of the packet, may be dropped to make room, "
                "the last in queue order first. The packets of the queue whose priority is better than that of the "
                "packet are passed over: they are never dropped for it, and the packets before them in queue order "
                "may still be dropped. So a packet of priority 1 may make packets of every priority be dropped, a "
                "packet of priority 2 those of priority 2 or 3, and a packet of priority 3 only those of priority 3.")

    def shape(self, gen, p, focus):
        if focus:
            congest(gen, 0.7)
