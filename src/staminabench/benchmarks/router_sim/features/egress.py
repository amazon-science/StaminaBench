"""Egress filters (see engine/features/egress.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import net_text
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

MODE_SUMMARIES = {
    "DENY": "A port now drops the packets that one of its filters matches, and sends the others",
    "ALLOW": "A port that has filters now sends only the packets that one of its filters matches, and drops the "
             "others",
}
AGAIN_SUMMARIES = {
    "NEXT": "A port that drops a packet for its filters now takes its next packet in the same sending step",
    "WAIT": "A port that drops a packet for its filters now begins no packet in that sending step",
}


class EgressDef(FeatureDef):
    NAME = "egress"
    TITLE = "Egress filters"
    ADDED = ("Ports can now have egress filters, which drop packets instead of sending them, with FILTER and UNFILTER "
             "commands")

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("DENY", "DENY", "ALLOW")), "again": rnd.choice(("NEXT", "WAIT"))}

    def param_changes(self, spec, p, rnd):
        mode = "ALLOW" if p["mode"] == "DENY" else "DENY"
        again = "WAIT" if p["again"] == "NEXT" else "NEXT"
        return [ParamChange("mode", mode, MODE_SUMMARIES[mode]), ParamChange("again", again, AGAIN_SUMMARIES[again])]

    def list_text(self) -> str:
        return ("Each port has a list of filters, and each filter has a network. At tick 0 every list is empty. A "
                "`FILTER` command adds a filter with the network `net` at the end of the list of the port `port`, "
                "when the router has that port and its list has no filter with that network, whatever the state of "
                "the port: the simulator writes `FILTER_SET <port> <network>`. An `UNFILTER` command removes the "
                "filter with the network `net` from the list of the port `port`, when the router has that port and "
                "its list has a filter with that network: the simulator writes `FILTER_GONE <port> <network>`, and "
                "the other filters keep their order. Otherwise either command changes nothing, and the simulator "
                "writes `FILTER_FAILED <port> <network>`, with the port and the network of the command. Each filter "
                "has hits, 0 when it is added. A filter that is removed and added again is a new filter: it is last "
                "in the list, with 0 hits.")

    def check_text(self, p) -> str:
        if p["mode"] == "DENY":
            which = ("When a filter of the port matches the packet, the packet is filtered. A packet that no filter "
                     "of the port matches is not filtered.")
        else:
            which = ("When the port has one or more filters and none of them matches the packet, the packet is "
                     "filtered. A packet that a filter of the port matches is not filtered, and neither is a packet "
                     "that a port with no filter takes.")
        if p["again"] == "NEXT":
            again = ("Then the port takes its next packet in the same step, of the packets that are left, as the "
                     "Sending section says and with every rule of the other sections, as it took the first one, and "
                     "it checks that packet against its filters in the same way. This goes on until the port begins "
                     "to send a packet that is not filtered, or finds no packet to take.")
        else:
            again = ("Then the port begins no packet in this step, whatever else its queue holds: its other packets "
                     "stay queued, and it takes a packet again in the next sending step in which it is `IDLE`.")
        return ("In the sending step, each time a port takes a packet (see Sending), before it begins to send it, "
                "the port checks the packet against its filters. A filter matches the packet when the destination "
                "address of the packet matches the network of the filter. The first filter in the list of the port "
                "that matches the packet, if any, gets a hit: its hits grow by 1. " + which + " A packet that is not "
                "filtered is sent as the Sending section says. A filtered packet is dropped with the reason "
                "`FILTERED` at once, with its out port as it was: the port does not begin to send it, and no `SEND` "
                "event is written for it. " + again)

    def meeting_text(self, spec, p) -> str:
        notes = []
        states = []
        if spec.has("shaper"):
            states.append("its credit does not go down (see Shaping)")
        if spec.has("llq"):
            states.append("its run does not change (see Low-latency queue)")
        if spec.has("roundrobin"):
            states.append("its last priority does not change (see Round robin)")
        if spec.has("wrr"):
            states.append("its turn does not change (see Weighted round robin)")
        if spec.has("fairsrc"):
            states.append("its last packet does not change (see Fair sources)")
        if spec.has("wfq"):
            states.append("its virtual time does not change (see Weighted fair queueing)")
        if spec.has("hybrid"):
            states.append("its turn of hybrid scheduling does not change (see Hybrid scheduling)")
        if spec.has("lifo"):
            states.append("its overtake count does not grow (see Last-in first-out)")
        if spec.has("starve"):
            states.append("the packet does not count as a starving packet that the port began to send (see "
                          "Anti-starvation)")
        if spec.has("budget") and spec.param("budget", "count") == "SEND":
            states.append("its used bytes do not grow (see Port budgets)")
        if spec.has("warmup"):
            states.append("a cold port stays cold and its remaining ticks do not grow (see Warm-up)")
        if spec.has("ecn") and spec.param("ecn", "when") == "SEND":
            states.append("the packet is not marked (see Congestion marks)")
        if spec.has("mirror") and spec.param("mirror", "when") != "ARRIVE":
            states.append("the packet is not copied (see Port mirroring)")
        if states:
            notes.append("As the port does not begin to send a filtered packet, nothing happens to the port that "
                         f"happens when a port begins to send a packet: {and_list(states)}.")
        if spec.has("drr"):
            text = ("When the scheduling policy is `DRR`, the deficit of the priority of a filtered packet does not go "
                    "down by its size, but the port found the priority to serve before it took the packet, so the "
                    "current priority and the deficits keep the values that this search gave them (see Deficit "
                    "round robin).")
            if spec.param("drr", "empty") == "ZERO":
                text += (" A filtered packet is a queued packet that is dropped, so the deficit of its priority at "
                         "its out port becomes 0 when the queue of that port then holds no other packet of that "
                         "priority.")
            if p["again"] == "NEXT":
                text += " When the port takes its next packet, it searches for the priority to serve again from there."
            notes.append(text)
        if spec.has("shaper"):
            if spec.param("shaper", "skip") == "HOLD":
                text = ("When the credit of a port is smaller than the size of the packet that it takes, the port is "
                        "held (see Shaping) before it checks the packet against its filters: the packet is not "
                        "checked in that step and stays queued.")
                if p["again"] == "NEXT":
                    text += " This holds for the next packet that the port takes after a filtered packet too."
            else:
                text = ("A port passes over the packets that are larger than its credit (see Shaping), and checks "
                        "only the packet that it takes.")
                if p["again"] == "NEXT":
                    text += (" When, after a filtered packet, the port finds no packet to take, it is held when "
                             "Shaping says so, as for its first packet.")
            if p["again"] == "WAIT":
                text += " A port that begins no packet in a step because it filtered a packet is not held in that step."
            notes.append(text)
        if spec.has("budget"):
            if spec.param("budget", "over") == "WAIT":
                text = ("When the packet that a port takes does not fit its budget, the port is stalled (see Port "
                        "budgets) before it checks the packet against its filters: the packet is not checked in that "
                        "step and stays queued.")
                if p["again"] == "NEXT":
                    text += " This holds for the next packet that the port takes after a filtered packet too."
            else:
                text = ("A port passes over the packets that do not fit its budget (see Port budgets), and checks only "
                        "the packet that it takes.")
                if p["again"] == "NEXT":
                    text += (" When, after a filtered packet, the port finds no packet to take, it is stalled when "
                             "Port budgets says so, as for its first packet.")
            notes.append(text)
        if spec.has("coalesce"):
            notes.append("A port checks the packet that it takes against its filters before it forms a train with it "
                         "(see Coalescing): a filtered packet is dropped as said above and is no lead, and when the "
                         "packet is not filtered, its check, with the hit of its filter, happens once, whether it "
                         "becomes a lead or not. A queued packet that the filters of the port would drop never joins "
                         "a train as a follower: it stays queued, and it is checked when the port takes it. A "
                         "follower is not checked, so it gives no filter a hit.")
        if spec.has("lag"):
            notes.append("A port of a bundle checks the packets that it takes from the queue of its partner against "
                         "its own filters (see Link bundles). Such a packet, when it is filtered, is dropped from the "
                         "queue of the partner, and the partner stays its out port.")
        if spec.has("cutthrough"):
            notes.append("Filters act only in the sending step: a packet that cuts through (see Cut-through) is never "
                         "checked against them, and they do not keep a packet from cutting through.")
        return " ".join(notes)

    def section(self, spec, p):
        return "\n\n".join(s for s in (self.list_text(), self.check_text(p), self.meeting_text(spec, p)) if s)

    def commands(self, spec, p):
        return ["`FILTER at=<tick> port=<port> net=<network>`: the port gets a filter with the network (see Egress "
                "filters).",
                "`UNFILTER at=<tick> port=<port> net=<network>`: the port loses its filter with the network (see "
                "Egress filters)."]

    def workload_notes(self, spec, p):
        return ["In the network of a FILTER or UNFILTER command, every bit of the address after the first bits, as "
                "many as its length, is 0."]

    def events(self, spec, p):
        return [Event("FILTER_SET", "port, network", "A FILTER command gave the port a filter with the network."),
                Event("FILTER_GONE", "port, network", "An UNFILTER command removed the filter with the network from "
                                                      "the port."),
                Event("FILTER_FAILED", "port, network", "A FILTER or UNFILTER command could not take effect.")]

    def drop_reasons(self, spec, p):
        return [("FILTERED", "a port took it in the sending step, and the filters of that port dropped it (see Egress "
                             "filters)")]

    def send_rules(self, spec, p):
        if p["mode"] == "DENY":
            return ["A port drops the packets that its filters match instead of sending them (see Egress filters)."]
        return ["A port that has filters drops the packets that none of them matches instead of sending them (see "
                "Egress filters)."]

    def port_report_fields(self, spec, p):
        return ["`<filtered>` is the number of packets that the port took and dropped with the reason `FILTERED`"]

    def report_lines(self, spec, p):
        return ["A line per filter at the end, port by port in port order, and the filters of a port in list order: "
                "`FILTER <port> <network> <hits>`, with the hits of the filter. There is no such line when no port "
                "has a filter."]

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        commands = []
        used = []
        n = rnd.randint(2, 4) if focus else rnd.choice((0, 1, 1, 2))
        for _ in range(n):
            tick = 0 if gen.chance(0.5) else rnd.randint(1, 14)
            port = gen.port()
            if used and gen.chance(0.15):
                port, net = rnd.choice(used)
            elif gen.chance(0.6):
                net = net_text(*rnd.choice(gen.nets))
            elif gen.chance(0.8) and gen.packets:
                net = net_text(rnd.choice(gen.packets).dst, 32)
            else:
                net = f"{rnd.choice((8, 9, 77))}.0.0.0/8"
            used.append((port, net))
            commands.append((tick, f"FILTER at={tick} port={port} net={net}"))
            if gen.chance(0.3):
                stop = min(gen.end - 1, tick + rnd.randint(1, 10))
                commands.append((stop, f"UNFILTER at={stop} port={port} net={net}"))
        return commands
