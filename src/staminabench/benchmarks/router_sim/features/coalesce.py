"""Coalescing (see engine/features/coalesce.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

SMALLS = (100, 150, 200)
MATCHES = ("DST", "FLOW", "ANY")
MATCH_SUMMARIES = {
    "DST": "Packets now join a train only when they have the destination address of its lead",
    "FLOW": "Packets now join a train only when they have the source and the destination address of its lead",
    "ANY": "Packets now join a train whatever their addresses",
}


class CoalesceDef(FeatureDef):
    NAME = "coalesce"
    TITLE = "Coalescing"
    ADDED = "A port that begins to send a small packet now sends other small packets of its queue with it, as a train"

    def sample_params(self, spec, rnd):
        return {"small": rnd.choice(SMALLS), "max": rnd.choice((2, 3)), "match": rnd.choice(MATCHES)}

    def param_changes(self, spec, p, rnd):
        small = rnd.choice([v for v in SMALLS if v != p["small"]])
        match = rnd.choice([v for v in MATCHES if v != p["match"]])
        return [
            ParamChange("match", match, MATCH_SUMMARIES[match]),
            ParamChange("small", small, f"The packets of a train may now have up to {small} bytes instead of "
                                        f"{p['small']}"),
            ParamChange("max", 5 - p["max"], f"A train now has up to {5 - p['max']} packets instead of {p['max']}"),
        ]

    def match_text(self, p) -> str:
        if p["match"] == "DST":
            return "its destination address is the destination address of the lead"
        if p["match"] == "FLOW":
            return ("its source address is the source address of the lead and its destination address is the "
                    "destination address of the lead")
        return "whatever its addresses"

    def conditions(self, spec, p):
        from staminabench.benchmarks.router_sim.features import active  # the registry imports this module
        small = p["small"]
        conditions = [f"its size is at most {small} bytes", self.match_text(p)]
        if any(d.RESTRICTS_PORTS for d, _ in active(spec)):
            conditions.append("the rules of other sections let the port send it (see Sending)")
        if spec.has("shaper"):
            conditions.append("the size of the lead, the sizes of the followers found before it and its own size "
                              "add up to at most the credit of the port (see Shaping)")
        if spec.has("budget"):
            conditions.append("the used bytes of the port plus the size of the lead, the sizes of the followers found "
                              f"before it and its own size are at most {spec.param('budget', 'budget')} (see Port "
                              "budgets)")
        if spec.has("egress"):
            conditions.append("the filters of the port would not drop it (see Egress filters)")
        return conditions

    def order_text(self, spec) -> str:
        """The rules that only order the packets that a port may send do not keep a packet from being a follower."""
        orderers = [title for name, title in (("llq", "Low-latency queue"), ("starve", "Anti-starvation"))
                    if spec.has(name)]
        if not orderers:
            return ""
        return (" The followers are found in queue order whatever the scheduling policy, and the rules that only "
                f"order the packets that a port may send, those of {and_list(orderers)}, do not keep a packet from "
                "being a follower.")

    def held_text(self, spec) -> str:
        holds = []
        if spec.has("shaper") and spec.param("shaper", "skip") == "HOLD":
            holds.append("its credit holds it (see Shaping)")
        if spec.has("budget") and spec.param("budget", "over") == "WAIT":
            holds.append("its budget stalls it (see Port budgets)")
        if not holds:
            return ""
        return ("A train forms only when the port begins to send the packet that it took: when "
                f"{' or '.join(holds)}, the port begins no packet, and no train is formed. ")

    def rate_text(self, spec) -> str:
        if spec.has("rates"):
            return "the rate of the port at that moment (see Port rates)"
        return str(spec.rate)

    def cut_short_cases(self, spec):
        cases = []
        if spec.has("linkdown"):
            if spec.param("linkdown", "queue") == "FLUSH":
                then = ("so they are queued when the packets of the queue are dropped, and they are dropped with the "
                        "reason `DOWN` too, in queue order")
            else:
                then = "and they stay queued"
            cases.append("When the link of the port goes down while it sends a train (see Link failures), the lead "
                         f"is dropped with the reason `DOWN`, and the followers go back to the queue right then, {then}.")
        if spec.has("preempt"):
            resume = ""
            if spec.param("preempt", "resume") == "RESUME":
                resume = (". The lead keeps the remaining ticks that the port had for the train, so that when a port "
                          "begins to send it again, it is sent alone, with these remaining ticks")
            cases.append("A preemption (see Preemption) looks at the priority of the lead alone, whatever the "
                         "priorities of the followers. When it stops a train, the lead is queued again as Preemption "
                         "says, and right after that the followers go back to the queue as above, each with the place "
                         f"in queue order that it had, so they need not come right after the lead{resume}.")
        if spec.has("noise"):
            again = ("queued again or dropped" if spec.param("noise", "retry") == "RESEND" else
                     "dropped with the reason `ERROR`")
            cases.append("When the link of the port is noisy as the remaining ticks of a train reach 0 (see Noisy "
                         "links), only the lead is lost: the simulator writes `LOST` for the lead alone, and the lead "
                         f"is {again} as Noisy links says. The followers are not lost: right after the lead is "
                         + again.replace("dropped with the reason `ERROR`", "dropped") + ", they go back to the queue "
                         "as above, each with the place in queue order that it had, and no `SENT` or `LOST` event is "
                         "written for them.")
        return cases

    def section(self, spec, p):
        small, n = p["small"], p["max"]
        kept = ""
        if spec.has("preempt") and spec.param("preempt", "resume") == "RESUME":
            kept = (" A packet that a preemption stopped and that keeps remaining ticks of its own (see Preemption) "
                    "is never a follower, and when it is the lead, it has no followers.")
        first = (f"A train is a group of up to {n} packets that a port sends together, as one transmission. In the "
                 "sending step, when a port takes a packet as the Sending section says and is about to begin to "
                 f"send it, and the size of that packet is at most {small} bytes, the packet is a lead, and before "
                 "its `SEND` event the port looks for its followers among the other packets of its queue. It goes "
                 "through them in queue order, the first queued first, and a packet becomes a follower when all of "
                 f"these hold: {'; '.join(self.conditions(spec, p))}. It stops when the lead and its followers are "
                 f"{n} packets, or when no packet is left.{self.order_text(spec)} {self.held_text(spec)}When the lead "
                 "has no follower, the "
                 f"port sends it alone, as the Sending section says.{kept}")
        warm = " unless the port is cold (see Warm-up)" if spec.has("warmup") else ""
        begin = ("When the lead has followers, the port begins to send the train. It begins to send the lead as the "
                 "Sending section says, with its `SEND` event, but with k remaining ticks, where k is the bytes of "
                 "the train, the sum of the sizes of the lead and of its followers, divided by "
                 f"{self.rate_text(spec)}, rounded up. Right after that, and after the rules of other sections on a "
                 "port that begins to send a packet, the followers begin, one after another in the order in which "
                 "they were found: each one leaves the queue and is `SENDING`, the simulator writes `SEND <port> "
                 "<follower>`, and every rule of another section on a port that begins to send a packet acts for "
                 "it as for any packet, right after its `SEND` event. The `SEND` events of the followers do not "
                 f"change the remaining ticks of the port{warm}.")
        if spec.has("cutthrough"):
            begin += (" Trains form only in the sending step: a packet that cuts through (see Cut-through) is the "
                      "only packet of its queue, so it is sent alone.")
        sending = ("A port that sends a train is `BUSY`, and for every rule of another section on the packet that a "
                   "port is sending, that packet is the lead: the followers are `SENDING`, but they are neither "
                   "queued nor the packet that the port is sending. In the transmission step, when the remaining "
                   "ticks of the port reach 0, the port sends the lead as the Sending section says, with its `SENT` "
                   "event and the rules of other sections on a port that sends a packet. Right after that, each "
                   "follower in train order is sent: the simulator writes `SENT <port> <follower>`, the follower "
                   "enters the state `SENT`, the sent packets and the bytes of the port grow by 1 and by its size, "
                   "and every rule of another section on a port that sends a packet acts for it as for any packet, "
                   "right after its `SENT` event.")
        if spec.has("gap"):
            sending += (" When the port is `GAP` right after the `SENT` event of the lead (see Gaps), it stays `GAP` "
                        "with that gap end while its followers are sent. When it is `IDLE` then, it enters the state "
                        "`GAP` right after the `SENT` event of the first follower that needs a gap, as Gaps says for "
                        "any packet that a port sends, with the same gap end, as it is the same tick.")
        if spec.has("rates") and spec.param("rates", "busy") == "REDO":
            sending += (" When a RATE command computes the remaining ticks of a port that sends a train again (see "
                        "Port rates), it computes them from the lead alone: the bytes that the port has still to send "
                        "are the size of the lead minus the bytes that the port sent so far, at least 1, whatever the "
                        "sizes of the followers.")
        if spec.has("histogram") and spec.param("histogram", "sending") == "INCLUDE":
            sending += (" The load of a port that sends a train (see Queue histogram) counts the lead as the packet "
                        "that it is sending, and the followers not at all.")
        short = ("A train is cut short when its lead does not reach its `SENT` event: when the lead is dropped, or "
                 "the port stops sending it, before its remaining ticks reach 0. Then the followers go back to the "
                 "queue of the port at that moment, with no event: each one is `QUEUED` again with the place in "
                 "queue order that it had, whatever the room of the queue, no drop rule acts, and no `FORWARD` "
                 "event is written. A follower that goes back keeps its wait, which grows again in the tally steps "
                 "in which it is queued, and the port sends it later like any queued packet. "
                 + " ".join(self.cut_short_cases(spec)))
        return "\n\n".join([first, begin, sending, short.rstrip()])

    def send_rules(self, spec, p):
        return ["A port that begins to send a small packet may send other small packets of its queue with it, as a "
                "train (see Coalescing)."]

    def transmit_rules(self, spec, p):
        return ["A port that sends a train sends all its packets in one transmission step (see Coalescing)."]

    def port_report_fields(self, spec, p):
        return ["`<followers>` is the number of `SEND` events of followers of trains of the port (see Coalescing)"]

    def shape(self, gen, p, focus):
        """In focus, most packets are small and go to a few destinations, so that queues hold trains."""
        if not focus or not gen.packets:
            return
        hot = [gen.rnd.choice(gen.packets).dst for _ in range(2)]
        small = [s for s in (64, 100, 128, 200) if s <= p["small"]]
        for k in gen.packets:
            if gen.chance(0.6):
                k.size = gen.rnd.choice(small)
            if gen.chance(0.5):
                k.dst = gen.rnd.choice(hot)
