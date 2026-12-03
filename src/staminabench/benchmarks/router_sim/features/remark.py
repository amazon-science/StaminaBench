"""Priority marking (see engine/features/remark.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import net_text
from staminabench.benchmarks.router_sim.features.arrival import arrival_place
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange


class RemarkDef(FeatureDef):
    NAME = "remark"
    TITLE = "Priority marking"
    ADDED = "Marking rules can now change the priority of packets, with MARK commands"

    def sample_params(self, spec, rnd):
        return {"when": rnd.choice(("ARRIVAL", "FORWARD")), "match": rnd.choice(("FIRST", "LONGEST"))}

    def param_changes(self, spec, p, rnd):
        return [
            ParamChange("when", "FORWARD", "Packets are now marked when the forwarding step takes them instead of "
                                           "when they arrive") if p["when"] == "ARRIVAL" else
            ParamChange("when", "ARRIVAL", "Packets are now marked right after they arrive instead of when the "
                                           "forwarding step takes them"),
            ParamChange("match", "LONGEST", "The marking rule of a packet is now the one with the longest network "
                                            "that its destination matches") if p["match"] == "FIRST" else
            ParamChange("match", "FIRST", "The marking rule of a packet is now the first one in list order that its "
                                          "destination matches"),
        ]

    def section(self, spec, p):
        if p["match"] == "FIRST":
            rule = ("The marking rule of a packet is the first rule in list order whose network the destination "
                    "address of the packet matches.")
        else:
            rule = ("The marking rule of a packet is, of the rules whose network the destination address of the "
                    "packet matches, the one whose network has the largest length. Two such rules with the same "
                    "length have the same network, so they are one rule and there is no tie.")
        mark = ("To mark a packet, the simulator finds its marking rule. A packet whose destination address matches "
                "no rule has no marking rule, and marking changes nothing for it. Otherwise the matched count of the "
                "rule grows by 1, and when the priority of the rule differs from the priority of the packet, the "
                "packet takes the priority of the rule and the simulator writes `REMARK <packet> <prio>`, with its "
                "new priority. From then on, every rule that reads the priority of the packet reads the new one.")
        if p["when"] == "ARRIVAL":
            when = ("A packet is marked when it arrives. " + arrival_place(spec, self.NAME) + " A packet that the "
                    "router creates has no `ARRIVE` event and is never marked. So the ingress order, the drop rule "
                    "and the scheduling policy all see the new priority.")
        else:
            when = ("A packet is marked when the forwarding step takes it, before its route is looked up (see "
                    "Forwarding): every packet that the step takes, the packets that the router creates too. The "
                    "ingress order of the step was made before, at the start of the step, with the priorities that "
                    "the packets had then, so the new priority does not change the place of the packet in it.")
            if spec.has("backpressure"):
                when += (" A packet that is held (see Backpressure) is marked again each time a later forwarding step "
                         "takes it, with the marking rule that it has then, and the matched count of that rule grows "
                         "again.")
        return "\n\n".join([
            "The router holds a list of marking rules, empty at tick 0. A marking rule has a network, a priority and "
            "a matched count, which starts at 0. When a MARK command takes effect and no rule has its network, a "
            "new rule with that network and the priority `prio` is added at the end of the list. When a rule has its "
            "network, that rule now has the priority `prio` and keeps its place in the list. In both cases the "
            "simulator writes `MARK_SET <network> <prio>`.",
            f"{rule} {mark}",
            when,
        ])

    def commands(self, spec, p):
        return ["`MARK at=<tick> net=<network> prio=<prio>`: the marking rule of the network gives packets the "
                "priority `prio` (see Priority marking)."]

    def workload_notes(self, spec, p):
        return ["The `prio` of a MARK command is 1, 2 or 3, and in its network every bit of the address after the "
                "first bits, as many as its length, is 0."]

    def events(self, spec, p):
        return [Event("MARK_SET", "network, prio", "A MARK command set the priority of the marking rule of the "
                                                   "network."),
                Event("REMARK", "packet, prio", "Marking gave the packet a new priority, the one given.")]

    def packet_rules(self, spec, p):
        if p["when"] == "ARRIVAL":
            return ["A packet may get a new priority right after its `ARRIVE` event (see Priority marking)."]
        return []

    def forward_rules(self, spec, p):
        if p["when"] == "FORWARD":
            return ["A packet that the step takes may get a new priority before its route is looked up (see Priority "
                    "marking)."]
        return []

    def packet_report_fields(self, spec, p):
        return ["`<prio>` is the priority of the packet at the end"]

    def report_lines(self, spec, p):
        return ["A line per marking rule, in list order: `MARK <network> <prio> <matched>`, where prio is the "
                "priority of the rule at the end and matched its matched count."]

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        n = rnd.randint(3, 5) if focus else rnd.randint(1, 3)
        commands = []
        nets = []
        for _ in range(n):
            if nets and gen.chance(0.25):
                net = rnd.choice(nets)  # a new priority for a rule
            elif gen.chance(0.15):
                net = rnd.choice(("0.0.0.0/0", "11.0.0.0/8"))  # every destination, or none of the workload
            else:
                net = net_text(*rnd.choice(gen.nets))
            nets.append(net)
            tick = 0 if gen.chance(0.6) else rnd.randint(1, min(16, gen.end - 1))
            commands.append((tick, f"MARK at={tick} net={net} prio={rnd.choice((1, 2, 3))}"))
        return commands
