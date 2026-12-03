"""Port order (see engine/features/portprio.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import PORT_NAMES
from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange

ORDER_SUMMARIES = {
    "BUSIEST": "The sending step now takes the ports by the bytes of their queues, the most first",
    "ROTATE": "The sending step now takes the ports in an order that turns by one port every tick",
}
STEPS_SUMMARIES = {
    "BOTH": "The transmission step now takes the ports in the order of the section Port order too",
    "SENDING": "The transmission step now takes the ports in port order again",
}


class PortprioDef(FeatureDef):
    NAME = "portprio"
    TITLE = "Port order"
    ADDED = "The sending step now takes the ports in an order of its own instead of port order"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(("BUSIEST", "ROTATE")), "steps": rnd.choice(("BOTH", "SENDING"))}

    def param_changes(self, spec, p, rnd):
        order = "ROTATE" if p["order"] == "BUSIEST" else "BUSIEST"
        steps = "SENDING" if p["steps"] == "BOTH" else "BOTH"
        return [ParamChange("order", order, ORDER_SUMMARIES[order]), ParamChange("steps", steps,
                                                                                  STEPS_SUMMARIES[steps])]

    def rotate_example(self, spec) -> str:
        names = PORT_NAMES[:spec.ports]
        rows = []
        for t in range(spec.ports + 1):
            k = t % spec.ports
            rows.append(f"at tick {t}, {', '.join(names[k:] + names[:k])}")
        return "; ".join(rows)

    def order_text(self, spec, p) -> str:
        steps = "the sending step and the transmission step" if p["steps"] == "BOTH" else "the sending step"
        if p["order"] == "BUSIEST":
            late = (", such as the drops of late packets at the start of the sending step (see Deadlines)"
                    if spec.has("deadline") and spec.param("deadline", "late") == "DROP" else "")
            pool = (" The bytes of a queue are the sum of the sizes of its packets: its pool bytes are part of them "
                    "(see Shared buffer), and they are not added to them again." if spec.has("sharedbuf") else "")
            return (f"In {steps}, the simulator takes the ports in the busiest order instead of port order: the port "
                    "whose queue holds the most bytes first, then the other ports by the bytes of their queues, the "
                    "most first, and ports whose queues hold equally many bytes in port order. The bytes are counted "
                    "once in each of these steps, right before the step takes its first port, after everything that "
                    f"happens first in the step{late}, whatever the states of the ports. Packets that enter or "
                    "leave queues later in the step do not change the order of that step." + pool)
        both = " Both steps of a tick use the order of that tick." if p["steps"] == "BOTH" else ""
        return (f"In {steps}, the simulator takes the ports in the rotating order instead of port order: at tick t, "
                "the order begins with the port whose place in port order is (t mod n) + 1, where n is the number of "
                "ports of the router and t mod n the remainder of t divided by n, and it goes on with the ports "
                "after that port in port order, with the first port after the last one. So with "
                f"{spec.ports} ports the order is {self.rotate_example(spec)}, and so on.{both}")

    def follows_text(self, spec, p) -> str:
        parts = ["In the sending step, the ports take their turns in this order: one port after another, each port "
                 "that is `IDLE` takes its packet (see Sending), so a port that comes earlier in the order takes its "
                 "packet before the ports after it. Each port has one turn in a sending step: when a port becomes "
                 "`IDLE`, or a packet enters its queue, after its turn in the step, it takes no packet until the "
                 "next sending step."]
        if spec.has("lag"):
            parts.append("So when both ports of a bundle take a packet in the same sending step, the one that comes "
                         "first in the order takes its packet first (see Link bundles).")
        if spec.has("mirror") and spec.param("mirror", "when") == "SEND":
            parts.append("A copy that enters the queue of its mirror port in the sending step (see Port mirroring) "
                         "can be sent by the mirror port in the same step only when the mirror port comes after the "
                         "port that began to send the copied packet in the order of the step, and is `IDLE` when its "
                         "turn comes.")
        if p["steps"] == "BOTH":
            what = []
            if spec.has("noise"):
                what.append("or its `LOST` event (see Noisy links)")
            if spec.has("mirror") and spec.param("mirror", "when") == "SENT":
                what.append("and the copy of the packet that it sent (see Port mirroring)")
            what = f": its `SENT` event{''.join(' ' + w for w in what)}" if what else ""
            parts.append("In the transmission step, the remaining ticks of the `BUSY` ports go down one port after "
                         "another in this order, and everything that happens to a port in that step happens in its "
                         f"turn{what}.")
        else:
            parts.append("The transmission step takes the ports in port order, as the Sending section says.")
        keep = ("The other steps of a tick, and the rules that act at the start or at the end of these steps on "
                "every port, take the ports in port order")
        if spec.has("drain"):
            keep += (": the draining ports that turn `OFF` at the end of the sending step do so in port order (see "
                     "Draining)")
        parts.append(keep + ".")
        if spec.has("cutthrough"):
            parts.append("A packet that cuts through (see Cut-through) begins to be sent in the forwarding step, "
                         "which this section does not change.")
        return " ".join(parts)

    def section(self, spec, p):
        return "\n\n".join([
            self.order_text(spec, p),
            self.follows_text(spec, p),
            "The firsts of a port are the number of sending steps whose order put the port first.",
        ])

    def send_rules(self, spec, p):
        return ["The sending step takes the ports in the order that the section Port order gives, instead of port "
                "order (see Port order)."]

    def transmit_rules(self, spec, p):
        if p["steps"] == "BOTH":
            return ["The transmission step takes the ports in the order that the section Port order gives, instead "
                    "of port order (see Port order)."]
        return []

    def port_report_fields(self, spec, p):
        return ["`<firsts>` is the firsts of the port (see Port order)"]
