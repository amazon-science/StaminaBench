"""Weighted fair queueing (see engine/features/wfq.py)."""

from staminabench.benchmarks.router_sim.engine.features.wfq import WEIGHTS
from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.longest import crowd, requeued
from staminabench.benchmarks.router_sim.texts import rule_in_force

WEIGHTS_SUMMARIES = {
    "SCALED": "The weights of the priorities 1, 2 and 3 in the tags of weighted fair queueing are now 1, 2 and 4",
    "EQUAL": "The weight of every priority in the tags of weighted fair queueing is now 1",
}
KEY_SUMMARIES = {
    "SOURCE": "The last tags of weighted fair queueing are now kept per source address instead of per flow",
    "FLOW": "The last tags of weighted fair queueing are now kept per flow, a pair of source and destination "
            "addresses, instead of per source address",
}


class WfqDef(FeatureDef):
    NAME = "wfq"
    TITLE = "Weighted fair queueing"
    POLICIES = ("WFQ",)
    ADDED = ("Every packet that enters a queue now gets a finish tag, and the new scheduling policy `WFQ`, weighted "
             "fair queueing by these tags, is added, and the scheduling policy is now `WFQ`")

    def sample_params(self, spec, rnd):
        return {"weights": rnd.choice(("SCALED", "EQUAL")), "key": rnd.choice(("SOURCE", "FLOW"))}

    def param_changes(self, spec, p, rnd):
        weights = "EQUAL" if p["weights"] == "SCALED" else "SCALED"
        key = "FLOW" if p["key"] == "SOURCE" else "SOURCE"
        return [ParamChange("weights", weights, WEIGHTS_SUMMARIES[weights]),
                ParamChange("key", key, KEY_SUMMARIES[key])]

    def weights_text(self, p) -> str:
        if p["weights"] == "EQUAL":
            return "The weight of every priority is 1."
        w = WEIGHTS["SCALED"]
        return (f"The weight of priority 1 is {w[1]}, the weight of priority 2 is {w[2]} and the weight of priority 3 "
                f"is {w[3]}.")

    def example(self, p) -> str:
        w = WEIGHTS[p["weights"]]
        tags = {1: 200 * w[2], 3: 100 * w[3]}
        tags[2] = tags[1] + 100 * w[1]
        if p["key"] == "SOURCE":
            first, second, third = "from the source 10.0.0.1", "from the same source", "from the source 10.0.0.2"
            fourth, unit = "from the source 10.0.0.3", "source"
        else:
            first, second, third = ("from 10.0.0.1 to 10.9.0.1", "of the same flow",
                                    "from 10.0.0.1 to 10.9.0.2, of another flow")
            fourth, unit = "from 10.0.0.3 to 10.9.0.1", "flow"
        names = {1: "the first packet", 2: "the second packet", 3: "the third packet"}
        order = sorted(tags, key=lambda n: (tags[n], n))
        vtime = tags[order[0]]
        return (f"For example, when no packet has entered the queue of a port yet and its virtual time is 0, a packet "
                f"{first}, of 200 bytes and priority 2, that enters it has the start 0 and gets the tag 0 + 200 × "
                f"{w[2]} = {tags[1]}. A second packet {second}, of 100 bytes and priority 1, that enters next has the "
                f"start {tags[1]} and gets the tag {tags[1]} + 100 × {w[1]} = {tags[2]}, and a third packet {third}, "
                f"of 100 bytes and priority 3, that enters after it has the start 0 and gets the tag 0 + 100 × "
                f"{w[3]} = {tags[3]}. Under `WFQ`, when the port has begun no packet in between, it considers "
                f"{names[order[0]]} first, then "
                f"{names[order[1]]}, then {names[order[2]]}. When the port then begins to send {names[order[0]]}, "
                f"its virtual time becomes {vtime}, and a fourth packet {fourth}, of 100 bytes and priority 1, that "
                f"enters after that has the start {vtime}, the virtual time, as the last tag of its {unit} at the "
                f"port is 0, and gets the tag {vtime} + 100 × {w[1]} = {vtime + 100 * w[1]}.")

    def section(self, spec, p):
        if p["key"] == "SOURCE":
            unit = ("The last tag of a source at a port is the tag of the last packet whose source address is that "
                    "source and that entered the queue of that port")
            whose = "the last tag of the source of the packet at that port"
            none = "source"
        else:
            unit = ("The flow of a packet is the pair of its source address and its destination address. The last "
                    "tag of a flow at a port is the tag of the last packet of that flow that entered the queue of "
                    "that port")
            whose = "the last tag of the flow of the packet at that port"
            none = "flow"
        tags = " ".join([
            "Each port has a virtual time, a number, which is 0 at tick 0. Whatever the scheduling policy, each time "
            "a packet enters the queue of a port, right after its `FORWARD` event, it gets a finish tag, its tag for "
            f"short. Its start is the larger of the virtual time of the port and {whose}, and its tag is its start "
            "plus the size of the packet times the weight of its priority. The size, the priority and the addresses "
            "are those that the packet has when it enters the queue"
            + (", and the packet keeps its tag when its priority changes later (see Priority aging)."
               if spec.has("boost") else ".") + f" {self.weights_text(p)}",
            f"{unit}, whatever happened to that packet after it entered; it is 0 when no packet of that {none} has "
            "entered that queue yet. A packet that never entered a queue has no tag.",
        ])
        send = ("Whatever the scheduling policy, each time a port begins to send a packet, at its `SEND` event, the "
                "virtual time of the port becomes the tag of that packet, also when that tag is smaller than the "
                "virtual time before, and also when the packet is dropped before it is sent.")
        if requeued(spec):
            send += (f" A packet that is queued again after {requeued(spec)} keeps its tag: it gets no new one and "
                     "changes no last tag, and each time a port begins to send it again, the virtual time of the port "
                     "becomes its tag again.")
        if spec.has("cutthrough"):
            send += (" A packet that cuts through (see Cut-through) gets its tag when it enters the queue, before "
                     "the port begins to send it.")
        return "\n\n".join([
            tags, send, self.example(p),
            "With this section, the scheduling policy can also be `WFQ`, weighted fair queueing, in which a port "
            "sends the packet with the smallest tag first. "
            + rule_in_force(spec, "policy", "WFQ", "The tags and the virtual times change as said above all the "
                            "same."),
        ])

    def policy_text(self, spec, p):
        return ("The scheduling policy is `WFQ`: weighted fair queueing (see Weighted fair queueing). The packets "
                "are considered by their tags, the smallest first, and packets of equal tag in queue order.")

    def packet_report_fields(self, spec, p):
        return ["`<tag>` is the tag of the packet at the end (see Weighted fair queueing), or `-` when it has none"]

    def port_report_fields(self, spec, p):
        return ["`<vtime>` is the virtual time of the port at the end (see Weighted fair queueing)"]

    def shape(self, gen, p, focus):
        if focus:
            crowd(gen, 0.6)
