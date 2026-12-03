"""Flow statistics (see engine/features/flowstats.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange

ORDERS = ("FIRST", "ADDRESS", "COUNT")
ORDER_NAMES = {"FIRST": "the order of the first packets of their flows",
               "ADDRESS": "the order of their addresses",
               "COUNT": "the order of their packets, the flow with the most packets first"}
LINE = "`FLOW <first> <second> <packets> <sent> <dropped> <bytes>`"
FIRST_PACKETS = ("the flow whose first packet, its packet with the smallest number, has the smaller number comes "
                 "first")


class FlowstatsDef(FeatureDef):
    NAME = "flowstats"
    TITLE = "Flow statistics"
    ADDED = "The report now has a line per flow of packets, with what became of its packets"

    def sample_params(self, spec, rnd):
        return {"pair": rnd.choice(("ONEWAY", "BOTHWAYS")), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        pair = "BOTHWAYS" if p["pair"] == "ONEWAY" else "ONEWAY"
        order = rnd.choice([o for o in ORDERS if o != p["order"]])
        return [
            ParamChange("pair", pair,
                        "The flow statistics now put the packets between two addresses in one flow, whatever their "
                        "direction, instead of having a flow per source and destination" if pair == "BOTHWAYS" else
                        "The flow statistics now have a flow per source and destination, instead of one flow for the "
                        "packets between two addresses in either direction"),
            ParamChange("order", order, f"The FLOW lines of the report now come in {ORDER_NAMES[order]}, instead of "
                                        f"{ORDER_NAMES[p['order']]}"),
        ]

    def flow_text(self, spec, p) -> str:
        if p["pair"] == "ONEWAY":
            text = ("The flow of a packet is the pair of its source address and its destination address, in this "
                    "order: two packets are in the same flow when they have the same source address and the same "
                    "destination address. The first address of a flow is the source address of its packets and its "
                    "second address their destination address.")
            reply = ("As these are the destination and the source address of the packet that it answers, a reply is "
                     "in another flow than that packet, unless that packet went from an address to the same address.")
        else:
            text = ("The flow of a packet is the pair of its source address and its destination address, in either "
                    "direction: two packets are in the same flow when they have the same two addresses, whichever "
                    "of them is the source, so that the packets from an address a to an address b and the packets "
                    "from b to a are in one flow. The first address of a flow is the one of its two addresses with "
                    "the smaller value and its second address the one with the larger value; when its packets go "
                    "from an address to the same address, that address is both its first and its second address.")
            reply = "As these are the addresses of the packet that it answers, a reply is in the flow of that packet."
        if spec.has("ttl") and spec.param("ttl", "reply") == "SEND":
            text += (" A reply (see Hop limits) is a packet like the others, in the flow of its own source and "
                     f"destination address. {reply}")
        return text

    def order_text(self, p) -> str:
        if p["order"] == "FIRST":
            return f"The `FLOW` lines come in the order of the first packets of their flows: {FIRST_PACKETS}."
        if p["order"] == "ADDRESS":
            return ("The `FLOW` lines come in the order of the values of their first addresses, the smallest first, "
                    "and lines with the same first address in the order of the values of their second addresses, "
                    "the smallest first.")
        return ("The `FLOW` lines come in the order of their packets, the flow with the most packets first, and flows "
                f"with equal packets in the order of their first packets: {FIRST_PACKETS}.")

    def section(self, spec, p):
        return "\n\n".join([
            "The flow statistics count the packets of the run by flow. " + self.flow_text(spec, p),
            "Every packet of the run, each one with a `PACKET` line in the report, counts in its flow, whatever "
            "its state at the end and however it was created, also a packet that was dropped right after its "
            "`ARRIVE` event. Of the packets of a flow, packets is their number, sent the number of those that are "
            "`SENT` at the end, dropped the number of those that are `DROPPED` at the end, and bytes the sum of the "
            "sizes of those that are `SENT` at the end, each size as it is at the end. A packet in any other state "
            "at the end counts only in packets.",
            "The report has a line per flow that has at least one packet: " + LINE + ", with the first and the "
            "second address of the flow and its counts. " + self.order_text(p) + " When the run has no packet, the "
            "report has no `FLOW` line.",
        ])

    def report_lines(self, spec, p):
        return [f"The flow lines {LINE}, one per flow, in the order that the section Flow statistics gives."]
