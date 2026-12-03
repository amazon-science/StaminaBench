"""Local delivery (see engine/features/local.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import address_text, parse_address
from staminabench.benchmarks.router_sim.features.acl import earlier_rules
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange


class LocalDef(FeatureDef):
    NAME = "local"
    TITLE = "Local delivery"
    TAKES_CARE = True
    ADDED = ("The router can now have addresses of its own, given by ADDR commands, and takes in the packets sent to "
             "them")

    def sample_params(self, spec, rnd):
        return {"echo": rnd.choice(("NONE", "ECHO"))}

    def param_changes(self, spec, p, rnd):
        if p["echo"] == "NONE":
            return [ParamChange("echo", "ECHO", "The router now answers the packets that it delivers with echoes")]
        return [ParamChange("echo", "NONE", "The router now no longer answers the packets that it delivers")]

    def echo_text(self, spec, p) -> str:
        if p["echo"] == "NONE":
            return "The router does not answer a delivered packet."
        no_ttl = ", and it has no ttl" if spec.has("ttl") else ""
        return ("Right after the `DELIVER` event, when a PACKET command created the delivered packet, the router "
                "answers it with an echo: a new packet with the next number, whose in port is the in port of the "
                "delivered packet, whose source address is the destination address of the delivered packet and whose "
                "destination address is the source address of the delivered packet, with the size of the delivered "
                f"packet and the priority 1{no_ttl}. The simulator writes `ECHO <echo> <packet>`, with the echo and "
                "the delivered packet. No `ARRIVE` event is written for an echo, and it does not count as a packet "
                "that arrived on a port. The echo is `WAITING` in the ingress queue: it is not in the ingress order "
                "of the forwarding step that created it, which was made at the start of that step, so it is "
                "forwarded from the next forwarding step on, like any waiting packet. A delivered packet that the "
                "router created, such as an echo, gets no echo: only the packets that PACKET commands created are "
                "answered.")

    def section(self, spec, p):
        deliver = ("When the forwarding step takes a packet whose destination address is an address of the router, "
                   "before its route is looked up, the packet is delivered: the simulator writes `DELIVER <packet>`, "
                   "and the packet enters the state `DELIVERED`. Its route is not looked up, no route's hits grow, "
                   "and it has no out port. Every packet that the step takes is treated in the same way, whether a "
                   "PACKET command or the router created it.")
        earlier = earlier_rules(spec, self.NAME, "a packet that {them} drops is not delivered, and a delivered "
                                                 "packet went through those rules first, as any packet that they "
                                                 "let go on.")
        if earlier:
            deliver += " " + earlier
        return "\n\n".join([
            "The router can have addresses of its own. At tick 0 it has none. When an `ADDR` command takes effect "
            "and its address is not an address of the router, it becomes one, and the simulator writes `ADDR_SET "
            "<address>`. When its address is already an address of the router, the command changes nothing, and "
            "the simulator writes `ADDR_FAILED <address>`. The router keeps its addresses for the whole run.",
            deliver,
            self.echo_text(spec, p),
        ])

    def commands(self, spec, p):
        return ["`ADDR at=<tick> addr=<address>`: the address becomes an address of the router (see Local "
                "delivery)."]

    def events(self, spec, p):
        events = [Event("ADDR_SET", "address", "An ADDR command made the address an address of the router."),
                  Event("ADDR_FAILED", "address", "An ADDR command named an address that the router already has."),
                  Event("DELIVER", "packet", "The router delivered the packet, which was sent to an address of the "
                                             "router.")]
        if p["echo"] == "ECHO":
            events.append(Event("ECHO", "packet, packet", "The router created the first packet as an echo of the "
                                                          "second one, which it delivered."))
        return events

    def states(self, spec, p):
        return [("DELIVERED", "the router delivered it, because it was sent to an address of the router (see Local "
                              "delivery)")]

    def packet_rules(self, spec, p):
        if p["echo"] == "ECHO":
            return ["The router also creates packets as echoes (see Local delivery)."]
        return []

    def forward_rules(self, spec, p):
        return ["A packet whose destination address is an address of the router is delivered before its route is "
                "looked up (see Local delivery)."]

    def report_lines(self, spec, p):
        if p["echo"] == "ECHO":
            return ["`LOCAL <delivered> <echoes>`, where delivered is the number of packets that the router "
                    "delivered and echoes the number of echoes that it created."]
        return ["`LOCAL <delivered> <echoes>`, where delivered is the number of packets that the router delivered "
                "and echoes is 0."]

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        n = rnd.randint(1, 3) if focus else rnd.choice((0, 1, 1))
        commands = []
        used = []
        for _ in range(n):
            tick = 0 if gen.chance(0.5) else rnd.randint(1, min(14, gen.end - 1))
            if used and gen.chance(0.15):
                address = rnd.choice(used)
            elif gen.packets and gen.chance(0.85):
                k = rnd.choice(gen.packets)
                address = k.dst if gen.chance(0.7) else k.src
            else:
                address = parse_address(f"77.{rnd.randint(0, 255)}.{rnd.randint(0, 255)}.{rnd.randint(1, 254)}")
            used.append(address)
            commands.append((tick, f"ADDR at={tick} addr={address_text(address)}"))
        return commands
