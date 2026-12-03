"""VLANs (see engine/features/vlan.py)."""

from staminabench.benchmarks.router_sim.features.arrival import arrival_place
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list


class VlanDef(FeatureDef):
    NAME = "vlan"
    TITLE = "VLANs"
    ADDED = ("Packets and ports now belong to VLANs, with the key `vlan` of PACKET commands and the JOINVLAN and "
             "LEAVEVLAN commands")
    RESTRICTS_ROUTES = True

    def sample_params(self, spec, rnd):
        return {"start": rnd.choice(("ONE", "ALL")), "miss": rnd.choice(("DROP", "NEXT"))}

    def param_changes(self, spec, p, rnd):
        return [
            ParamChange("start", "ALL", "Every port is now a member of all three VLANs at tick 0")
            if p["start"] == "ONE" else
            ParamChange("start", "ONE", "Every port is now a member of VLAN 1 only at tick 0"),
            ParamChange("miss", "NEXT", "A packet whose best route goes to a port outside its VLAN now takes the "
                                        "best route that it may take") if p["miss"] == "DROP" else
            ParamChange("miss", "DROP", "A packet whose best route goes to a port outside its VLAN is now dropped"),
        ]

    def route_text(self, spec, p) -> str:
        others = [words for name, words in (("ecmp", "the second port of the route (see Equal-cost paths)"),
                                            ("spill", "its spill port (see Overflow ports)")) if spec.has(name)]
        only = (f" Only the port of the route is checked: {and_list(others, 'and')}, to which the packet may go "
                "after this check, can be a port that is not a member of its VLAN." if others else "")
        if p["miss"] == "NEXT":
            return ("A packet may only take a route whose port is a member of the VLAN of the packet at the moment "
                    "its route is looked up (see Routes): the other routes are left out of its routes, so that it may "
                    "take another route, or have none and be dropped with the reason `NOROUTE`." + only)
        return ("The VLANs do not change which routes a packet may take, and the route of a packet is found as usual "
                "(see Routes). Once it is found, the hits of the route grew by 1 and the port of the route is the out "
                "port of the packet (see Forwarding). Then, when the out port is not a member of the VLAN of the "
                "packet at that moment, the packet is dropped with the reason `VLAN`, and it does not ask to enter "
                "the queue of the port." + only)

    def section(self, spec, p):
        start = "VLAN 1 only" if p["start"] == "ONE" else "all three VLANs"
        packets = "waiting, queued or being sent"
        if spec.has("arp"):
            packets = "waiting, parked, queued or being sent"
        return "\n\n".join([
            "There are three VLANs, numbered 1, 2 and 3. Every packet is in one VLAN: a packet that a PACKET command "
            "with the key `vlan` creates is in the VLAN of the key, and every other packet, such as a packet that "
            "a PACKET command without the key creates or a packet that the router creates, is in VLAN 1. Each port "
            f"is a member of some of the VLANs, maybe none. At tick 0 every port is a member of {start}.",
            "A JOINVLAN command makes the port that it names a member of the VLAN `vlan`, when the router has that "
            "port and the port is not a member of that VLAN: the simulator writes `VLAN_JOIN <port> <vlan>`. A "
            "LEAVEVLAN command makes the port that it names stop being a member of the VLAN `vlan`, when the router "
            "has that port and the port is a member of that VLAN: the simulator writes `VLAN_LEAVE <port> <vlan>`. "
            "Otherwise the command does nothing but write `VLAN_FAILED <port> <vlan>`, with the port and the VLAN of "
            f"the command. A change of the VLANs of a port moves and drops no packet: the packets that are already "
            f"{packets} stay so, and only the checks below that come after the change see it.",
            "When a packet arrives on a port that is not a member of the VLAN of the packet, the packet is dropped "
            "with the reason `VLAN`. " + arrival_place(spec, self.NAME) + " " + self.route_text(spec, p),
        ])

    def packet_keys(self, spec, p):
        return [("vlan=<number>", "The `vlan` of a PACKET command is 1, 2 or 3.")]

    def commands(self, spec, p):
        return ["`JOINVLAN at=<tick> port=<port> vlan=<number>`: the port becomes a member of the VLAN (see VLANs).",
                "`LEAVEVLAN at=<tick> port=<port> vlan=<number>`: the port stops being a member of the VLAN (see "
                "VLANs)."]

    def workload_notes(self, spec, p):
        return ["The `vlan` of a JOINVLAN or LEAVEVLAN command is 1, 2 or 3."]

    def events(self, spec, p):
        return [Event("VLAN_JOIN", "port, vlan", "The port became a member of the VLAN."),
                Event("VLAN_LEAVE", "port, vlan", "The port stopped being a member of the VLAN."),
                Event("VLAN_FAILED", "port, vlan", "A JOINVLAN or LEAVEVLAN command could not take effect.")]

    def drop_reasons(self, spec, p):
        if p["miss"] == "DROP":
            return [("VLAN", "its in port or its out port is not a member of its VLAN (see VLANs)")]
        return [("VLAN", "its in port is not a member of its VLAN (see VLANs)")]

    def packet_rules(self, spec, p):
        return ["A packet that arrives on a port that is not a member of its VLAN is dropped (see VLANs)."]

    def route_rules(self, spec, p):
        if p["miss"] == "NEXT":
            return ["A packet may not take a route whose port is not a member of the VLAN of the packet (see VLANs)."]
        return []

    def out_rules(self, spec, p):
        if p["miss"] == "DROP":
            return ["A packet whose out port is not a member of its VLAN is dropped then (see VLANs)."]
        return []

    def port_report_fields(self, spec, p):
        return ["`<vlans>` lists the VLANs that the port is a member of at the end, in increasing order, separated "
                "by commas without spaces, such as `1,3`, or is `-` when the port is a member of none"]

    def packet_tokens(self, gen, p, packet, focus):
        if gen.chance(0.7 if focus else 0.04):
            return [f"vlan={gen.rnd.choice((1, 2, 2, 3, 3))}"]
        return []

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        commands = []
        # Outside focus, the commands name VLAN 2 or 3 only, so that the packets without the key keep their ports.
        vlans = (1, 2, 3) if focus else (2, 3)
        for _ in range(rnd.randint(2, 4) if focus else rnd.choice((0, 1, 2))):
            name = "JOINVLAN" if p["start"] == "ONE" or gen.chance(0.3) else "LEAVEVLAN"
            commands.append((0, f"{name} at=0 port={gen.port()} vlan={rnd.choice(vlans)}"))
        for _ in range(rnd.randint(1, 3) if focus else rnd.choice((0, 0, 1))):
            tick = rnd.randint(1, min(16, gen.end - 1))
            name = rnd.choice(("JOINVLAN", "LEAVEVLAN"))
            commands.append((tick, f"{name} at={tick} port={gen.port()} vlan={rnd.choice(vlans)}"))
        return commands
