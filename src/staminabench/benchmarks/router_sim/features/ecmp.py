"""Equal-cost paths (see engine/features/ecmp.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list


class EcmpDef(FeatureDef):
    NAME = "ecmp"
    TITLE = "Equal-cost paths"
    ADDED = ("Routes can now have a second port, the key `alt` of ROUTE commands, and their packets are spread over "
             "the two ports")

    def sample_params(self, spec, rnd):
        return {"pick": rnd.choice(("HASH", "LEAST"))}

    def param_changes(self, spec, p, rnd):
        if p["pick"] == "HASH":
            return [ParamChange("pick", "LEAST", "A packet of a route with a second port now goes to the one of the "
                                                 "two ports whose queue has fewer bytes")]
        return [ParamChange("pick", "HASH", "A packet of a route with a second port now goes to the port that the sum "
                                            "of the numbers of its addresses gives")]

    def pick_text(self, p) -> str:
        if p["pick"] == "HASH":
            return ("The pick is `HASH`: the eight numbers of the source address and of the destination address of the "
                    "packet are added up. When the sum is even, the out port is the port of the route, and when it is "
                    "odd, the second port. For example, a packet from 10.0.0.1 to 192.168.1.2 has the sum 10 + 0 + 0 + "
                    "1 + 192 + 168 + 1 + 2 = 374, which is even, so its out port is the port of the route.")
        return ("The pick is `LEAST`: the out port is the one of the two ports whose queue has fewer bytes at that "
                "moment, and the port of the route when the two queues have the same bytes. A packet that a port is "
                "sending is not in its queue, and the forwarding of the packets before it in the same forwarding step "
                "counts.")

    def linkdown_text(self, spec) -> str:
        if not spec.has("linkdown"):
            return ""
        if spec.param("linkdown", "routes") == "AVOID":
            return (" When the second port is `DOWN` at that moment, no pick is made, and the out port is the port of "
                    "the route. A route whose port is `DOWN` is not a route of the packet at all, whatever its second "
                    "port (see Link failures).")
        return (" The pick does not look at the states of the ports, so a packet may go to a second port that is "
                "`DOWN` and wait in its queue (see Link failures).")

    def section(self, spec, p):
        null = (" A NULL command leaves its route with no second port (see Null routes)." if spec.has("blackhole")
                else "")
        commands = ["a ROUTE command"] + [words for name, words in (("blackhole", "a NULL command"),
                                                                    ("unroute", "an UNROUTE command"))
                                          if spec.has(name)]
        null += (" The number of times that the pick chose the second port of a route counts over the whole run: "
                 f"{and_list(commands, 'or')} that changes the route keeps it, as it keeps the hits of the route, "
                 "also when the route gets another second port or none.")
        return "\n\n".join([
            "A route may have a second port. A ROUTE command that takes effect with the key `alt` gives its route the "
            "port `alt` as its second port, and a ROUTE command that takes effect without the key `alt` leaves its "
            "route with no second port. When `alt` names a port that the router lacks, or the same port as the key "
            "`port` of the command, the route gets no second port. A ROUTE command that names a port that the router "
            "lacks changes nothing." + null,
            "Once the forwarding step has found the route of a packet, when that route has a second port, the pick "
            "says whether the out port of the packet is the port of the route or its second port. " + self.pick_text(p)
            + self.linkdown_text(spec),
        ])

    def route_keys(self, spec, p):
        return [("alt=<port>", "The `alt` of a ROUTE command is a port, and it may name a port that the router "
                               "lacks.")]

    def out_rules(self, spec, p):
        return ["When the route has a second port, the out port may be that second port instead (see Equal-cost "
                "paths)."]

    def route_report_fields(self, spec, p):
        return ["`<second>` is the second port of the route at the end, or `-` when it has none",
                "`<alts>` is the number of times the pick chose the second port of the route, whatever happened to the "
                "packet after that"]

    def route_tokens(self, gen, p, route, focus):
        if gen.chance(0.7 if focus else 0.25):
            return [f"alt={gen.port()}"]
        return []
