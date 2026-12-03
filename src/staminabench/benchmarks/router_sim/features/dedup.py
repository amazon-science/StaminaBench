"""Duplicates (see engine/features/dedup.py)."""

from staminabench.benchmarks.router_sim.features.arrival import arrival_place
from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list, router_creates

WINDOWS = (2, 3, 4, 5)


class DedupDef(FeatureDef):
    NAME = "dedup"
    TITLE = "Duplicates"
    ADDED = "A packet that repeats a packet that arrived shortly before is now dropped as a duplicate"

    def sample_params(self, spec, rnd):
        return {"window": rnd.choice(WINDOWS), "count": rnd.choice(("ANY", "KEPT")),
                "ports": rnd.choice(("ANY", "SAME"))}

    def param_changes(self, spec, p, rnd):
        window = rnd.choice([v for v in WINDOWS if v != p["window"]])
        return [
            ParamChange("count", "KEPT", "Only an earlier packet that is not dropped now makes a packet a "
                                         "duplicate") if p["count"] == "ANY" else
            ParamChange("count", "ANY", "An earlier packet now makes a packet a duplicate also when it was "
                                        "dropped"),
            ParamChange("ports", "SAME", "Only an earlier packet that arrived on the same port now makes a packet "
                                         "a duplicate") if p["ports"] == "ANY" else
            ParamChange("ports", "ANY", "An earlier packet now makes a packet a duplicate whatever port it arrived "
                                        "on"),
            ParamChange("window", window, f"Duplicates are now looked for among the packets of the last {window} "
                                          f"ticks instead of {p['window']}"),
        ]

    def earlier_text(self, spec, p) -> str:
        if p["count"] == "KEPT":
            states = ["`WAITING`", "`QUEUED`", "`SENDING`", "`SENT`"] + [
                f"`{state}`" for name, state in (("local", "DELIVERED"), ("arp", "PARKED")) if spec.has(name)]
            return ("An earlier packet that is `DROPPED` at the moment of the check does not count, whatever its "
                    "reason and whenever it was dropped, but an earlier packet in any other state counts, such as "
                    f"{and_list(states, 'or')}.")
        dropped = ["`DUPLICATE`"] + (["`DOWN`"] if spec.has("linkdown") else [])
        return ("Every earlier packet counts, whatever its state at the moment of the check, also one that was "
                f"dropped, even right after its `ARRIVE` event, such as with the reason {and_list(dropped, 'or')}.")

    def section(self, spec, p):
        w = p["window"]
        port = " and on the same in port, the port `in` of its PACKET command," if p["ports"] == "SAME" else ""
        return "\n\n".join(s for s in [
            "When a packet arrives, it is checked for duplicates. The earlier packets of a packet are the packets "
            "whose `ARRIVE` events came before its own, at an earlier tick or earlier at the same tick, but for the "
            "packets that are dropped with the reason `NOPORT`, which are never earlier packets. A packet arrives at "
            "the tick of its `ARRIVE` event. The packet is a duplicate when an earlier packet arrived at a tick from "
            f"t − {w - 1} to t,{port} "
            "with the same source address, the same destination address and the same size as the packet, each of "
            "the three as the earlier packet had it when it arrived, whatever happened to it later. "
            + self.earlier_text(spec, p) + " A duplicate is dropped with the reason `DUPLICATE`. "
            + arrival_place(spec, self.NAME),
            "A packet that the router creates has no `ARRIVE` event: it is never checked, and it is never an earlier "
            "packet of another packet." if router_creates(spec) else "",
        ] if s)

    def drop_reasons(self, spec, p):
        return [("DUPLICATE", "it repeated a packet that arrived shortly before (see Duplicates)")]

    def packet_rules(self, spec, p):
        return ["A packet that arrives with the source address, the destination address and the size of a packet "
                "that arrived shortly before may be dropped (see Duplicates)."]

    def port_report_fields(self, spec, p):
        return ["`<dups>` is the number of packets dropped with the reason `DUPLICATE` whose in port is the port"]

    # Workloads

    def shape(self, gen, p, focus):
        """Some packets repeat the source, destination and size of a packet of the last ticks, on its port or not."""
        rnd = gen.rnd
        for k in gen.packets:
            if not gen.chance(0.35 if focus else 0.08):
                continue
            earlier = [e for e in gen.packets if e is not k and 0 <= k.tick - e.tick <= p["window"] + 1]
            if not earlier:
                continue
            e = rnd.choice(earlier)
            k.src, k.dst, k.size = e.src, e.dst, e.size
            if gen.chance(0.5):
                k.port = e.port
