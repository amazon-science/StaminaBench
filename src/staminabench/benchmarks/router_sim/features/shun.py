"""Shunning (see engine/features/shun.py)."""

from staminabench.benchmarks.router_sim.features.arrival import arrival_place
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.nat import origin_text
from staminabench.benchmarks.router_sim.texts import and_list, router_creates

LIMITS = (3, 4)
WINDOWS = (4, 5, 6, 8)
HOLDS = (3, 4, 5, 6)
# The features that create packets right after a DROP event, with the event that they write then.
AFTER_DROP = (("ttl", "`REPLY` (see Hop limits)", "reply"), ("blackhole", "`UNREACH` (see Null routes)", "reply"))


class ShunDef(FeatureDef):
    NAME = "shun"
    TITLE = "Shunning"
    ADDED = "A source address whose packets are dropped often is now shunned for a while"

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "window": rnd.choice(WINDOWS), "hold": rnd.choice(HOLDS),
                "count": rnd.choice(("ANY", "QUEUE")), "block": rnd.choice(("SOURCE", "BOTH"))}

    def param_changes(self, spec, p, rnd):
        window = rnd.choice([v for v in WINDOWS if v != p["window"]])
        hold = rnd.choice([v for v in HOLDS if v != p["hold"]])
        return [
            ParamChange("count", "QUEUE", "Only the drops with the reasons `FULL` and `PUSHED` now count toward "
                                          "shunning a source") if p["count"] == "ANY" else
            ParamChange("count", "ANY", "Every drop but those with the reason `SHUNNED` now counts toward shunning "
                                        "a source"),
            ParamChange("block", "BOTH", "The packets sent to a shunned address are now dropped too")
            if p["block"] == "SOURCE" else
            ParamChange("block", "SOURCE", "The packets sent to a shunned address are now no longer dropped, only "
                                           "those sent from it"),
            ParamChange("limit", 7 - p["limit"], f"A source is now shunned at {7 - p['limit']} strikes instead of "
                                                 f"{p['limit']}"),
            ParamChange("window", window, f"The strikes of a source now count for {window} ticks instead of "
                                          f"{p['window']}"),
            ParamChange("hold", hold, f"A shun now lasts {hold} ticks instead of {p['hold']}"),
        ]

    def strike_text(self, spec, p) -> str:
        if p["count"] == "ANY":
            which = ("Every time a packet is dropped, whatever the reason but `SHUNNED`, the drop is a strike of the "
                     "source address of the packet, at the tick of the drop. A drop with the reason `SHUNNED` is "
                     "never a strike.")
        else:
            which = ("Every time a packet is dropped with the reason `FULL` or `PUSHED`, the drop is a strike of the "
                     "source address of the packet, at the tick of the drop. A drop with any other reason is not a "
                     "strike.")
        return " ".join(s for s in [
            which,
            "This holds in every step, whatever the state of the packet when it is dropped"
            + (", and whether a PACKET command or the router created it." if router_creates(spec) else "."),
            origin_text(spec),
        ] if s)

    def shun_text(self, spec, p) -> str:
        limit, window, hold = p["limit"], p["window"], p["hold"]
        # Only drops with the reasons TTL and NULLED lead to these events, and they are strikes only under ANY.
        after = [event for name, event, key in AFTER_DROP if spec.has(name) and spec.param(name, key) == "SEND"
                 and p["count"] == "ANY"]
        first = ""
        if after:
            first = (" The `SHUN` event comes right after the `DROP` event, before any other event that the drop "
                     f"leads to, such as {and_list(after, 'or')}.")
        return (f"Right after the `DROP` event of a strike, when its address then has {limit} or more strikes at "
                f"ticks from t − {window - 1} to t, this strike included, and it is not shunned, it is shunned for "
                f"{hold} ticks: the ticks t to t + {hold - 1}. The simulator writes `SHUN <address> <until>`, with "
                f"the address and the last tick of its shun, t + {hold - 1}.{first} A strike of an address that is "
                "shunned changes nothing but the strikes of the address, and the strikes of an address stay when it "
                "is shunned and when its shun ends: after its shun has ended, its next strike shuns it again when it "
                f"then has {limit} or more strikes at ticks from t − {window - 1} to t, counting those from before "
                "and during the shun.")

    def block_text(self, spec, p) -> str:
        if p["block"] == "SOURCE":
            what = "When a packet arrives and its source address is shunned, it is dropped with the reason `SHUNNED`."
        else:
            what = ("When a packet arrives and its source address or its destination address is shunned, or both, "
                    "it is dropped with the reason `SHUNNED`.")
        return " ".join(s for s in [
            what, arrival_place(spec, self.NAME),
            "A packet that the router creates has no `ARRIVE` event: it is never dropped with the reason `SHUNNED`, "
            "but its drops are strikes like the others." if router_creates(spec) else "",
        ] if s)

    def end_text(self, spec, p) -> str:
        return ("In the tally step of the last tick of a shun, after the waits and the busy ticks grew, the shun "
                "ends: the simulator writes `UNSHUN <address>`, and the address is no longer shunned. When several "
                "shuns end at the same tick, their `UNSHUN` events come in the order of the values of the "
                "addresses, the smallest first.")

    def section(self, spec, p):
        return "\n\n".join([self.strike_text(spec, p), self.shun_text(spec, p), self.block_text(spec, p),
                            self.end_text(spec, p)])

    def events(self, spec, p):
        return [Event("SHUN", "address, tick", "The address was shunned, up to the tick, the last tick of its shun."),
                Event("UNSHUN", "address", "The shun of the address ended.")]

    def drop_reasons(self, spec, p):
        if p["block"] == "SOURCE":
            return [("SHUNNED", "it arrived from a shunned address (see Shunning)")]
        return [("SHUNNED", "it arrived from or for a shunned address (see Shunning)")]

    def packet_rules(self, spec, p):
        if p["block"] == "SOURCE":
            return ["A packet that arrives from a shunned address is dropped (see Shunning)."]
        return ["A packet that arrives from or for a shunned address is dropped (see Shunning)."]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the shuns whose last tick is t end (see Shunning)."]}

    def report_lines(self, spec, p):
        return ["A line per address that had a strike, in the order of the values of the addresses, the smallest "
                "first: `OFFENDER <address> <strikes> <shuns>`, where strikes is the number of its strikes during "
                "the run and shuns the number of times that it was shunned. Another address has no such line."]

    # Workloads

    def shape(self, gen, p, focus):
        """A few noisy sources that send much to one network, so that their packets are dropped, and that send again
        later."""
        if not focus and not gen.chance(0.3):
            return
        rnd = gen.rnd
        noisy = [gen.address() for _ in range(rnd.randint(1, 2))]
        hot = rnd.choice([k.dst for k in gen.packets])
        for k in gen.packets:
            if gen.chance(0.5 if focus else 0.25):
                k.src = rnd.choice(noisy)
                if gen.chance(0.6):
                    k.dst = hot
                    k.size = max(k.size, rnd.choice((300, 400, 500)))
        if focus and gen.routes:
            self.burst(gen, p, gen.address())

    def burst(self, gen, p, noisy):
        """Packets of other sources fill the queue of one routed network at a tick, and in the next ticks another
        noisy source, which sends nothing else, sends packets of different sizes there, which do not fit: drops of the
        queues, which are strikes under every count, no duplicates, and no bytes of a quota."""
        from staminabench.benchmarks.router_sim.sessions import host_in  # sessions imports the registry
        rnd = gen.rnd
        route = rnd.choice([r for r in gen.routes if r.tick == 0] or gen.routes)
        target = host_in(rnd, route.net, route.length)
        start = rnd.randint(route.tick, 10)
        fillers = gen.spec.buffer // 400 + 2
        chosen = rnd.sample(gen.packets, min(len(gen.packets), fillers + p["limit"] + 1))
        for n, k in enumerate(chosen):
            k.dst = target
            if n < fillers:
                k.tick, k.size = start, 500
            else:
                k.tick, k.src, k.size = start + 1 + (n - fillers) // 2, noisy, 400 + 20 * (n - fillers)
