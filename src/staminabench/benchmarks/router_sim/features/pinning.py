"""Flow pinning (see engine/features/pinning.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.pbr import ORDER, before_text, earlier_titles, routeless_text
from staminabench.benchmarks.router_sim.texts import and_list

IDLES = (4, 6, 8, 10)
CHANGES = {"ALL": "Every `ROUTE_SET` event now removes every pin",
           "MATCH": "A `ROUTE_SET` event now removes the pins of the flows whose destination address matches the "
                    "network of the route",
           "KEEP": "A `ROUTE_SET` event now leaves the pins as they are"}


class PinningDef(FeatureDef):
    NAME = "pinning"
    TITLE = "Flow pinning"
    TAKES_CARE = True
    ADDED = ("The router now pins each flow of packets to the out port of its first packet, and the later packets of "
             "the flow go there without a lookup")

    def sample_params(self, spec, rnd):
        return {"idle": rnd.choice(IDLES), "refresh": rnd.choice(("USE", "MADE")),
                "change": rnd.choice(("ALL", "MATCH", "KEEP"))}

    def param_changes(self, spec, p, rnd):
        idle = rnd.choice([v for v in IDLES if v != p["idle"]])
        refresh = "MADE" if p["refresh"] == "USE" else "USE"
        change = rnd.choice([v for v in CHANGES if v != p["change"]])
        return [
            ParamChange("idle", idle, f"A pin now lasts {idle} ticks instead of {p['idle']}"),
            ParamChange("refresh", refresh, "A pin now lasts from the tick at which it was made, however often it "
                                            "is used" if refresh == "MADE" else
                        "A pin now lasts from the last tick at which a packet went to its port"),
            ParamChange("change", change, CHANGES[change]),
        ]

    def use_text(self, spec, p) -> str:
        idle = p["idle"]
        down = ""
        if spec.has("linkdown") and spec.param("linkdown", "routes") == "AVOID":
            down = (", and when the port of the pin is not `DOWN` at that moment (see Link failures), as a packet "
                    "does not go to a port that is `DOWN`")
        renew = " The last tick of the pin becomes t." if p["refresh"] == "USE" else ""
        return ("When the forwarding step takes a packet whose flow has a pin, before its route is looked up, the "
                f"pin is used when t is less than its last tick plus {idle}, that is when its last tick is "
                f"t - {idle - 1} or later{down}. Otherwise the pin is removed, the packet goes on, and its route is looked up "
                "as usual. When the pin is used, the simulator writes `PIN <packet> <port>`, with the port of the "
                "pin, and that port is the out port of the packet." + renew + " " + routeless_text(spec, "each later forwarding step that takes it checks its flow "
                                                     "again, as for any packet that it takes."))

    def pin_text(self, spec, p) -> str:
        """Where the flow of a packet that took a route is pinned among the rules of the Forwarding section on the
        out port, which act in registry order."""
        stops = {"backpressure": "held (see Backpressure)", "arp": "parked or dropped (see Neighbor resolution)"}
        if spec.has("vlan") and spec.param("vlan", "miss") == "DROP":
            stops["vlan"] = "dropped with the reason `VLAN` (see VLANs)"
        picks = {"ecmp": "the pick of Equal-cost paths", "spill": "the spill of Overflow ports"}
        later = {"arp": "the rule of Neighbor resolution acts (see Neighbor resolution)",
                 "tunnel": "the rule of Tunnels acts (see Tunnels)"}
        if spec.has("sleep") and spec.param("sleep", "wake_on") == "ROUTE":
            later["sleep"] = "an `ASLEEP` out port wakes (see Sleeping ports)"

        def on(rules, earlier):
            return [text for name, text in sorted(rules.items(), key=lambda item: ORDER.index(item[0]))
                    if spec.has(name) and (ORDER.index(name) < ORDER.index(self.NAME)) == earlier]
        before, after, then = on(stops, True), on(picks, True), on(later, False)
        text = ("A packet that takes a route pins its flow. Once the forwarding step has found its route and its out "
                "port")
        if after:
            text += f", after {and_list(after)}"
        if before:
            text += f", and when the packet was not {and_list(before, 'or')} before that"
        text += (", the flow of the packet gets a new pin, with its out port as the port and t as the last tick. "
                 "This happens before the packet asks to enter the queue of its out port, whatever happens to it "
                 "then: a packet that is dropped as it does not fit the queue still pinned its flow.")
        if then:
            text += " The flow is pinned before " + " and before ".join(then) + "."
        if spec.has("recursive"):
            instead = [words for name, words in (("ecmp", "the second port of the recursive route (see Equal-cost "
                                                          "paths)"),
                                                 ("spill", "its spill port (see Overflow ports)")) if spec.has(name)]
            text += (" A packet that takes a recursive route pins its flow too, with its out port at that moment: the "
                     "port that its via address gave (see Recursive routes)"
                     + (f", or {and_list(instead, 'or')} when the rules above gave that port instead" if instead
                        else "") + ".")
            if spec.param("recursive", "miss") == "DROP":
                text += (" A packet that is dropped with the reason `NOVIA` has no out port, so it pins no flow (see "
                         "Recursive routes).")
        others = ["packets that go to the port of a pin"]
        if spec.has("pbr"):
            others.append("packets that a policy route sends to its port (see Policy routes)")
        others.append("packets that the forwarding step drops, or takes care of in another way, before their routes "
                      "are looked up")
        if spec.has("arp"):
            others.append("parked packets when their resolution ends (see Neighbor resolution)")
        text += f" Only packets that take a route pin flows: {and_list(others)} do not."
        return text

    def change_text(self, spec, p) -> str:
        null = " A NULL command writes a `ROUTE_SET` event too (see Null routes)." if spec.has("blackhole") else ""
        if p["change"] == "ALL":
            text = ("Every `ROUTE_SET` event removes every pin, right after the event, whatever the route." + null)
        elif p["change"] == "MATCH":
            text = ("Every `ROUTE_SET` event removes the pins of the flows whose destination address matches the "
                    "network of the route, right after the event." + null)
        else:
            text = ("`ROUTE_SET` events leave the pins as they are: a pinned flow keeps the port of its pin even when "
                    "its route now goes to another port.")
        others = []
        if spec.has("unroute"):
            others.append("a route is withdrawn (see Route withdrawal)")
        if spec.has("routeage"):
            others.append("a route expires (see Route ages)")
        if spec.has("damping"):
            others.append("a route is suppressed or reused (see Route damping)")
        if others:
            text += f" No pin changes when {and_list(others, 'or')}."
        return text

    def order_text(self, spec) -> str:
        earlier = earlier_titles(spec)
        if spec.has("pbr"):
            earlier.append("Policy routes")
        sentences = []
        if earlier:
            sentences.append(before_text(earlier, "is not seen by this rule, so it neither uses nor removes a pin"))
        if spec.has("multicast"):
            sentences.append("This rule acts before the rule of Groups: a packet to a group address whose flow has a "
                             "pin that is used goes to the port of the pin, and no replica is made (see Groups).")
        return " ".join(sentences)

    def section(self, spec, p):
        return "\n\n".join(s for s in [
            "The flow of a packet is the pair of its source address and its destination address. A flow may have a "
            "pin, which holds a port and a tick, the last tick of the pin. At tick 0 no flow has a pin. "
            + ("The last tick of a pin is the tick at which it was made, until the pin is used (see below)."
               if p["refresh"] == "USE" else
               "The last tick of a pin is the tick at which it was made: using the pin does not change it."),
            self.use_text(spec, p),
            self.pin_text(spec, p),
            self.change_text(spec, p),
            self.order_text(spec),
        ] if s)

    def events(self, spec, p):
        return [Event("PIN", "packet, port", "The pin of the flow of the packet gave it the port as its out port.")]

    def forward_rules(self, spec, p):
        return ["A packet whose flow has a pin may go to the port of the pin instead of taking a route (see Flow "
                "pinning)."]

    def out_rules(self, spec, p):
        return ["Then the flow of the packet is pinned to its out port (see Flow pinning)."]

    def report_lines(self, spec, p):
        return ["`PINNED <made> <packets>`, where made is the number of times that a flow got a pin, and packets the "
                "number of `PIN` events."]

    def shape(self, gen, p, focus):
        """Flows that repeat: in focus, later packets take the addresses of an earlier packet; and routes that
        change later, so that the pins and the changes of routes meet."""
        from staminabench.benchmarks.router_sim.sessions import RouteCmd  # sessions imports the registry
        rnd = gen.rnd
        if not focus:
            return
        for k, packet in enumerate(gen.packets[1:], 1):
            if gen.chance(0.4):
                first = gen.packets[rnd.randint(0, k - 1)]
                packet.src, packet.dst = first.src, first.dst
        for _ in range(rnd.randint(1, 2)):
            net, length = rnd.choice(gen.nets)
            gen.routes.append(RouteCmd(rnd.randint(2, 14), net, length, gen.port()))
        gen.routes.sort(key=lambda r: r.tick)
