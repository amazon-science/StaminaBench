"""Null routes (see engine/features/blackhole.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import net_text
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list


class BlackholeDef(FeatureDef):
    NAME = "blackhole"
    TITLE = "Null routes"
    ADDED = "Routes can now be null routes, which drop the packets that take them, with NULL commands"

    def sample_params(self, spec, rnd):
        return {"reply": rnd.choice(("NONE", "SEND"))}

    def param_changes(self, spec, p, rnd):
        if p["reply"] == "NONE":
            return [ParamChange("reply", "SEND", "A packet that a null route drops now gets an unreachable reply to "
                                                 "its source")]
        return [ParamChange("reply", "NONE", "A packet that a null route drops now gets no reply")]

    def reply_text(self, spec, p) -> str:
        if p["reply"] == "NONE":
            return "No reply is sent."
        ttl = (" A reply of Hop limits is such a packet too: it gets no unreachable reply." if spec.has("ttl")
               and spec.param("ttl", "reply") == "SEND" else "")
        return ("Right after the `DROP` event, when a PACKET command created the dropped packet, the router creates an "
                "unreachable reply to it: a new packet with the next number, whose in port is the in port of the "
                "dropped packet, whose source address is the destination address of the dropped packet and whose "
                "destination address is the source address of the dropped packet, with a size of 64 bytes and the "
                "priority of the dropped packet. The simulator writes `UNREACH <reply> <packet>`, with the reply and "
                "the dropped packet. No `ARRIVE` event is written for a reply, and it does not count as a packet "
                "that arrived on a port. The reply is `WAITING` in the ingress queue: it is not in the ingress order "
                "of the forwarding step that created it, which was made at the start of that step, so it is forwarded "
                "from the next forwarding step on, like any waiting packet. A packet that the router created, such as "
                "an unreachable reply, gets no unreachable reply when a null route drops it." + ttl)

    def section(self, spec, p):
        leave = [text for name, key, value, text in (
            ("linkdown", "routes", "AVOID", "the rule of Link failures that leaves out routes to ports that are "
                                            "`DOWN`"),
            ("vlan", "miss", "NEXT", "the rule of VLANs that leaves out routes whose port is not a member of the VLAN "
                                     "of the packet"),
            ("drain", "routes", "AVOID", "the rule of Draining that leaves out routes to draining ports"))
            if spec.has(name) and spec.param(name, key) == value]
        linkdown = (f" A null route has no port, so {and_list(leave, 'and')} never "
                    f"{'leaves' if len(leave) == 1 else 'leave'} it out." if leave else "")
        return "\n\n".join([
            "A `NULL` command makes the route that has its network null. When no route has its network, a new route "
            "is created with that network and the next number, and it is null; when a route has its network, that "
            "route becomes null and keeps its number and its hits. In both cases the simulator writes `ROUTE_SET "
            "<network> null`, also when the route was null already. A null route goes to no port. A ROUTE command "
            "that takes effect for the network of a null route makes it go to the port of the command again, as the "
            "Routes section says, and it is no longer null; a ROUTE command that names a port that the router lacks "
            "changes nothing, so a null route stays null then.",
            "A null route is a route like the others: it is numbered with them, its network is matched like theirs, "
            "and the lookup rule may choose it. When the forwarding step finds a null route as the route of a "
            "packet, the hits of the route grow by 1, as for any route, and right after that the packet is dropped "
            "with the reason `NULLED`, before any other rule of the Forwarding section on its out port acts. The "
            "packet has no out port." + linkdown + " " + self.reply_text(spec, p),
            "In the report, the ROUTE line of a null route shows `null` as its port.",
        ])

    def commands(self, spec, p):
        key = " [metric=<number>]" if spec.has("metric") else ""
        return [f"`NULL at=<tick> net=<network>{key}`: the route to the network becomes a null route, which drops "
                "the packets that take it (see Null routes)."]

    def workload_notes(self, spec, p):
        return ["In the network of a NULL command too, every bit of the address after the first bits, as many as its "
                "length, is 0."]

    def events(self, spec, p):
        events = [Event("ROUTE_SET", "network, port", "A NULL command writes it too, with `null` as the port, when it "
                                                      "makes the route to the network null (see Null routes).")]
        if p["reply"] == "SEND":
            events.append(Event("UNREACH", "packet, packet", "The router created the first packet as an unreachable "
                                                             "reply to the second one, which a null route dropped."))
        return events

    def drop_reasons(self, spec, p):
        return [("NULLED", "its route is a null route (see Null routes)")]

    def packet_rules(self, spec, p):
        if p["reply"] == "SEND":
            return ["The router also creates packets as unreachable replies (see Null routes)."]
        return []

    def route_rules(self, spec, p):
        return ["A NULL command can make a route null, a route that goes to no port (see Null routes)."]

    def out_rules(self, spec, p):
        return ["When the route is null, the packet has no out port: it is dropped with the reason `NULLED` right "
                "after the hits of the route grow, before any other rule of this paragraph (see Null routes)."]

    def report_lines(self, spec, p):
        replies = ("replies the number of unreachable replies that the router created" if p["reply"] == "SEND"
                   else "replies is 0")
        return [f"`BLACKHOLE <dropped> <replies>`, where dropped is the number of packets dropped with the reason "
                f"`NULLED` and {replies}."]

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        n = rnd.randint(2, 3) if focus else rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            r = rnd.random()
            if r < 0.5:
                net = rnd.choice(gen.routes).text()
            elif r < 0.75 or not gen.hosts:
                net = net_text(*rnd.choice(gen.nets))
            else:
                net = net_text(rnd.choice(gen.hosts), 32)
            tick = rnd.randint(0, min(gen.end - 1, 14))
            line = f"NULL at={tick} net={net}"
            if gen.spec.has("metric") and gen.chance(0.5):
                line += f" metric={rnd.choice((1, 2, 3, 9))}"
            commands.append((tick, line))
        return commands
