"""Cut-through (see engine/features/cutthrough.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

SIZES = (100, 200, 300)


def ports_restricted(spec) -> bool:
    from staminabench.benchmarks.router_sim.features import active  # this package imports this module
    return any(d.RESTRICTS_PORTS for d, _ in active(spec))


class CutthroughDef(FeatureDef):
    NAME = "cutthrough"
    TITLE = "Cut-through"
    ADDED = ("A small packet that enters the empty queue of an idle port in the forwarding step now begins to be sent "
             "at once")

    def sample_params(self, spec, rnd):
        return {"extra": rnd.choice((0, 1)), "size": rnd.choice(SIZES), "prios": rnd.choice(("ALL", "URGENT"))}

    def param_changes(self, spec, p, rnd):
        size = rnd.choice([s for s in SIZES if s != p["size"]])
        return [
            ParamChange("extra", 1 - p["extra"], "A packet that cuts through now takes one more tick than in the "
                                                 "sending step" if p["extra"] == 0 else
                        "A packet that cuts through now takes as many ticks as in the sending step"),
            ParamChange("size", size, f"Packets of up to {size} bytes now cut through instead of up to {p['size']}"),
            ParamChange("prios", "URGENT" if p["prios"] == "ALL" else "ALL",
                        "Only packets of priority 1 now cut through" if p["prios"] == "ALL" else
                        "Packets of every priority now cut through"),
        ]

    def section(self, spec, p):
        conditions = ["the port is `IDLE`", "the packet is the only packet of its queue",
                      f"its size is at most {p['size']} bytes"]
        if p["prios"] == "URGENT":
            conditions.append("its priority is 1")
        if spec.has("shaper"):
            conditions.append("the credit of the port is at least the size of the packet (see Shaping)")
        if ports_restricted(spec):
            conditions.append("the rules of other sections let the port send that packet (see Sending)")
        ticks = ("k + 1 remaining ticks, where k is the number of remaining ticks with which a port begins to send "
                 "that packet in the sending step (see Sending), so that a packet that cuts through at tick t is sent "
                 "in the transmission step of tick t + k + 1" if p["extra"] else
                 "k remaining ticks, where k is the number of remaining ticks with which a port begins to send that "
                 "packet in the sending step (see Sending), so that a packet that cuts through at tick t is sent in "
                 "the transmission step of tick t + k")
        created = [name for feature, name in (("mirror", "copies (see Port mirroring)"),
                                              ("multicast", "replicas (see Groups)"),
                                              ("fragment", "fragments (see Fragmentation)")) if spec.has(feature)]
        made = (f" This holds for every packet that enters a queue in the forwarding step, the {and_list(created)} "
                "that the router creates in that step included." if created else "")
        pieces = (" The fragments of a packet ask to enter the queue after it, so when the packet cuts through, the "
                  "port is `BUSY` when its fragments enter." if spec.has("fragment") else "")
        if spec.has("arp"):
            pieces += (" The packets that ask to enter a queue when a resolution ends, at the start of the forwarding "
                       "step and before it takes any packet (see Neighbor resolution), never cut through.")
        back = [text for name, text in (("preempt", "stopped by a preemption (see Preemption)"),
                                        ("noise", "lost on its link and queued again (see Noisy links)"))
                if spec.has(name) and (name != "noise" or spec.param("noise", "retry") == "RESEND")]
        if back:
            pieces += (f" A packet that goes back into its queue, {and_list(back, 'or')}, does not enter the queue "
                       "anew: no `FORWARD` event is written for it, and it never cuts through.")
        return "\n\n".join([
            "When a packet enters the queue of a port in the forwarding step, right after its `FORWARD` event and "
            "the rules of the sections above this one on a packet that enters a queue, the simulator checks whether "
            f"it cuts through. It cuts through when {and_list(conditions)}. A packet that "
            "does not cut through stays queued, like any packet. Packets that enter a queue in another step never "
            "cut through."
            + made + pieces,
            "A packet that cuts through is sent at once, without waiting for the sending step: the simulator writes "
            "`SEND <port> <packet>` then, the packet leaves the queue and is `SENDING`, "
            f"and the port becomes `BUSY` with {ticks}. Everything else that happens when a port begins to send a "
            "packet happens then too, before the forwarding step goes on"
            + ("." if spec.send_first else ", and the port is `BUSY` when the sending step of the same tick reaches "
               "it."),
        ])

    def send_rules(self, spec, p):
        return ["A port can also begin to send a packet in the forwarding step, when the packet cuts through (see "
                "Cut-through)."]

    def transmit_rules(self, spec, p):
        if p["extra"]:
            return ["A packet that cuts through takes one more tick (see Cut-through)."]
        return []

    def step_notes(self, spec, p):
        return {"FORWARDING": ["A packet that enters the queue of an idle port may cut through (see Cut-through)."]}

    def port_report_fields(self, spec, p):
        return ["`<cut>` is the number of packets that cut through at the port"]
