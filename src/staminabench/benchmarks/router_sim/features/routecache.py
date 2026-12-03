"""Route cache (see engine/features/routecache.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange


class RoutecacheDef(FeatureDef):
    NAME = "routecache"
    TITLE = "Route cache"
    ADDED = "The forwarding step now keeps a cache of the routes that it found for the last destination addresses"

    def sample_params(self, spec, rnd):
        return {"size": rnd.choice((2, 3, 4)), "flush": rnd.choice(("FLUSH", "KEEP")),
                "cost": rnd.choice(("SLOT", "FREE"))}

    def param_changes(self, spec, p, rnd):
        size = rnd.choice([v for v in (2, 3, 4) if v != p["size"]])
        return [
            ParamChange("size", size, f"The route cache now holds up to {size} entries instead of {p['size']}"),
            ParamChange("flush", "KEEP" if p["flush"] == "FLUSH" else "FLUSH",
                        "A ROUTE command now leaves the route cache as it is" if p["flush"] == "FLUSH"
                        else "A ROUTE command now empties the route cache"),
            ParamChange("cost", "FREE" if p["cost"] == "SLOT" else "SLOT",
                        "A packet that misses the route cache now counts once toward the packets of the forwarding "
                        "step, like any packet" if p["cost"] == "SLOT" else
                        "A packet that misses the route cache now counts twice toward the packets of the forwarding "
                        "step"),
        ]

    def section(self, spec, p):
        n = p["size"]
        flush = ("Every ROUTE command that takes effect, one that writes `ROUTE_SET`, empties the cache right after "
                 "its event, whether it created a route or changed the port of one. A ROUTE command that writes "
                 "`ROUTE_FAILED` leaves the cache as it is." if p["flush"] == "FLUSH" else
                 "ROUTE commands leave the cache as it is: its entries stay, even when the lookup rule would now "
                 "give another route for their addresses, such as the route of a newer or longer network.")
        if spec.has("blackhole"):
            flush += (" A NULL command, which writes `ROUTE_SET` too, empties the cache in the same way (see Null "
                      "routes)." if p["flush"] == "FLUSH" else
                      " NULL commands leave the cache as it is too (see Null routes).")
        if spec.has("unroute"):
            flush += (" An UNROUTE command leaves the cache as it is (see Route withdrawal), but a withdrawn route is "
                      "not a route of any packet, so a packet whose entry holds a withdrawn route misses the cache.")
        cost = ("A packet that misses the cache counts twice toward the packets that the forwarding step may take "
                "(see Forwarding): right after its route is looked up, the number of packets that the step may "
                "still take goes down by 1 more, unless it is 0 already. So when it was the last packet that the "
                "step could take, it is still forwarded, and when one packet was left after it, the step takes no "
                "packet after it. A packet that hits the cache counts once."
                + (" A packet that misses the cache and is then held gives back only its own place (see "
                   "Backpressure): the extra place that its miss took stays taken." if spec.has("backpressure")
                   and spec.param("backpressure", "slot") == "FREE" else "") if p["cost"] == "SLOT" else
                "A packet that misses the cache counts once toward the packets that the forwarding step may take, "
                "like a packet that hits it.")
        restricted = []
        if spec.has("linkdown"):
            if spec.param("linkdown", "routes") == "AVOID":
                restricted.append("A route to a port that is `DOWN` is not a route of the packet (see Link "
                                  "failures), so a packet whose entry holds such a route misses the cache.")
            else:
                restricted.append("A packet whose entry holds a route to a port that is `DOWN` still hits the cache "
                                  "(see Link failures).")
        if spec.has("drain"):
            if spec.param("drain", "routes") == "AVOID":
                restricted.append("A route to a draining port is not a route of the packet (see Draining), so a "
                                  "packet whose entry holds such a route misses the cache.")
            else:
                restricted.append("A packet whose entry holds a route to a draining port still hits the cache (see "
                                  "Draining).")
        if spec.has("vlan"):
            if spec.param("vlan", "miss") == "NEXT":
                restricted.append("A route whose port is not a member of the VLAN of the packet is not a route of "
                                  "the packet (see VLANs), so a packet whose entry holds such a route misses the "
                                  "cache.")
            else:
                restricted.append("A packet whose entry holds a route whose port is not a member of the VLAN of the "
                                  "packet still hits the cache (see VLANs).")
        if spec.has("blackhole"):
            restricted.append("A null route is cached like any route (see Null routes): a packet whose lookup finds a "
                              "null route makes an entry with it, and a packet whose entry holds a route that is null "
                              "at that moment hits the cache, takes that route and is dropped with the reason "
                              "`NULLED`.")
        return "\n\n".join([
            f"The forwarding step keeps a route cache of at most {n} entries. An entry holds a destination address "
            "and a route, no two entries hold the same address, and the entries are in cache order, the most "
            "recently used first. At tick 0 the cache is empty. An entry holds a route, not a port: a packet that "
            "takes the route of an entry goes to the port that the route goes to at that moment.",
            " ".join([
                "When the forwarding step forwards a packet and finds the route that it takes (see Forwarding), it "
                "uses the cache. The packet hits the cache when an entry holds its destination address and the "
                "route of that entry is one of the routes of the packet at that moment (see Routes): the packet "
                "takes the route of the entry, even when the lookup rule would give another route, the entry moves "
                "to the first place in cache order, and the hits of the cache grow by 1. Otherwise the packet "
                "misses the cache: the misses of the cache grow by 1, the route of the packet is looked up by the "
                "lookup rule (see Routes), and the entry that holds its destination address, when there is one, "
                "leaves the cache. When the lookup found a route, a new entry with the destination address and "
                "that route goes first in cache order, and when the cache then holds more than "
                f"{n} entries, the last entry in cache order leaves it. When the lookup found no route, no entry is "
                "made, and the packet is dropped with the reason `NOROUTE`. Either way, a packet that has a route "
                "goes on with it as the Forwarding section says, from the moment that the hits of the route grow by "
                "1."] + restricted + [
                "A packet that is dropped, or taken care of in another way, before its route is looked up (see "
                "Forwarding) neither hits nor misses the cache."]),
            flush,
            cost,
        ])

    def route_rules(self, spec, p):
        return ["When the forwarding step finds the route of a packet, the route cache may give it instead of the "
                "lookup rule (see Route cache)."]

    def forward_rules(self, spec, p):
        if p["cost"] == "SLOT":
            return ["A packet that misses the route cache counts twice toward the packets of the step (see Route "
                    "cache)."]
        return []

    def report_lines(self, spec, p):
        return ["`CACHE <hits> <misses>`, where hits is the number of packets that hit the route cache and misses "
                "the number of packets that missed it (see Route cache).",
                "A line per entry of the route cache at the end, in cache order, the first entry first: `CACHED "
                "<address> <network>`, with the destination address of the entry and the network of its route; no "
                "line when the cache is empty."]

    def shape(self, gen, p, focus):
        from staminabench.benchmarks.router_sim.sessions import RouteCmd  # sessions imports the registry
        if not focus:
            return
        for _ in range(gen.rnd.randint(1, 3)):
            net, length = gen.rnd.choice(gen.nets)
            gen.routes.append(RouteCmd(gen.rnd.randint(2, 14), net, length, gen.port()))
        gen.routes.sort(key=lambda r: r.tick)
