"""Backpressure (see engine/features/backpressure.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import matches
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list, packets_text

HIGHS = (300, 400, 500, 600)


class BackpressureDef(FeatureDef):
    NAME = "backpressure"
    TITLE = "Backpressure"
    ADDED = "A packet whose out port has a long queue is now held in the ingress queue"

    def sample_params(self, spec, rnd):
        return {"high": rnd.choice(HIGHS), "slot": rnd.choice(("USED", "FREE")),
                "order": rnd.choice(("KEEP", "FIRST", "LAST"))}

    def param_changes(self, spec, p, rnd):
        high = rnd.choice([v for v in HIGHS if v != p["high"]])
        slot = "FREE" if p["slot"] == "USED" else "USED"
        order = rnd.choice([v for v in ("KEEP", "FIRST", "LAST") if v != p["order"]])
        return [
            ParamChange("high", high, f"A packet is now held when the queue of its out port holds {high} bytes or "
                                      f"more instead of {p['high']}"),
            ParamChange("slot", slot, "A held packet now gives its place among the packets of the forwarding step "
                                      "back" if slot == "FREE" else
                        "A held packet now counts among the packets that the forwarding step takes"),
            ParamChange("order", order, {"KEEP": "The packets that were held now get no special place in the "
                                                 "ingress order",
                                         "FIRST": "The packets that were held are now taken before the other "
                                                  "waiting packets",
                                         "LAST": "The packets that were held are now taken after the other waiting "
                                                 "packets"}[order]),
        ]

    def slot_text(self, spec, p) -> str:
        if p["slot"] == "USED":
            return f"It counts as one of the {packets_text(spec.fwd)} that the step may take."
        return (f"It does not count as one of the {packets_text(spec.fwd)} that the step may take: the step may "
                "take one more packet in its place. Only the step that holds a packet gives its place back: a packet "
                "that an earlier step held counts as usual when this step forwards, drops or delivers it.")

    def order_text(self, p) -> str:
        if p["order"] == "KEEP":
            return ("A held packet gets no special place in the ingress order: in the later forwarding steps the "
                    "ingress order is made as the Forwarding section says, with the held packets among the other "
                    "waiting packets.")
        where = ("before", "front") if p["order"] == "FIRST" else ("after", "end")
        return (f"In every forwarding step, the waiting packets that were held are taken {where[0]} the other "
                "waiting packets: the ingress order of the step is made as the Forwarding section says, and then "
                f"the packets that were held are moved to its {where[1]}, in the order that they have in it. The "
                "packets that were held are the waiting packets that were held at least once.")

    def again_text(self, spec) -> str:
        again = ["Each time a later forwarding step takes a held packet, the packet is forwarded like any packet that "
                 "the step takes."]
        if spec.has("ttl"):
            again.append("When it has a ttl, its ttl goes down by 1 again.")
        if spec.has("acl"):
            again.append("The access list decides on it again, and the hits of the rule that decides grow again.")
        if spec.has("police"):
            again.append("It is checked against the bucket of its in port again, and it takes tokens again.")
        if spec.has("local"):
            again.append("It is delivered when its destination address has become an address of the router.")
        if spec.has("rpf"):
            again.append("Its source address is checked again.")
        again.append("Its route is looked up again, the hits of the route that it takes grow again, and it may be "
                     "held again.")
        return " ".join(again)

    def section(self, spec, p):
        high = p["high"]
        hold = " ".join([
            "Once the forwarding step has found the route of a packet and the hits of the route grew, the router "
            "looks at the bytes of the queue of its out port at that moment, before the packet asks to enter it. "
            f"When they are {high} or more, the packet is held: the simulator writes `HELD <packet> <port>`, with "
            "that port, and the packet does not ask to enter the queue. It stays `WAITING` in the ingress queue and "
            "has no out port, and it is not taken again in the same forwarding step.",
            self.slot_text(spec, p),
            f"When the bytes are less than {high}, the packet asks to enter the queue as usual (see Queues)."])
        if spec.has("linkdown"):
            hold += (" The bytes of the queue of a port count whatever the state of the port, also when it is "
                     "`DOWN`.")
        changes = [text for name, text in (
            ("vlan", "the check of its VLAN on the out port (see VLANs)"),
            ("ecmp", "the pick of the second port of the route (see Equal-cost paths)"),
            ("spill", "the spill port of the route (see Overflow ports)"),
            ("sleep", "the wake of an `ASLEEP` out port (see Sleeping ports)"),
            ("tunnel", "the tunnel of the route (see Tunnels)"),
            ("arp", "the check of its destination address on the out port (see Neighbor resolution)"))
            if spec.has(name) and (name != "vlan" or spec.param("vlan", "miss") == "DROP")
            and (name != "sleep" or spec.param("sleep", "wake_on") == "ROUTE")]
        if changes:
            hold += (" The port whose queue the router looks at is the port of the route: the rules of other sections "
                     f"on the out port, such as {and_list(changes)}, act after this check, and only on a packet that "
                     "is not held.")
        givers = [words for feature, words in (("pbr", "a policy route (see Policy routes)"),
                                         ("pinning", "a pin (see Flow pinning)")) if spec.has(feature)]
        if givers:
            hold += (f" For a packet that {and_list(givers, 'or')} sends to a port without a route, the port whose "
                     "queue the router looks at is that port.")
        if spec.has("recursive"):
            hold += (" For a recursive route, the port of the route here is the port that its via address gives (see "
                     "Recursive routes), not the port of its ROUTE command.")
        if spec.has("multicast"):
            hold += (" A packet that goes to the member ports of its group takes no route, so it is never held: it "
                     "and its replicas ask to enter their queues whatever their bytes (see Groups).")
        later = [self.order_text(p), self.again_text(spec)]
        if spec.ingress == "ROUND":
            later.append("A held packet is a packet that the forwarding step took: when it is the last packet that "
                         "a forwarding step took, the ingress order of the next forwarding step starts from the port "
                         "that comes right after its in port.")
        if spec.has("aging"):
            later.append("A held packet is `WAITING`, so its wait grows in the tally step, and the rules of Queue "
                         "aging treat it as any other waiting packet.")
        return "\n\n".join([hold, " ".join(later)])

    def events(self, spec, p):
        return [Event("HELD", "packet, port", "The packet stays in the ingress queue, because the queue of the port "
                                              "holds too many bytes.")]

    def forward_rules(self, spec, p):
        rules = []
        if p["order"] != "KEEP":
            where = "before" if p["order"] == "FIRST" else "after"
            rules.append(f"The packets that were held are taken {where} the other waiting packets (see "
                         "Backpressure).")
        if p["slot"] == "FREE":
            rules.append(f"A packet that the step holds does not count toward these {packets_text(spec.fwd)}, but a "
                         "packet that an earlier step held counts as usual when this step does not hold it again "
                         "(see Backpressure).")
        return rules

    def out_rules(self, spec, p):
        return [f"When the queue of the out port holds {p['high']} bytes or more at that moment, the packet is held "
                "in the ingress queue instead and does not ask to enter the queue (see Backpressure)."]

    def packet_report_fields(self, spec, p):
        return ["`<holds>` is the number of times that the packet was held (see Backpressure)"]

    def shape(self, gen, p, focus):
        """In focus, many packets go to one routed network, so that its queue grows."""
        if not focus or not gen.routes:
            return
        route = gen.rnd.choice(gen.routes)
        hosts = [h for h in gen.hosts if matches(h, route.net, route.length)]
        for k in gen.packets:
            if gen.chance(0.5):
                k.dst = gen.rnd.choice(hosts) if hosts and gen.chance(0.7) else self.host(gen, route)

    def host(self, gen, route) -> int:
        """An address of the network of `route`."""
        return route.net if route.length == 32 else route.net + gen.rnd.randint(1, 100)
