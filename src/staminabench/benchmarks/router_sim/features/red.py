"""Early drops (see engine/features/red.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest

MINS = (200, 300, 400)


class RedDef(FeatureDef):
    NAME = "red"
    TITLE = "Early drops"
    ADDED = "Queues now drop some of the packets that ask to enter them while they are congested, before they are full"

    def sample_params(self, spec, rnd):
        return {"min": rnd.choice(MINS), "every": rnd.choice((2, 3)), "exempt": rnd.choice(("NONE", "URGENT"))}

    def param_changes(self, spec, p, rnd):
        exempt = "URGENT" if p["exempt"] == "NONE" else "NONE"
        low = rnd.choice([v for v in MINS if v != p["min"]])
        return [
            ParamChange("exempt", exempt, "Packets of priority 1 are now never dropped early and not counted"
                        if exempt == "URGENT" else "Packets of priority 1 are now counted and dropped early like the "
                                                   "others"),
            ParamChange("min", low, f"A queue now counts the packets that ask to enter it while it holds {low} bytes "
                                    f"or more, instead of {p['min']}"),
            ParamChange("every", 5 - p["every"], f"Every {'third' if p['every'] == 2 else 'second'} counted packet "
                                                 f"is now dropped early instead of every "
                                                 f"{'second' if p['every'] == 2 else 'third'}"),
        ]

    def section(self, spec, p):
        if p["exempt"] == "URGENT":
            urgent = (" A packet whose priority is 1 at that moment is never dropped early: it goes on, and the count "
                      "of the port does not change, whatever the bytes of the queue.")
            whose = "a packet of priority 2 or 3"
        else:
            urgent = " Packets of every priority are counted and may be dropped early."
            whose = "a packet"
        nth = "second" if p["every"] == 2 else "third"
        rules = [
            f"Each port has a congestion count, which is 0 at tick 0. When {whose} asks to enter the queue of a "
            "port, before the room of the queue is checked, the simulator looks at the bytes of the queue at that "
            f"moment. When they are below {p['min']}, the count of the port goes back to 0, and the packet goes on: it "
            f"is not dropped early. When they are {p['min']} or more, the count grows by 1. When the count is then "
            f"{p['every']}, it goes back to 0 and the packet is dropped with the reason `EARLY`; otherwise the packet "
            f"goes on. So, while the queue holds {p['min']} bytes or more, every {nth} counted packet that asks to "
            "enter it is dropped early." + urgent + " The count changes in no other way. A packet that goes on may "
            "still be dropped when the room of the queue is checked (see Queues)."]
        if spec.has("classes"):
            rules.append("The cap check of the section Class limits comes before this check: a packet that the cap "
                         "check drops is not counted, and the bytes of the queue are those after the packets that "
                         "the cap check dropped left it.")
        if spec.has("ecn") and spec.param("ecn", "full") == "MARK":
            rules.append("An ECN-capable packet that this rule would drop is marked instead (see Congestion marks).")
        return " ".join(rules)

    def queue_rules(self, spec, p):
        return ["Before the room is checked, a packet may be dropped early when the queue is congested (see Early "
                "drops)."]

    def drop_reasons(self, spec, p):
        return [("EARLY", "it asked to enter a congested queue and was dropped early (see Early drops)")]

    def port_report_fields(self, spec, p):
        return ["`<early>` is the number of packets dropped with the reason `EARLY` whose out port is the port"]

    def shape(self, gen, p, focus):
        if focus:
            congest(gen, 0.6)
