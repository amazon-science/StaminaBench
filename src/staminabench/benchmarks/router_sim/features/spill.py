"""Overflow ports (see engine/features/spill.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange


class SpillDef(FeatureDef):
    NAME = "spill"
    TITLE = "Overflow ports"
    ADDED = ("Routes can now have a spill port, the key `spill` of ROUTE commands, which takes the packets that do not "
             "fit the queue of their out port")

    def sample_params(self, spec, rnd):
        return {"push": rnd.choice(("ROOM", "PUSH"))}

    def param_changes(self, spec, p, rnd):
        if p["push"] == "ROOM":
            return [ParamChange("push", "PUSH", "A packet that does not fit its queue now spills even when the queue "
                                                "of the spill port has no room for it")]
        return [ParamChange("push", "ROOM", "A packet that does not fit its queue now spills only when the queue of "
                                            "the spill port has room for it")]

    def when_text(self, spec, p) -> str:
        if p["push"] == "ROOM":
            when = ("It spills only when its size is at most the room of the queue of the spill port at that moment. "
                    "Otherwise it does not spill: it asks to enter the queue of its out port, and the drop rule acts "
                    "there as usual (see Queues).")
        else:
            when = "It then spills, whatever the room of the queue of the spill port."
        if not spec.has("linkdown"):
            return when
        if spec.param("linkdown", "routes") == "AVOID":
            return when + (" But a packet never spills to a spill port that is `DOWN` at that moment: then it does not "
                           "spill, and it asks to enter the queue of its out port (see Link failures).")
        return when + (" The state of the spill port does not matter, so a packet may spill to a port that is `DOWN` "
                       "and wait in its queue (see Link failures).")

    def section(self, spec, p):
        null = " A NULL command leaves its route with no spill port (see Null routes)." if spec.has("blackhole") else ""
        after = ", after the pick of Equal-cost paths," if spec.has("ecmp") else ""
        enter = (" When it does not fit there either, the drop rule acts on the queue of the spill port." if
                 p["push"] == "PUSH" else "")
        return "\n\n".join([
            "A route may have a spill port. A ROUTE command that takes effect with the key `spill` gives its route the "
            "port `spill` as its spill port, and a ROUTE command that takes effect without the key `spill` leaves its "
            "route with no spill port. When `spill` names a port that the router lacks, the route gets no spill port. "
            "A ROUTE command that names a port that the router lacks changes nothing." + null,
            f"Once the out port of a packet is found{after} and before the packet asks to enter the queue of its out "
            "port, the packet may spill: when its route has a spill port that is not its out port, and its size is "
            "larger than the room of the queue of its out port at that moment. " + self.when_text(spec, p) + " When "
            "a packet spills, the simulator writes `SPILL <packet> <port>`, with the spill port, the spill port "
            "becomes the out port of the packet, and the packet asks to enter the queue of the spill port as the "
            "Queues section says." + enter + " A packet spills at most once.",
        ])

    def route_keys(self, spec, p):
        return [("spill=<port>", "The `spill` of a ROUTE command is a port, and it may name a port that the router "
                                 "lacks.")]

    def events(self, spec, p):
        return [Event("SPILL", "packet, port", "The packet went to the port, the spill port of its route, as the queue "
                                               "of its out port had no room for it.")]

    def out_rules(self, spec, p):
        return ["When the queue of the out port has no room for the packet, the out port may become the spill port of "
                "its route (see Overflow ports)."]

    def port_report_fields(self, spec, p):
        return ["`<spilled>` is the number of `SPILL` events that named the port, whatever happened to the packet "
                "after that"]

    def route_tokens(self, gen, p, route, focus):
        if gen.chance(0.8 if focus else 0.3):
            return [f"spill={gen.port()}"]
        return []

    def shape(self, gen, p, focus):
        """In focus, a crowd: many large packets to one destination, so that its queue fills."""
        if not focus:
            return
        hot = gen.rnd.choice(gen.packets).dst
        for k in gen.packets:
            if gen.chance(0.5):
                k.dst = hot
                k.size = gen.rnd.choice((300, 400, 500))
