"""Packet limits (see engine/features/qlimit.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest

MAXES = (3, 4, 5, 6)


class QlimitDef(FeatureDef):
    NAME = "qlimit"
    TITLE = "Packet limits"
    ADDED = "A queue may now hold only a limited number of packets, besides its room in bytes"

    def sample_params(self, spec, rnd):
        return {"max": rnd.choice(MAXES), "scope": rnd.choice(("QUEUE", "PORT"))}

    def param_changes(self, spec, p, rnd):
        most = rnd.choice([v for v in MAXES if v != p["max"]])
        if p["scope"] == "QUEUE":
            scope = ParamChange("scope", "PORT", "The packet that a port is sending now counts toward the packet "
                                                 "limit of its queue")
        else:
            scope = ParamChange("scope", "QUEUE", "Only the queued packets of a queue now count toward its packet "
                                                  "limit, and the packet that its port is sending no longer does")
        return [scope, ParamChange("max", most, f"A queue may now hold at most {most} packets instead of "
                                                f"{p['max']}")]

    def held_text(self, p) -> str:
        if p["scope"] == "QUEUE":
            return ("The packets that a queue holds, for its limit, are its queued packets. A packet that its port is "
                    "sending is not in the queue, and it does not count.")
        return ("The packets that a queue holds, for its limit, are its queued packets and the packet that its port "
                "is sending, when the port is sending one: that packet counts although it is not in the queue. The "
                "drop rule never drops it, so it counts as long as the port is sending it.")

    def back_text(self, spec, p) -> str:
        ways = []
        if spec.has("preempt"):
            ways.append("a packet that a port stops sending (see Preemption)")
        if spec.has("noise") and spec.param("noise", "retry") == "RESEND":
            ways.append("a lost packet that is queued again (see Noisy links)")
        if not ways:
            return ""
        what = " and ".join(ways)
        if p["scope"] == "QUEUE":
            then = "so the queue may then hold more packets than its limit."
        else:
            then = ("but it was counted already while its port was sending it, so the number of packets that the "
                    "queue holds does not change.")
        return (f" A packet that goes back into its queue without asking to enter it, as {what}, goes back even when "
                f"the queue holds {p['max']} packets or more, and no packet is dropped for it, {then}")

    def spill_text(self, spec, p) -> str:
        if not spec.has("spill"):
            return ""
        if spec.param("spill", "push") == "ROOM":
            where = ("whether a packet spills, and whether the queue of the spill port has room for it, depend on "
                     "sizes and rooms alone")
        else:
            where = "whether a packet spills depends on its size and the room of the queue of its out port alone"
        return (f" The rule of Overflow ports looks at rooms in bytes and not at limits: {where} (see Overflow "
                "ports). The packet then asks to enter its queue as usual, and it may not fit the queue by its "
                "limit.")

    def most_text(self, spec, p) -> str:
        cut = (" A packet that cuts through counts, as it is in the queue from its `FORWARD` event until it leaves "
               "it (see Cut-through)." if spec.has("cutthrough") else "")
        return ("The most packets of a port is the largest number of packets that its queue held at any moment of the "
                "run, counting its queued packets only and not the packet that the port is sending, or 0 when its "
                "queue never held a packet." + cut)

    def section(self, spec, p):
        m = p["max"]
        return "\n\n".join([
            f"Each queue has a limit of {m} packets, besides its room in bytes: a packet fits a queue only while "
            f"the queue holds fewer than {m} packets (see Queues). " + self.held_text(p)
            + f" So a packet that asks to enter a queue that holds {m} packets or more does not fit, "
            "even when its size is at most the room of the queue, and the drop rule says what happens, as for a "
            "packet whose size is larger than the room. When the simulator finds the packets that the drop rule "
            "must drop for it (see Queues), each of them counts as one packet fewer in the queue, as it leaves the "
            "queue." + self.back_text(spec, p)
            + self.spill_text(spec, p),
            self.most_text(spec, p),
        ])

    def fit_rules(self, spec, p):
        return ["the queue holds fewer packets than its limit (see Packet limits)"]

    def port_report_fields(self, spec, p):
        return ["`<most>` is the most packets of the port (see Packet limits)"]

    def shape(self, gen, p, focus):
        if not focus:
            return
        congest(gen, 0.7)
        for packet in gen.packets:
            if gen.chance(0.6):
                packet.size = gen.rnd.choice((64, 64, 100, 128))
