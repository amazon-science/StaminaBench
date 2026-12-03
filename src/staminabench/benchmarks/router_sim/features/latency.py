"""Latency (see engine/features/latency.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange

STAT_FIELDS = {"MEAN": "meanlatency", "MEDIAN": "medianlatency"}


class LatencyDef(FeatureDef):
    NAME = "latency"
    TITLE = "Latency"
    ADDED = "The report now gives the latency of every sent packet and the latencies of the packets of each port"

    def sample_params(self, spec, rnd):
        return {"start": rnd.choice(("CREATED", "QUEUED")), "stat": rnd.choice(("MEAN", "MEDIAN"))}

    def param_changes(self, spec, p, rnd):
        start = "QUEUED" if p["start"] == "CREATED" else "CREATED"
        stat = "MEDIAN" if p["stat"] == "MEAN" else "MEAN"
        return [
            ParamChange("start", start,
                        "The latency of a sent packet is now counted from the tick at which it entered a queue, "
                        "instead of the tick at which it was created" if start == "QUEUED" else
                        "The latency of a sent packet is now counted from the tick at which it was created, instead "
                        "of the tick at which it entered a queue"),
            ParamChange("stat", stat,
                        "The second latency field of a PORT line now gives the median latency of the port, instead "
                        "of the mean" if stat == "MEDIAN" else
                        "The second latency field of a PORT line now gives the mean latency of the port, instead of "
                        "the median"),
        ]

    def start_text(self, spec, p) -> str:
        if p["start"] == "CREATED":
            text = ("Its start tick is the tick at which it was created, the `at` of its command for a packet of a "
                    "PACKET command")
            if spec.has("ttl") and spec.param("ttl", "reply") == "SEND":
                text += " and the tick of the forwarding step that created it for a reply (see Hop limits)"
            return text + ", so that the ticks in which it waited in the ingress queue count."
        return ("Its start tick is the tick at which it entered a queue, the tick of its first `FORWARD` event, so "
                "that the ticks in which it waited in the ingress queue do not count.")

    def stat_text(self, p) -> str:
        if p["stat"] == "MEAN":
            return ("The mean latency of a port is the sum of its latencies divided by their number, rounded down.")
        return ("The median latency of a port is found with its latencies sorted from the smallest to the largest, "
                "equal latencies side by side, each one as many times as packets have it: when there are n of them, "
                "it is the latency at place ⌈n / 2⌉ of that order, counting from 1, so that it is the latency in the "
                "middle when n is odd and the smaller of the two latencies in the middle when n is even.")

    def section(self, spec, p):
        stat = "mean" if p["stat"] == "MEAN" else "median"
        return "\n\n".join([
            "A packet that is `SENT` at the end has a latency, its finish tick, the tick of its `SENT` event, minus "
            "its start tick. " + self.start_text(spec, p) + " A packet in any other state at the end has no "
            "latency, also one that a port began to send and did not finish.",
            "The latencies of a port are the latencies of the packets that it sent, those whose `SENT` event names "
            "the port, one per packet. The largest latency of a port is the largest of its latencies. "
            + self.stat_text(p) + f" A port that sent no packet has no latencies, and both its largest and its "
            f"{stat} latency are `-`.",
        ])

    def packet_report_fields(self, spec, p):
        return ["`<latency>` is the latency of the packet, or `-` when it has none (see Latency)"]

    def port_report_fields(self, spec, p):
        stat = "mean" if p["stat"] == "MEAN" else "median"
        return ["`<maxlatency>` is the largest latency of the port, or `-` (see Latency)",
                f"`<{STAT_FIELDS[p['stat']]}>` is the {stat} latency of the port, or `-` (see Latency)"]
