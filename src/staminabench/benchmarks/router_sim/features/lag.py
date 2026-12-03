"""Link bundles (see engine/features/lag.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

SHARE_SUMMARIES = {
    "BOTH": "Both ports of a bundle now take packets from the queue of the other port",
    "ONEWAY": "Only the first port of a bundle now takes packets from the queue of the other port",
}
WHEN_SUMMARIES = {
    "ALWAYS": "A port of a bundle now considers the packets of both queues each time it takes a packet",
    "EMPTY": "A port of a bundle now considers the packets of the other queue only when its own queue has none that "
             "it may send",
}


def restricts_ports(spec) -> bool:
    from staminabench.benchmarks.router_sim.features import active  # the registry imports this module
    return any(d.RESTRICTS_PORTS for d, _ in active(spec))


class LagDef(FeatureDef):
    NAME = "lag"
    TITLE = "Link bundles"
    ADDED = ("Two ports can now form a bundle, whose ports also send the packets of each other's queues, with BOND "
             "and UNBOND commands")

    def sample_params(self, spec, rnd):
        return {"share": rnd.choice(("BOTH", "ONEWAY")), "when": rnd.choice(("ALWAYS", "EMPTY"))}

    def param_changes(self, spec, p, rnd):
        share = "ONEWAY" if p["share"] == "BOTH" else "BOTH"
        when = "EMPTY" if p["when"] == "ALWAYS" else "ALWAYS"
        return [ParamChange("share", share, SHARE_SUMMARIES[share]), ParamChange("when", when, WHEN_SUMMARIES[when])]

    def commands_text(self) -> str:
        return ("Two ports of the router can form a bundle. At tick 0 no port is in a bundle. A `BOND` command bundles "
                "its two ports when the router has both of them, `port` and `with` are two different ports, and "
                "neither of them is in a bundle, whatever the states of the ports: the simulator writes `BONDED "
                "<port> <with>`. The port `port` is then the first port of the bundle and the port `with` its second "
                "port, and each of the two ports is the partner of the other. Otherwise the command changes nothing, "
                "and the simulator writes `BOND_FAILED <port> <with>`, with the two ports of the command. An `UNBOND` "
                "command ends the bundle of its port when the router has that port and the port is in a bundle, "
                "whatever the states of the ports: the simulator writes `UNBONDED <first> <second>`, with the first "
                "port and then the second port of the bundle, and from then on the two ports are in no bundle and "
                "may each form a new bundle. Otherwise the command changes nothing, and the simulator writes "
                "`UNBOND_FAILED <port>`, with the port of the command. A bundle changes only which packets its ports "
                "send. Each port keeps its own queue, with its own bytes and its own room: a packet still asks to "
                "enter the queue of its out port, and it stays in the queue that it entered until it leaves it. A "
                "`BOND` or `UNBOND` command moves no packet and changes the state of no port: a `BUSY` port goes on "
                "sending its packet.")

    def take_text(self, spec, p) -> str:
        if p["share"] == "BOTH":
            who = ("In the sending step, when a port of a bundle takes a packet (see Sending), the packets that it "
                   "considers are those of its own queue and those of the queue of its partner.")
            subject, other, second = "A port of a bundle", "its partner", ""
        else:
            who = ("In the sending step, when the first port of a bundle takes a packet (see Sending), the packets "
                   "that it considers are those of its own queue and those of the queue of the second port of the "
                   "bundle.")
            subject, other = "The first port", "the second port"
            second = (" The second port considers only the packets of its own queue, like a port that is in no "
                      "bundle.")
        if p["when"] == "ALWAYS":
            when = f" {subject} considers the packets of both queues each time it takes a packet."
        else:
            none = ("holds no packet that the rules of the other sections let it send"
                    if restricts_ports(spec) else "is empty")
            when = (f" {subject} considers the packets of the queue of {other} only when its own queue {none}; "
                    "otherwise it considers only the packets of its own queue.") + self.empty_text(spec)
        who += when + second
        return (who + " The packets that a port considers are ordered as if they were all in its own queue: the "
                "scheduling policy orders them as it orders the packets of a queue, packets of the two queues by "
                "their queue order, which is one order over all the queues (see Queues), and every rule of "
                "another section on which packets a port may send, and in which order it considers them, acts on "
                "them in the same way." + self.state_text(spec))

    def empty_text(self, spec) -> str:
        """EMPTY: whether the packets of the own queue that the credit or the budget keeps from being sent count."""
        skipped, taken = [], []
        for name, key, value, words in (("shaper", "skip", "SKIP", "larger than its credit (see Shaping)"),
                                        ("budget", "over", "SKIP", "that does not fit its budget (see Port budgets)")):
            if spec.has(name):
                (skipped if spec.param(name, key) == value else taken).append(words)
        text = ""
        if skipped:
            text += (f" A packet of its own queue {and_list(skipped, 'or')} is not a packet that the rules of the "
                     "other sections let it send, so it does not keep the port from considering the packets of its "
                     "partner.")
        if taken:
            text += (f" A packet of its own queue {and_list(taken, 'or')} is a packet that the rules of the other "
                     "sections let it send, so the port considers only its own queue then, and it may be held or "
                     "stalled for that packet as those sections say.")
        return text

    def state_text(self, spec) -> str:
        states = []
        if spec.has("shaper"):
            states.append("the credit (see Shaping)")
        if spec.has("llq"):
            states.append("the run (see Low-latency queue)")
        if spec.has("roundrobin"):
            states.append("the last priority (see Round robin)")
        if spec.has("wrr"):
            states.append("the turn (see Weighted round robin)")
        if spec.has("drr"):
            states.append("the current priority and the deficits (see Deficit round robin)")
        if spec.has("fairsrc"):
            states.append("the last packet (see Fair sources)")
        if spec.has("wfq"):
            states.append("the virtual time (see Weighted fair queueing)")
        if spec.has("hybrid"):
            states.append("the turn of hybrid scheduling (see Hybrid scheduling)")
        if spec.has("starve") and spec.param("starve", "streak") == "ALTERNATE":
            states.append("whether the last packet that the port began to send was starving (see Anti-starvation)")
        if spec.has("budget"):
            states.append("the used bytes (see Port budgets)")
        if spec.has("warmup"):
            states.append("whether the port is cold (see Warm-up)")
        if not states:
            text = ""
        else:
            text = (f" The state of a port that these rules read or change, {and_list(states)}, is the state of the "
                    "port that takes the packet, whatever the queue that the packet comes from; the state of its "
                    "partner is not read and does not change.")
        if (spec.has("egress") and spec.has("drr") and spec.policy == "DRR"
                and spec.param("drr", "empty") == "ZERO"):
            text += (" A packet of the queue of the partner that the filters of the port drop (see Egress filters) is "
                     "a queued packet of the partner that is dropped: the deficit of its priority at the partner "
                     "becomes 0 when the queue of the partner then holds no other packet of that priority (see Deficit "
                     "round robin).")
        if spec.has("lifo"):
            text += (" The overtake count of a port (see Last-in first-out) grows when its own queue holds a packet "
                     "that comes before the packet that it begins to send, whatever the queue of that packet; the "
                     "queue of its partner does not count.")
        if spec.has("coalesce"):
            text += (" The followers of a lead (see Coalescing) come only from the own queue of the port that "
                     "begins to send the lead, also when the lead comes from the queue of its partner, and they go "
                     "back to that queue when the train is cut short.")
        return text

    def send_text(self, spec) -> str:
        acts = []
        if spec.has("rates"):
            acts.append("Its k (see Sending) is computed with the rate of that port (see Port rates).")
        if spec.has("mirror") and spec.param("mirror", "when") != "ARRIVE":
            acts.append("It is copied when that port has a mirror port (see Port mirroring).")
        again = [title for name, title in (("preempt", "Preemption"), ("noise", "Noisy links")) if spec.has(name)
                 and (name != "noise" or spec.param("noise", "retry") == "RESEND")]
        if spec.has("ecn") and spec.param("ecn", "when") == "SEND":
            acts.append("Whether an ECN-capable packet is marked (see Congestion marks) depends on the bytes of the "
                        "own queue of that port, not on those of the queue that the packet left.")
        if spec.has("preempt") and spec.param("preempt", "resume") == "RESUME":
            acts.append("A packet that a preemption stopped (see Preemption) gets the remaining ticks that it had "
                        "when it was stopped, whichever port of the bundle begins to send it again.")
        if again:
            acts.append(f"When it is queued again ({', '.join(f'see {t}' for t in again)}), it goes back to the "
                        "queue of that port, its out port, not to the queue that it came from.")
        return " ".join([
            "When a port begins to send a packet of the queue of its partner, the simulator writes `SEND <port> "
            "<packet>` with the port that takes it, the packet leaves the queue of the partner and is `SENDING`, and "
            "from then on its out port is the port that sends it. Every rule on a port that begins to send a "
            "packet, sends it or stops sending it acts on the port that sends it."] + acts + [
            "When both ports of a bundle take a packet in the same sending step, they take their turns in the order "
            "in which the sending step takes the ports (see Sending), and the packet that the first of them takes "
            "is no longer queued when the other one takes its packet."])

    def own_text(self, spec, p) -> str:
        notes = []
        states = ["`IDLE`"]
        for name, state in (("linkdown", "`DOWN`"), ("sleep", "`ASLEEP` or `WAKING`"), ("gap", "`GAP`"),
                            ("drain", "`OFF`")):
            if spec.has(name):
                states.append(state)
        partner = ("its partner may still take the packets of its queue, as said above" if p["share"] == "BOTH" else
                   "when it is the second port of its bundle, the first port may still take the packets of its queue, "
                   "as said above, and when it is the first port, its packets wait for it, as the second port takes "
                   "no packet of the queue of the first port")
        if len(states) > 1:
            notes.append(f"A port that is not `IDLE`, such as a port that is {and_list(states[1:], 'or')}, takes no "
                         f"packet, but {partner}.")
        if spec.has("pause"):
            notes.append("A port that is paused (see Pause frames) takes from the queue of its partner only the "
                         "packets that it may take from its own queue, and "
                         + ("its partner may take the packets of its queue as said above." if p["share"] == "BOTH"
                            else "the first port of a bundle may take the packets of the queue of the second port "
                                 "as said above, whether the second port is paused or not."))
        if spec.has("shaper") and spec.param("shaper", "skip") == "SKIP":
            notes.append("A port that takes no packet is held (see Shaping) only when the rules of the other sections "
                         "let it send one or more packets of its own queue: the packets of the queue of its partner "
                         "do not count for that.")
        if spec.has("budget") and spec.param("budget", "over") == "SKIP":
            notes.append("A port that takes no packet is stalled (see Port budgets) only when the rules of the other "
                         "sections let it send one or more packets of its own queue: the packets of the queue of its "
                         "partner do not count for that, also when none of them fits its budget.")
        if spec.has("drr"):
            text = ("When the scheduling policy is `DRR`, a priority has a packet when a packet that the port "
                    "considers has that priority")
            if spec.param("drr", "empty") == "ZERO":
                text += (", but the rule that makes the deficit of a priority 0 when the queue of the port holds no "
                         "other packet of that priority reads only the own queue of the port that begins to send the "
                         "packet")
            notes.append(text + " (see Deficit round robin).")
        if spec.has("cutthrough"):
            notes.append("A packet cuts through (see Cut-through) only at the port whose queue it enters, when it is "
                         "the only packet of that queue, whatever the queue of the partner of that port holds.")
        if spec.has("preempt"):
            notes.append("A packet of priority 1 that enters the queue of a port stops only a packet that this port "
                         "is sending (see Preemption), not one that its partner is sending.")
        if spec.has("drain"):
            notes.append("A draining port (see Draining) takes the packets of the queue of its partner as any port "
                         "does, and it turns `OFF` when it is `IDLE` and its own queue is empty, whatever the queue "
                         "of its partner holds.")
        if spec.has("sleep"):
            notes.append("The idle count of a port (see Sleeping ports) reads only its own queue.")
        if spec.has("fragment"):
            notes.append("The MTU of a port (see Fragmentation) limits only the packets that ask to enter its queue: "
                         "a port may begin to send a packet of the queue of its partner that is larger than its own "
                         "MTU.")
        return " ".join(["Every other rule that reads the queue of a port reads only its own queue: its packets, its "
                         "bytes, its room, and whether it is empty."] + notes)

    def section(self, spec, p):
        return "\n\n".join([self.commands_text(), self.take_text(spec, p), self.send_text(spec),
                            self.own_text(spec, p)])

    def commands(self, spec, p):
        return ["`BOND at=<tick> port=<port> with=<port>`: the two ports form a bundle (see Link bundles).",
                "`UNBOND at=<tick> port=<port>`: the bundle of the port ends (see Link bundles)."]

    def events(self, spec, p):
        return [Event("BONDED", "port, port", "A BOND command bundled the two ports: the first port and the second "
                                              "port of the bundle."),
                Event("BOND_FAILED", "port, port", "A BOND command could not take effect."),
                Event("UNBONDED", "port, port", "An UNBOND command ended the bundle of the two ports: its first port "
                                                "and its second port."),
                Event("UNBOND_FAILED", "port", "An UNBOND command could not take effect.")]

    def send_rules(self, spec, p):
        if p["share"] == "BOTH":
            return ["A port of a bundle may also take the packets of the queue of its partner (see Link bundles)."]
        return ["The first port of a bundle may also take the packets of the queue of the second port (see Link "
                "bundles)."]

    def port_report_fields(self, spec, p):
        return ["`<partner>` is the partner of the port at the end (see Link bundles), or `-` when the port is in no "
                "bundle at the end",
                "`<taken>` is the number of times that the port began to send a packet of the queue of its partner"]

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        commands = []
        n = rnd.randint(1, 3) if focus else rnd.choice((0, 1, 1))
        for _ in range(n):
            tick = 0 if gen.chance(0.6) else rnd.randint(1, 12)
            first = gen.port()
            second = first if gen.chance(0.05) else gen.port()
            commands.append((tick, f"BOND at={tick} port={first} with={second}"))
            if gen.chance(0.3):
                stop = min(gen.end - 1, tick + rnd.randint(2, 10))
                commands.append((stop, f"UNBOND at={stop} port={rnd.choice((first, second, gen.port()))}"))
        return commands
