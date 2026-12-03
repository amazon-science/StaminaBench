"""Source limits (see engine/features/ratelimit.py)."""

from staminabench.benchmarks.router_sim.features.arrival import arrival_place
from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import packets_text

WINDOWS = (3, 4, 5, 6)
COUNTS = (3, 4, 5)


class RatelimitDef(FeatureDef):
    NAME = "ratelimit"
    TITLE = "Source limits"
    ADDED = "The number of packets that may arrive from one source address in a window of ticks is now limited"

    def sample_params(self, spec, rnd):
        return {"window": rnd.choice(WINDOWS), "count": rnd.choice(COUNTS), "scope": rnd.choice(("SOURCE", "FLOW")),
                "windows": rnd.choice(("FIXED", "SLIDING"))}

    def param_changes(self, spec, p, rnd):
        window = rnd.choice([v for v in WINDOWS if v != p["window"]])
        count = rnd.choice([v for v in COUNTS if v != p["count"]])
        w = p["window"]
        return [
            ParamChange("scope", "FLOW", "Packets from one source to different destinations now count apart for the "
                                         "source limit") if p["scope"] == "SOURCE" else
            ParamChange("scope", "SOURCE", "Packets from one source to different destinations now count together for "
                                           "the source limit"),
            ParamChange("windows", "SLIDING", f"The source limit now counts the packets of the last {w} ticks, a "
                                              "window that moves with each tick") if p["windows"] == "FIXED" else
            ParamChange("windows", "FIXED", f"The source limit now counts the packets of fixed windows of {w} ticks "
                                            "from tick 0"),
            ParamChange("window", window, f"The window of the source limit is now {window} ticks long instead of "
                                          f"{w}"),
            ParamChange("count", count, f"Up to {count} packets per window now pass the source limit, instead of "
                                        f"{p['count']}"),
        ]

    def section(self, spec, p):
        w, count = p["window"], p["count"]
        if p["windows"] == "FIXED":
            window = (f"Time is cut into windows of {w} ticks, from tick 0: window 0 holds the ticks 0 to {w - 1}, "
                      f"window 1 the ticks {w} to {2 * w - 1}, and so on. The window of tick t is the window that "
                      "holds it.")
        else:
            window = (f"The window of tick t is the last {w} ticks up to t: the ticks from t − {w - 1} to t, "
                      "including t.")
        if p["scope"] == "SOURCE":
            group = ("The packets of a source are the packets whose source address is that address.")
            same = "its source"
        else:
            group = ("A flow is a pair of a source address and a destination address, and the packets of a flow are "
                     "the packets with that source address and that destination address.")
            same = "its flow"
        return "\n\n".join([
            f"{window} {group} When a packet arrives, it is checked: when {packets_text(count)} of {same} have "
            "already passed the check at ticks of the window of the current tick, the packet is dropped with the "
            "reason `LIMITED`. Otherwise it passes the check, and the rules after this one see it. "
            + arrival_place(spec, self.NAME),
            "A packet that is dropped with the reason `LIMITED` does not pass the check, and a packet that passed it "
            "counts even when it is dropped later. A packet that the router creates has no `ARRIVE` event: it is not "
            "checked and does not count.",
        ])

    def drop_reasons(self, spec, p):
        what = "its source" if p["scope"] == "SOURCE" else "its flow"
        return [("LIMITED", f"too many packets of {what} arrived in a window (see Source limits)")]

    def packet_rules(self, spec, p):
        what = "its source" if p["scope"] == "SOURCE" else "its flow"
        return [f"A packet that arrives when many packets of {what} arrived shortly before may be dropped (see Source "
                "limits)."]

    def report_lines(self, spec, p):
        if p["scope"] == "SOURCE":
            return ["A line per source address that had packets dropped with the reason `LIMITED`, in the order of "
                    "the values of the addresses, the smallest first: `LIMITED <source> <drops>`, where drops is the "
                    "number of packets of that source dropped with the reason `LIMITED`. A source with no such packet "
                    "has no line."]
        return ["A line per flow that had packets dropped with the reason `LIMITED`, in the order of the values of "
                "their source addresses, the smallest first, and of flows with the same source address in the order "
                "of the values of their destination addresses: `LIMITED <source> <destination> <drops>`, where drops "
                "is the number of packets of that flow dropped with the reason `LIMITED`. A flow with no such packet "
                "has no line."]

    def shape(self, gen, p, focus):
        """A few chatty sources (and flows), so that the limit acts."""
        rnd = gen.rnd
        talkers = [(gen.address(), gen.address()) for _ in range(rnd.randint(1, 3))]
        for packet in gen.packets:
            if gen.chance(0.65 if focus else 0.05):
                packet.src, dst = rnd.choice(talkers)
                if p["scope"] == "FLOW" or gen.chance(0.5):
                    packet.dst = dst
