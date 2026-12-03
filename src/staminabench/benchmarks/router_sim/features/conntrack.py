"""Stateful firewall (see engine/features/conntrack.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import matches
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.acl import earlier_rules
from staminabench.benchmarks.router_sim.texts import router_creates

IDLES = (4, 5, 6, 8, 10)


class ConntrackDef(FeatureDef):
    NAME = "conntrack"
    TITLE = "Stateful firewall"
    ADDED = ("Ports can now be guarded, by GUARD and UNGUARD commands: a packet that comes in on a guarded port "
             "passes only when it answers packets that went out through a guarded port")

    def sample_params(self, spec, rnd):
        return {"idle": rnd.choice(IDLES), "scope": rnd.choice(("PAIR", "HOST")),
                "refresh": rnd.choice(("OUT", "BOTH"))}

    def param_changes(self, spec, p, rnd):
        idle = rnd.choice([v for v in IDLES if v != p["idle"]])
        return [
            ParamChange("scope", "HOST", "A connection of the stateful firewall is now the destination address "
                                         "alone, so that it lets in every packet from that address")
            if p["scope"] == "PAIR" else
            ParamChange("scope", "PAIR", "A connection of the stateful firewall is now a pair of addresses, so that "
                                         "it lets in only the packets that go back from the second to the first"),
            ParamChange("refresh", "BOTH", "A packet that a connection lets in now keeps the connection open too")
            if p["refresh"] == "OUT" else
            ParamChange("refresh", "OUT", "A packet that a connection lets in now no longer keeps the connection "
                                          "open"),
            ParamChange("idle", idle, f"A connection of the stateful firewall now stays open {idle} ticks after it "
                                      f"was last opened instead of {p['idle']}"),
        ]

    def open_text(self, spec, p) -> str:
        idle = p["idle"]
        if p["scope"] == "PAIR":
            what = ("The router keeps connections. A connection goes from an address to an address, and it has a "
                    "last tick. Every time a packet enters the queue of a guarded port, at its `FORWARD` event, the "
                    "connection from the source address of the packet to its destination address is opened: it is "
                    "made when there is none, and its last tick becomes t.")
            if spec.has("nat"):
                what += (" When the source address of the packet was translated (see Address translation), the "
                         "connection goes from the source address that the packet had when it was created, not from "
                         "its pool address.")
        else:
            what = ("The router keeps connections. A connection is an address, and it has a last tick. Every time a "
                    "packet enters the queue of a guarded port, at its `FORWARD` event, the connection of its "
                    "destination address is opened: it is made when there is none, and its last tick becomes t. "
                    "The source address of the packet does not matter.")
        again = "opens or refreshes it again" if p["refresh"] == "BOTH" else "opens it again"
        return " ".join([
            what,
            "This happens whatever the state of the port and whatever the in port of the packet, "
            + ("whether a PACKET command or the router created the packet and " if router_creates(spec) else "")
            + "whether or not a forwarding step took it.",
            f"A connection whose last tick is u is open at the ticks u to u + {idle - 1}, and it is closed from tick "
            f"u + {idle} on, until a packet {again}. For example, a connection last opened at tick 4 "
            f"is open up to tick {4 + idle - 1}.",
        ])

    def check_text(self, spec, p) -> str:
        if p["scope"] == "PAIR":
            passes = ("The packet passes the check when the connection from its destination address to its source "
                      "address is open at that moment.")
        else:
            passes = "The packet passes the check when the connection of its source address is open at that moment."
        if p["refresh"] == "BOTH":
            passes += " That connection is then refreshed: its last tick becomes t."
        else:
            passes += " The last tick of that connection does not change."
        text = " ".join([
            "When the forwarding step takes a packet whose in port is guarded at that moment, before its route is "
            "looked up, the router checks it.",
            passes,
            "Otherwise the packet is dropped with the reason `BLOCKED`: its route is not looked up, and no route's "
            "hits grow. A packet that passes the check goes on. A packet whose in port is not guarded is not checked "
            "and goes on. The connections that the packets before it opened count, also those that packets "
            "before it in the same forwarding step opened. Every packet that the step takes is checked in the same "
            "way, " + ("whether a PACKET command or the router created it, and " if router_creates(spec) else "")
            + "each time that a forwarding step takes it.",
        ])
        earlier = earlier_rules(spec, self.NAME, "a packet that {them} drops is not checked.")
        if earlier:
            text += " " + earlier
        if spec.has("nat"):
            text += (" The rule of Address translation acts before this one too: a packet that it translates back "
                     "is checked with its new destination address." if p["scope"] == "PAIR" else
                     " The rule of Address translation acts before this one too: the check reads only the source "
                     "address of the packet, which the translation back does not change.")
        return text

    def section(self, spec, p):
        return "\n\n".join([
            "A port is guarded or not. At tick 0 no port is guarded. When a `GUARD` command takes effect and the "
            "router has its port and the port is not guarded, the port becomes guarded, and the simulator writes "
            "`GUARDED <port>`. When an `UNGUARD` command takes effect and the router has its port and the port is "
            "guarded, the port is no longer guarded, and the simulator writes `UNGUARDED <port>`. Otherwise the "
            "command changes nothing, and the simulator writes `GUARD_FAILED <port>`, with the port of the command. "
            "These commands act whatever the state of the port, and they move and drop no packet.",
            self.open_text(spec, p),
            self.check_text(spec, p),
        ])

    def commands(self, spec, p):
        return ["`GUARD at=<tick> port=<port>`: the port becomes guarded (see Stateful firewall).",
                "`UNGUARD at=<tick> port=<port>`: the port is no longer guarded (see Stateful firewall)."]

    def events(self, spec, p):
        return [Event("GUARDED", "port", "A GUARD command made the port guarded."),
                Event("UNGUARDED", "port", "An UNGUARD command made the port no longer guarded."),
                Event("GUARD_FAILED", "port", "A GUARD or UNGUARD command could not take effect.")]

    def drop_reasons(self, spec, p):
        return [("BLOCKED", "its in port is guarded, and no open connection let it in (see Stateful firewall)")]

    def forward_rules(self, spec, p):
        return ["A packet whose in port is guarded is dropped before its route is looked up, unless an open "
                "connection lets it in (see Stateful firewall)."]

    def report_lines(self, spec, p):
        if p["scope"] == "PAIR":
            lines = ("Then a line per connection that is open at the end, in the order of the values of their first "
                     "addresses, the smallest first, and of connections with the same first address in the order of "
                     "the values of their second addresses: `CONN <from> <to> <last>`, with the address that the "
                     "connection goes from, the one that it goes to and its last tick.")
        else:
            lines = ("Then a line per connection that is open at the end, in the order of the values of their "
                     "addresses, the smallest first: `CONN <address> <last>`, with the address of the connection and "
                     "its last tick.")
        return ["`CONNS <open> <blocked>`, where open is the number of connections that are open at the end, at the "
                "tick at which the simulation ended, and blocked the number of packets dropped with the reason "
                "`BLOCKED`. " + lines]

    # Workloads

    def shape(self, gen, p, focus):
        """Answers: packets that go back from the destination of an earlier packet to its source, often on the port
        of the route that the earlier packet took."""
        rnd = gen.rnd
        for k in gen.packets:
            if k.tick == 0 or not gen.chance(0.35 if focus else 0.1):
                continue
            earlier = [e for e in gen.packets if 0 < k.tick - e.tick <= p["idle"] + 1]
            if not earlier:
                continue
            e = rnd.choice(earlier)
            k.src, k.dst = e.dst, e.src
            routes = [r for r in gen.routes if r.tick <= e.tick and matches(e.dst, r.net, r.length)]
            if routes and gen.chance(0.7):
                k.port = max(routes, key=lambda r: r.length).port

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        n = rnd.choice((1, 1, 2)) if focus else rnd.choice((0, 0, 0, 1))
        pairs = {(k.src, k.dst) for k in gen.packets}
        answers = [k.port for k in gen.packets if (k.dst, k.src) in pairs]
        # Outside focus, the guard is on the port on which the fewest packets arrive, so that it blocks few.
        quiet = min(gen.ports, key=lambda q: sum(k.port == q for k in gen.packets))
        commands = []
        for _ in range(n):
            if not focus:
                port = quiet
            else:
                port = rnd.choice(answers) if answers and gen.chance(0.8) else gen.port()
            tick = 0 if gen.chance(0.7) else rnd.randint(1, min(10, gen.end - 1))
            commands.append((tick, f"GUARD at={tick} port={port}"))
            if gen.chance(0.2):
                later = rnd.randint(tick, gen.end - 1)
                commands.append((later, f"UNGUARD at={later} port={port if gen.chance(0.85) else gen.port()}"))
        return commands
