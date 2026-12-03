"""Groups (see engine/features/multicast.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import address_text, parse_address
from staminabench.benchmarks.router_sim.engine.features.multicast import is_group
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

GROUPS = [parse_address(f"224.0.0.{k}") for k in (1, 2, 3, 4)]


class MulticastDef(FeatureDef):
    NAME = "multicast"
    TITLE = "Groups"
    TAKES_CARE = True
    ADDED = "Ports can now join groups, with JOIN and LEAVE commands, and a packet to a group goes to its member ports"

    def sample_params(self, spec, rnd):
        return {"inport": rnd.choice(("SKIP", "KEEP")), "empty": rnd.choice(("DROP", "ROUTE"))}

    def param_changes(self, spec, p, rnd):
        inport = "KEEP" if p["inport"] == "SKIP" else "SKIP"
        empty = "ROUTE" if p["empty"] == "DROP" else "DROP"
        return [
            ParamChange("inport", inport, "A packet to a group now also goes to its in port when that port is a member"
                        if inport == "KEEP" else "A packet to a group now never goes to its in port"),
            ParamChange("empty", empty, "A packet to a group with no out port now takes its route like any packet"
                        if empty == "ROUTE" else "A packet to a group with no out port is now dropped"),
        ]

    def out_ports_text(self, spec, p) -> str:
        which = (", but its in port" if p["inport"] == "SKIP" else ", its in port included when it is a member")
        text = ("When the forwarding step takes a packet whose destination address is a group address, before its "
                "route is looked up, the simulator finds the out ports of the packet: the member ports of its group "
                f"at that moment, in port order{which}.")
        if spec.has("linkdown"):
            if spec.param("linkdown", "routes") == "AVOID":
                text += " The member ports that are `DOWN` at that moment are left out."
            else:
                text += (" A member port that is `DOWN` is an out port like the others: what asks to enter its queue "
                         "stays there until the port is `IDLE` again, unless it is dropped.")
        return text

    def section(self, spec, p):
        empty = ("When the packet has no out port, it is dropped with the reason `NOGROUP`: its route is not looked "
                 "up, and no route's hits grow." if p["empty"] == "DROP" else
                 "When the packet has no out port, its route is looked up as for any other packet (see Routes), and "
                 "it is forwarded like any other packet.")
        ttl = " A replica has no ttl." if spec.has("ttl") else ""
        return "\n\n".join([
            "An address whose first number is from 224 to 239 is a group address, and each group address names a "
            "group. A group has member ports, and at tick 0 no group has one. A `JOIN` command makes the port a "
            "member of the group of its address when the address is a group address, the router has the port and "
            "the port is not a member of that group yet, whatever the state of the port: the simulator writes "
            "`JOINED <group> <port>`. A `LEAVE` command takes the port out of the group when the port is a member "
            "of it: the simulator writes `LEFT <group> <port>`. Otherwise the command changes nothing, and the "
            "simulator writes `GROUP_FAILED <group> <port>`, with the address and the port of the command. A port "
            "can be a member of several groups.",
            self.out_ports_text(spec, p),
            "When the packet has out ports, it takes no route, and no route's hits grow. For each out port but the "
            "first, in port order, the router creates a replica of the packet: a new packet with the next number, "
            "with the in port, the source address, the destination address, the size and the priority of the "
            "packet, and the simulator writes `REPLICA <replica> <packet>`. All the replicas are created, one after "
            "another, before the packet or any replica asks to enter a queue. No `ARRIVE` event is written for a "
            "replica, it does not count as a packet that arrived on a port, and it does not wait in the ingress "
            "queue, so it does not count against the packets that the forwarding step takes. Then the packet asks "
            "to enter the queue of its first out port, which is its out port, and after it each replica, in the "
            "order of their numbers, asks to enter the queue of its own port, which is its out port (see Queues). "
            "Each of them enters its queue or is dropped like any packet, whatever happened to the ones before "
            f"it.{ttl}{self.routeless_text(spec)} " + empty,
        ])

    def routeless_text(self, spec) -> str:
        """The rules of the Forwarding section on the out port that do not act on a packet that goes to the member
        ports of its group, nor on its replicas, as they take no route."""
        skipped = [words for name, words, on in (
            ("backpressure", "they are never held (see Backpressure)", spec.has("backpressure")),
            ("vlan", "the VLANs of their out ports do not matter (see VLANs)", spec.has("vlan")),
            ("ecmp", "they have no second port (see Equal-cost paths)", spec.has("ecmp")),
            ("spill", "they never spill (see Overflow ports)", spec.has("spill")),
            ("pinning", "they pin no flow (see Flow pinning)", spec.has("pinning")),
            ("sleep", "an `ASLEEP` out port does not wake for them (see Sleeping ports)",
             spec.has("sleep") and spec.param("sleep", "wake_on") == "ROUTE"),
            ("tunnel", "they are never wrapped (see Tunnels)", spec.has("tunnel")),
            ("arp", "their destination addresses are not checked on their out ports (see Neighbor resolution)",
             spec.has("arp"))) if on]
        if not skipped:
            return ""
        return (" The packet and its replicas take no route, so no rule of the Forwarding section on the out port "
                f"acts on them: {and_list(skipped)}. The rules of the Queues section act on them as on any packet "
                "that asks to enter a queue.")

    def commands(self, spec, p):
        return ["`JOIN at=<tick> group=<address> port=<port>`: the port becomes a member of the group (see Groups).",
                "`LEAVE at=<tick> group=<address> port=<port>`: the port stops being a member of the group (see "
                "Groups)."]

    def events(self, spec, p):
        return [Event("JOINED", "address, port", "A JOIN command made the port a member of the group of the address."),
                Event("LEFT", "address, port", "A LEAVE command took the port out of the group of the address."),
                Event("GROUP_FAILED", "address, port", "A JOIN or LEAVE command could not take effect."),
                Event("REPLICA", "packet, packet", "The router created the first packet as a replica of the second "
                                                   "one, whose destination is a group address.")]

    def packet_rules(self, spec, p):
        return ["The router also creates packets as replicas of packets sent to groups (see Groups)."]

    def drop_reasons(self, spec, p):
        if p["empty"] == "DROP":
            return [("NOGROUP", "its destination is a group address and it had no out port (see Groups)")]
        return []

    def forward_rules(self, spec, p):
        dropped = ", or be dropped," if p["empty"] == "DROP" else ""
        return [f"A packet whose destination address is a group address may go to the member ports of its "
                f"group{dropped} instead of taking a route (see Groups)."]

    def report_lines(self, spec, p):
        return ["A line per group that had a member port at some moment of the run, in the order of the values of "
                "their addresses: `GROUP <group> <members> <packets> <replicas>`, where group is the group address; "
                "members the names of its member ports at the end, in port order and separated by commas, such as "
                "`P1,P3`, or `-` when it has none; packets the number of packets that the forwarding step took, "
                "whose destination is the group address and that had out ports, whether or not they entered the "
                "queues, the replicas not included; and replicas the number of replicas that the router created for "
                "them."]

    def shape(self, gen, p, focus):
        if not focus and gen.chance(0.4):
            return
        groups = gen.rnd.sample(GROUPS, gen.rnd.choice((1, 2)))
        share = 0.35 if focus else 0.15
        for packet in gen.packets:
            if gen.chance(share):
                packet.dst = gen.rnd.choice(groups)
        if focus and gen.chance(0.4):
            from staminabench.benchmarks.router_sim.sessions import RouteCmd  # sessions imports this package
            gen.routes.append(RouteCmd(0, parse_address("224.0.0.0"), 24, gen.port()))

    def extra_commands(self, gen, p, focus):
        groups = sorted({k.dst for k in gen.packets if is_group(k.dst)})
        commands = []
        for group in groups:
            for port in gen.rnd.sample(gen.ports, gen.rnd.randint(1, len(gen.ports) - 1)):
                tick = 0 if gen.chance(0.6) else gen.rnd.randint(0, 10)
                commands.append((tick, f"JOIN at={tick} group={address_text(group)} port={port}"))
                if gen.chance(0.3):
                    leave = gen.rnd.randint(tick, gen.end - 1)
                    name = port if gen.chance(0.9) else gen.port()
                    commands.append((leave, f"LEAVE at={leave} group={address_text(group)} port={name}"))
            if gen.chance(0.1):
                commands.append((0, f"JOIN at=0 group={address_text(group)} port={gen.port()}"))
        if groups and gen.chance(0.1):
            tick = gen.rnd.randint(0, 10)
            commands.append((tick, f"JOIN at={tick} group={address_text(gen.address())} port={gen.port()}"))
        return commands
