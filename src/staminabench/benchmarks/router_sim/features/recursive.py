"""Recursive routes (see engine/features/recursive.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import address_text
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list


class RecursiveDef(FeatureDef):
    NAME = "recursive"
    TITLE = "Recursive routes"
    ADDED = ("Routes can now be recursive, with the key `via` of ROUTE commands: their packets go to the port of the "
             "route of the via address")
    RESTRICTS_ROUTES = True

    def sample_params(self, spec, rnd):
        return {"resolve": rnd.choice(("RULE", "LONGEST")), "miss": rnd.choice(("NEXT", "DROP"))}

    def param_changes(self, spec, p, rnd):
        resolve = "LONGEST" if p["resolve"] == "RULE" else "RULE"
        miss = "DROP" if p["miss"] == "NEXT" else "NEXT"
        return [
            ParamChange("resolve", resolve, "The via route of a recursive route is now the one with the longest "
                                            "network" if resolve == "LONGEST" else
                        "The via route of a recursive route is now the one that the lookup rule chooses"),
            ParamChange("miss", miss, "A packet that takes a recursive route whose via address gives no port is now "
                                      "dropped" if miss == "DROP" else
                        "A recursive route whose via address gives no port is now left out of the routes of the "
                        "packet"),
        ]

    def resolve_text(self, spec, p) -> str:
        if p["resolve"] == "RULE":
            pick = ("Of these routes, the via route is the one that the lookup rule in force chooses (see Routes), as "
                    "if the via address were the destination address of the packet.")
        else:
            pick = ("Of these routes, the via route is the one with the longest network, whatever the lookup rule. "
                    "Two routes whose networks have the same length and that one address matches have the same "
                    "network, so they are one route and there is no tie.")
        cache = (" The route cache is not used for the via route, and it does not change (see Route cache)."
                 if spec.has("routecache") else "")
        null = " or the via route is a null route (see Null routes)" if spec.has("blackhole") else ""
        return ("Each time the forwarding step needs the port of a recursive route for a packet, the router finds "
                "its via route at that moment: it takes the routes whose network the via address matches and that "
                "are not recursive, and leaves out those that the packet may not take by the rules of the Routes "
                "section, as for the routes of a packet whose destination address is the via address. " + pick
                + " The hits of the via route do not grow." + cache + " The via address gives the port of its via "
                "route. It gives no port when it has no via route" + null + ".")

    def miss_text(self, p) -> str:
        if p["miss"] == "NEXT":
            return ("A packet may take a recursive route only when its via address gives a port at that moment. When "
                    "the forwarding step looks up the route of a packet, every recursive route whose via address "
                    "gives no port is left out of the routes of the packet, so that the lookup rule chooses among the "
                    "others, and the packet may have no route and be dropped with the reason `NOROUTE`.")
        return ("A recursive route is a route of a packet whatever its via address gives. When a packet takes a "
                "recursive route whose via address gives no port at that moment, the hits of the route grow by 1, "
                "and right after that the packet is dropped with the reason `NOVIA`. It has no out port.")

    def others_text(self, spec, p) -> str:
        """What the rules of other sections that look at the port of a route do with a recursive route."""
        left = []
        if spec.has("linkdown") and spec.param("linkdown", "routes") == "AVOID":
            left.append("ports that are `DOWN` (see Link failures)")
        if spec.has("vlan") and spec.param("vlan", "miss") == "NEXT":
            left.append("ports that are not members of the VLAN of the packet (see VLANs)")
        if spec.has("drain") and spec.param("drain", "routes") == "AVOID":
            left.append("ports that are draining (see Draining)")
        sentences = []
        if left:
            sentences.append(f"The rules that leave out routes to {and_list(left, 'or')} never leave out a recursive "
                             "route, as it goes to no port, but they leave out such routes when the via route is "
                             "found.")
        if spec.has("metric") and spec.param("metric", "load") == "QUEUE":
            sentences.append("A recursive route has no queue, so its cost is its metric (see Route metrics).")
        if spec.has("rpf"):
            if spec.param("rpf", "mode") == "STRICT":
                sentences.append("A recursive route can be the source route of a packet (see Source checks): it goes "
                                 "to no port, so a packet whose source route is recursive is dropped with the reason "
                                 "`SPOOFED`.")
            else:
                sentences.append("A recursive route can be the source route of a packet (see Source checks), and a "
                                 "packet whose source route is recursive passes the check.")
        return " ".join(sentences)

    def out_text(self, spec, p) -> str:
        rules = []
        if spec.has("ecmp"):
            rules.append("the pick of Equal-cost paths chooses between that port and the second port of the recursive "
                         "route")
        if spec.has("spill"):
            rules.append("the packet may spill to the spill port of the recursive route (see Overflow ports)")
        if spec.has("tunnel"):
            rules.append("the tunnel of the recursive route may wrap the packet (see Tunnels)")
        text = ("When a packet takes a recursive route whose via address gives a port, the hits of the recursive "
                "route grow by 1, and right after that the simulator writes `VIA <packet> <port>`, with the port that "
                "the via address gives, and that port is the out port of the packet. Then the packet goes on as the "
                "Forwarding section says, with that out port")
        if rules:
            text += ", and the rules there that look at the route of a packet look at the recursive route: " + \
                "; ".join(rules)
        return text + "."

    def section(self, spec, p):
        null = (" A NULL command makes its route not recursive, as a null route (see Null routes)."
                if spec.has("blackhole") else "")
        return "\n\n".join(s for s in [
            "A route may be recursive. A ROUTE command that takes effect with the key `via` makes its route "
            "recursive, with the address `via` as its via address, and a ROUTE command that takes effect without the "
            "key `via` makes its route not recursive." + null + " The key `port` decides whether a ROUTE command with "
            "the key `via` takes effect: when the router has that port, the simulator writes `ROUTE_SET <network> "
            "<port>` with it, as the Routes section says, and when the router lacks it, the command changes nothing "
            "and writes `ROUTE_FAILED <network>`. But a recursive route does not go to the port of its command: it "
            "goes to no port of its own, and the port that its packets go to is found from its via address each "
            "time, as follows.",
            self.resolve_text(spec, p),
            self.miss_text(p) + " " + self.out_text(spec, p),
            self.others_text(spec, p),
            "In the report, the ROUTE line of a recursive route shows `-` as its port.",
        ] if s)

    def route_keys(self, spec, p):
        return [("via=<address>", "The `via` of a ROUTE command is an address.")]

    def events(self, spec, p):
        return [Event("ROUTE_SET", "network, port", "For a ROUTE command with the key `via`, the port is the port of "
                                                    "the command, which the recursive route does not go to (see "
                                                    "Recursive routes)."),
                Event("VIA", "packet, port", "The packet took a recursive route, and its via address gave the port "
                                             "as its out port.")]

    def drop_reasons(self, spec, p):
        if p["miss"] == "DROP":
            return [("NOVIA", "it took a recursive route whose via address gave no port (see Recursive routes)")]
        return []

    def route_rules(self, spec, p):
        if p["miss"] == "NEXT":
            return ["A route can be recursive, and a packet may not take a recursive route whose via address gives "
                    "no port (see Recursive routes)."]
        return ["A route can be recursive: it goes to the port that its via address gives (see Recursive routes)."]

    def out_rules(self, spec, p):
        dropped = ", or the packet is dropped," if p["miss"] == "DROP" else ""
        return ["When the route is recursive, the port that its via address gives is the out port instead"
                f"{dropped or ','} right after the hits of the route grow, before any other rule of this paragraph acts "
                "(see Recursive routes)."]

    def route_report_fields(self, spec, p):
        return ["`<via>` is the via address of the route when it is recursive at the end, else `-`"]

    def route_tokens(self, gen, p, route, focus):
        """Via addresses: mostly hosts of the networks of the workload, so that most of them have a via route."""
        from staminabench.benchmarks.router_sim.sessions import host_in, outside  # sessions imports the registry
        if not gen.chance(0.5 if focus else 0.06):
            return []
        r = gen.rnd.random()
        if r < 0.45 and gen.hosts:
            via = gen.rnd.choice(gen.hosts)
        elif r < 0.9:
            via = host_in(gen.rnd, *gen.rnd.choice(gen.nets))
        else:
            via = outside(gen.rnd)
        return [f"via={address_text(via)}"]
