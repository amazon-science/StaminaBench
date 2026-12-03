"""Class limits (see engine/features/classes.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange

CAP2 = (500, 600, 800)
CAP3 = (300, 400, 600)


def congest(gen, share: float, n_hot: int = 1) -> None:
    """Send about `share` of the packets of the workload to `n_hot` hosts that have a route, so that their queues fill
    up. The queue features of batch Q1 use it for workloads in their focus."""
    routed = [h for h in gen.hosts if gen.matching(h)] or gen.hosts
    hot = gen.rnd.sample(routed, min(n_hot, len(routed)))
    for packet in gen.packets:
        if gen.chance(share):
            packet.dst = gen.rnd.choice(hot)


class ClassesDef(FeatureDef):
    NAME = "classes"
    TITLE = "Class limits"
    ADDED = "The packets of priority 2 and those of priority 3 may now hold only a capped number of bytes of a queue"

    def sample_params(self, spec, rnd):
        return {"cap2": rnd.choice(CAP2), "cap3": rnd.choice(CAP3), "over": rnd.choice(("NEW", "OLD"))}

    def param_changes(self, spec, p, rnd):
        over = "OLD" if p["over"] == "NEW" else "NEW"
        cap2 = rnd.choice([v for v in CAP2 if v != p["cap2"]])
        cap3 = rnd.choice([v for v in CAP3 if v != p["cap3"]])
        return [
            ParamChange("over", over, "A packet whose class would go over its cap is now dropped only when its size "
                                      "is above the cap, and otherwise the oldest packets of its class in the queue "
                                      "are dropped for it" if over == "OLD" else
                        "A packet whose class would go over its cap is now dropped itself"),
            ParamChange("cap2", cap2, f"The cap of class 2 is now {cap2} bytes instead of {p['cap2']}"),
            ParamChange("cap3", cap3, f"The cap of class 3 is now {cap3} bytes instead of {p['cap3']}"),
        ]

    def over_text(self, p) -> str:
        if p["over"] == "NEW":
            return "Otherwise the packet is dropped with the reason `CLASS`, and no queued packet is dropped."
        return ("Otherwise, when its size is larger than the cap, the packet is dropped with the reason `CLASS`, and "
                "no queued packet is dropped. Otherwise the queued packets of its class in that queue are dropped to "
                "make room in the class: one by one, the first in queue order first, each with the reason `CLASS`, "
                "until the bytes of the class plus the size of the packet are at most the cap. Then the packet goes "
                "on. The packets dropped for its class stay dropped even when the packet is then "
                "dropped by a later rule.")

    def section(self, spec, p):
        boost = (" A packet whose priority changes while it is queued (see Priority aging) counts for the class of its "
                 "new priority from then on, even when that takes the class over its cap." if spec.has("boost")
                 else "")
        return "\n\n".join([
            "The packets of priority 2 form class 2 and the packets of priority 3 form class 3. Packets of priority 1 "
            "belong to no class. The bytes of a class in a queue are the sum of the sizes of the queued packets of "
            "that queue whose priority is the priority of the class at that moment. A packet that a port is sending "
            "is not in its queue, and a packet that leaves a queue for any reason no longer counts for its class. "
            f"In every queue, the cap of class 2 is {p['cap2']} bytes and the cap of class 3 is {p['cap3']} bytes.",
            "When a packet of priority 2 or 3 asks to enter the queue of a port, before the room of the queue is "
            "checked, the simulator checks the cap of its class in that queue. When the bytes of its class plus its "
            "size are at most the cap, the packet goes on: it is not dropped for its class. " + self.over_text(p)
            + " A packet of priority 1 always goes on. A packet that goes on may still be dropped when the room of "
            "the queue is checked (see Queues). The caps are checked only when a packet asks to enter a queue."
            + boost,
        ])

    def queue_rules(self, spec, p):
        if p["over"] == "NEW":
            return ["Before the room is checked, a packet of priority 2 or 3 may be dropped by the cap of its class "
                    "(see Class limits)."]
        return ["Before the room is checked, a packet of priority 2 or 3 may be dropped, or may make queued packets "
                "of its priority be dropped, by the cap of its class (see Class limits)."]

    def drop_reasons(self, spec, p):
        if p["over"] == "NEW":
            return [("CLASS", "its class would have gone over its cap in the queue of its out port (see Class "
                              "limits)")]
        return [("CLASS", "its class would have gone over its cap in the queue of its out port, or it was dropped "
                          "from its queue to make room in its class for another packet (see Class limits)")]

    def port_report_fields(self, spec, p):
        return ["`<class>` is the number of packets dropped with the reason `CLASS` whose out port is the port"]

    def shape(self, gen, p, focus):
        if focus:
            congest(gen, 0.6)
