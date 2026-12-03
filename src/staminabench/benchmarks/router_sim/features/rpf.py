"""Source checks (see engine/features/rpf.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import matches
from staminabench.benchmarks.router_sim.features.acl import earlier_rules
from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list


class RpfDef(FeatureDef):
    NAME = "rpf"
    TITLE = "Source checks"
    ADDED = "The router now checks the source address of every packet that it forwards against its routes"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("STRICT", "LOOSE", "LOOSE")), "default": rnd.choice(("USE", "IGNORE"))}

    def param_changes(self, spec, p, rnd):
        mode = "LOOSE" if p["mode"] == "STRICT" else "STRICT"
        default = "IGNORE" if p["default"] == "USE" else "USE"
        return [
            ParamChange("mode", mode, "A packet is now dropped for its source address only when its source has no "
                                      "route" if mode == "LOOSE" else
                        "A packet is now dropped for its source address also when its source route goes to another "
                        "port than its in port"),
            ParamChange("default", default, "A route whose network has length 0 is now never a source route"
                        if default == "IGNORE" else "A route whose network has length 0 can now be a source route"),
        ]

    def mode_text(self, p) -> str:
        if p["mode"] == "STRICT":
            return ("The packet passes the check when it has a source route and the port of its source route is its "
                    "in port. When it has no source route, or the port of its source route is another port, the "
                    "packet is dropped with the reason `SPOOFED`: its route is not looked up, and no route's hits "
                    "grow.")
        return ("The packet passes the check when it has a source route, whatever the port of that route. When it "
                "has no source route, the packet is dropped with the reason `SPOOFED`: its route is not looked up, "
                "and no route's hits grow.")

    def section(self, spec, p):
        find = ("When the forwarding step takes a packet, before its route is looked up, the router checks its "
                "source address. It finds the source route of the packet: the route that the packet would take by "
                "the rules of the Routes section if its destination address were its source address, among the "
                "routes whose network its source address matches.")
        if p["default"] == "IGNORE":
            find += (" A route whose network has length 0 is never a source route: it is left out of these routes, "
                     "so that the packet may have another source route, or none.")
        left = [words for name, key, value, words in (
            ("linkdown", "routes", "AVOID", "the routes to ports that are `DOWN` (see Link failures)"),
            ("drain", "routes", "AVOID", "the routes to draining ports (see Draining)"),
            ("vlan", "miss", "NEXT", "the routes whose port is not a member of the VLAN of the packet (see VLANs)"),
            ("unroute", None, None, "the withdrawn routes (see Route withdrawal)"),
            ("routeage", None, None, "the expired routes (see Route ages)"),
            ("damping", None, None, "the suppressed routes (see Route damping)"),
            ("recursive", "miss", "NEXT", "the recursive routes whose via address gives no port (see Recursive "
                                          "routes)"))
            if spec.has(name) and (key is None or spec.param(name, key) == value)]
        if left:
            find += (" So the routes that the rules of the Routes section leave out at that moment are left out here "
                     f"too: {and_list(left)}.")
        if spec.has("linkdown") and spec.param("linkdown", "routes") == "KEEP":
            find += " The routes whose port is `DOWN` are not left out."
        if spec.has("routecache"):
            find += (" The route cache is not used for the source route: the source route is found by the lookup "
                     "rule, and the cache does not change (see Route cache).")
        if spec.has("blackhole"):
            find += (" A null route can be the source route (see Null routes): it goes to no port, so a packet whose "
                     "source route is null is dropped with the reason `SPOOFED`." if p["mode"] == "STRICT" else
                     " A null route can be the source route (see Null routes), and a packet whose source route is "
                     "null passes the check.")
        find += (" The hits of the source route do not grow. A packet that passes the check goes on, and its route "
                 "is looked up as usual.")
        notes = ["Every packet that the step takes is checked in the same way, whether a PACKET command or the "
                 "router created it."]
        earlier = earlier_rules(spec, self.NAME, "a packet that {them} drops or delivers is not checked.")
        if earlier:
            notes.append(earlier)
        return "\n\n".join([find, self.mode_text(p), " ".join(notes)])

    def drop_reasons(self, spec, p):
        return [("SPOOFED", "its source address failed the source check (see Source checks)")]

    def forward_rules(self, spec, p):
        return ["A packet whose source address fails the source check is dropped before its route is looked up "
                "(see Source checks)."]

    def port_report_fields(self, spec, p):
        return ["`<spoofed>` is the number of packets dropped with the reason `SPOOFED` whose in port is the port"]

    def shape(self, gen, p, focus):
        """Many packets arrive on the port of the source route, so that some pass a STRICT check: the packet's in
        port becomes that port, or its source becomes an address whose source route goes to its in port. The source
        route is known from the routes of tick 0 under LONGEST; under the other lookup rules only addresses whose
        routes all go to one port are used, as the generator does not know the route numbers (the ROUTE lines of
        one tick are shuffled)."""
        initial = [r for r in gen.routes if r.tick == 0 and (r.length > 0 or p["default"] == "USE")]
        longest = gen.spec.lookup == "LONGEST"

        def ports_of(address):
            routes = [r for r in initial if matches(address, r.net, r.length)]
            if longest and routes:
                return {max(routes, key=lambda r: r.length).port}
            return {r.port for r in routes}
        sources = {}
        for address in gen.hosts + [r.net if r.length == 32 else r.net + 1 for r in initial if r.length > 0]:
            ports = ports_of(address)
            if len(ports) == 1:
                sources.setdefault(ports.pop(), []).append(address)
        for k in gen.packets:
            if not gen.chance(0.6 if focus else 0.95):
                continue
            ports = ports_of(k.src)
            if len(ports) == 1:
                k.port = ports.pop()
            elif k.port in sources:
                k.src = gen.rnd.choice(sources[k.port])
            elif sources and not focus:
                k.port = gen.rnd.choice(sorted(sources))
                k.src = gen.rnd.choice(sources[k.port])
