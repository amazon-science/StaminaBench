"""Queue hogs (see engine/features/hogdrop.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest
from staminabench.benchmarks.router_sim.texts import rule_in_force


class HogdropDef(FeatureDef):
    NAME = "hogdrop"
    TITLE = "Queue hogs"
    DROPS = ("HOG",)
    ADDED = ("The new drop rule `HOG`, in which a queue drops the packets of the in port that holds the most of it "
             "first to make room, is added, and the drop rule is now `HOG`")

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(("BYTES", "PACKETS"))}

    def param_changes(self, spec, p, rnd):
        if p["count"] == "BYTES":
            return [ParamChange("count", "PACKETS", "Under `HOG`, the load of an in port is now the number of its "
                                                    "packets in the queue instead of their bytes")]
        return [ParamChange("count", "BYTES", "Under `HOG`, the load of an in port is now the bytes of its packets "
                                              "in the queue instead of their number")]

    def section(self, spec, p):
        return "\n\n".join([
            "With this section, the drop rule can also be `HOG`, in which a packet of the in port that holds the most "
            "of a queue is dropped first to make room for a packet, and the loads of the in ports are found again "
            "before each next packet. " + rule_in_force(spec, "drop", "HOG"),
            "Whatever the drop rule, the pushed packets of a port are the packets dropped with the reason `PUSHED` "
            "whose in port is the port, whatever their out port.",
        ])

    def drop_text(self, spec, p):
        if p["count"] == "BYTES":
            load = "the sum of the sizes of the packets of the set whose in port it is"
            example = ("#3, #4, #1, #2: first P2 has the load 500 and P1 400, so the last packet of P2, #3, comes "
                       "first; then P1 has the load 400 and P2 300, so #4 comes next; then P2 has 300 and P1 100, so "
                       "#1; and #2 comes last")
        else:
            load = "the number of packets of the set whose in port it is"
            example = ("#4, #3, #2, #1: first P1 and P2 both have the load 2, and P1 comes first in port order, so "
                       "the last packet of P1, #4, comes first; then P2 has the load 2 and P1 1, so #3 comes next; "
                       "then both have the load 1, so #2; and #1 comes last")
        return ("The drop rule is `HOG`: the packets of the queue may be dropped to make room, in the order that "
                f"follows. The load of an in port in a set of packets is {load}. The first packet in the order is "
                "found among all the packets of the queue: the hog is the in port with the largest load in them, and "
                "of in ports with equal loads the first in port order, and the first packet is the packet of the hog "
                "that is last in queue order. Each next packet is found in the same way among the packets of the "
                "queue that are not in the order yet, with the loads in these packets only, until every packet of "
                "the queue is in the order. For example, when the queue holds, in queue order, #1 of 300 bytes whose "
                "in port is P2, #2 of 100 bytes from P1, #3 of 200 bytes from P2 and #4 of 300 bytes from P1, the "
                f"order is {example}.")

    def port_report_fields(self, spec, p):
        return ["`<pushed>` is the number of pushed packets of the port (see Queue hogs)"]

    def shape(self, gen, p, focus):
        if not focus:
            return
        congest(gen, 0.7)
        hog = gen.rnd.choice(gen.ports)
        for packet in gen.packets:
            if gen.chance(0.4):
                packet.port = hog
