"""Policy routes (see engine/features/pbr.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import net_text
from staminabench.benchmarks.router_sim.engine.features import FEATURES
from staminabench.benchmarks.router_sim.features.acl import FORWARD_RULES
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

ORDER = list(FEATURES)  # the registry order


def earlier_titles(spec) -> list:
    """The titles of the sections whose rules act on a packet that the forwarding step takes before the rules of
    Policy routes and Flow pinning, for the features that are on."""
    return [title for name, title in FORWARD_RULES if spec.has(name)]


def outcomes(titles) -> list:
    """What the rules of the sections `titles`, which act before the policy routes and the pins, can do with a packet
    so that the rules after them do not see it."""
    verbs = []
    if any(title not in ("Address translation", "Local delivery", "Policy routes") for title in titles):
        verbs.append("drops")
    if "Local delivery" in titles:
        verbs.append("delivers")
    if "Policy routes" in titles:
        verbs.append("sends to a port")
    return verbs


def before_text(titles, unseen: str) -> str:
    """The sentence "The rules of A and B act before this one ...: a packet that one of them drops ... <unseen>.",
    with only the outcomes that these rules can give."""
    one = len(titles) == 1
    text = (f"The {'rule' if one else 'rules'} of {and_list(titles)} {'acts' if one else 'act'} before this one in the "
            "forwarding step (see Forwarding)")
    verbs = outcomes(titles)
    if not verbs:
        return text + "."
    return text + f": a packet that {'it' if one else 'one of them'} {and_list(verbs, 'or')} {unseen}."


def out_port_rules(spec) -> list:
    """(feature, sentence) of the rules of the Forwarding section on the out port that act on a packet whether it
    took a route or not, for the features that are on."""
    rules = []
    if spec.has("backpressure"):
        rules.append(("backpressure", f"it is held when the queue of its out port holds "
                                      f"{spec.param('backpressure', 'high')} bytes or more at that moment (see "
                                      "Backpressure)"))
    if spec.has("vlan") and spec.param("vlan", "miss") == "DROP":
        rules.append(("vlan", "it is dropped with the reason `VLAN` when its out port is not a member of its VLAN "
                              "(see VLANs)"))
    if spec.has("sleep") and spec.param("sleep", "wake_on") == "ROUTE":
        rules.append(("sleep", "its out port wakes when it is `ASLEEP`, as when the route of a packet to it is found "
                               "(see Sleeping ports)"))
    if spec.has("arp"):
        rules.append(("arp", "it is checked on its out port by the rules of Neighbor resolution as a packet whose "
                             "route the forwarding step found, and it is parked, or dropped, when its destination "
                             "address is not resolved there"))
    return rules


def routeless_text(spec, again: str) -> str:
    """The sentences on a packet that the forwarding step sends to a port without a route (Policy routes, Flow
    pinning): which rules of the Forwarding section on the out port act on it. `again` says what happens when a
    later forwarding step takes it after it was held."""
    sentences = ["The packet takes no route: its route is not looked up, and no route's hits grow."]
    lacks = []
    if spec.has("ecmp"):
        lacks.append("no second port (see Equal-cost paths)")
    if spec.has("spill"):
        lacks.append("no spill port (see Overflow ports)")
    if spec.has("tunnel"):
        lacks.append("no tunnel (see Tunnels)")
    if lacks:
        sentences.append(f"So it has {and_list(lacks)}.")
    if spec.has("blackhole"):
        sentences.append("It is never dropped with the reason `NULLED`, as it takes no route (see Null routes).")
    acts = [text for _, text in sorted(out_port_rules(spec), key=lambda item: ORDER.index(item[0]))]
    if acts:
        sentences.append("The rules of the Forwarding section on the out port that do not look at the route act on "
                         "it as on a packet that took a route, in this order: " + "; ".join(acts) + ". Then, unless "
                         "one of them held, parked or dropped it, it asks to enter the queue of its out port (see "
                         "Queues).")
    else:
        sentences.append("It asks to enter the queue of its out port at once (see Queues).")
    if spec.has("backpressure"):
        sentences.append("A held packet stays `WAITING` with no out port, and " + again)
    if spec.has("vlan") and spec.param("vlan", "miss") == "NEXT":
        sentences.append("The VLANs of its out port do not matter: the VLANs only keep a packet from taking routes, "
                         "and it takes none (see VLANs).")
    if spec.has("drain"):
        sentences.append("When its out port is draining, it asks to enter the queue all the same and is dropped with "
                         "the reason `DRAINED` (see Draining).")
    if spec.has("unroute") and spec.param("unroute", "queued") == "PURGE":
        sentences.append("The forwarding step finds no route for it, so for the rules of Route withdrawal its route "
                         "stays the one that a forwarding step found for it before, when one did (see Route "
                         "withdrawal).")
    if spec.has("routecache"):
        sentences.append("It neither hits nor misses the route cache (see Route cache).")
    return " ".join(sentences)


class PbrDef(FeatureDef):
    NAME = "pbr"
    TITLE = "Policy routes"
    TAKES_CARE = True
    ADDED = "Packets can now go to a port by their source address, with POLICY commands"

    def sample_params(self, spec, rnd):
        return {"pick": rnd.choice(("FIRST", "LONGEST")), "down": rnd.choice(("SKIP", "USE"))}

    def param_changes(self, spec, p, rnd):
        pick = "LONGEST" if p["pick"] == "FIRST" else "FIRST"
        changes = [ParamChange("pick", pick, "Of the policy routes that match a packet, the one with the longest "
                                             "network now gives its port" if pick == "LONGEST" else
                               "Of the policy routes that match a packet, the first in list order now gives its port")]
        if spec.has("linkdown"):
            down = "USE" if p["down"] == "SKIP" else "SKIP"
            changes.append(ParamChange("down", down, "A policy route whose port is `DOWN` now gives its port all the "
                                                     "same" if down == "USE" else
                                       "A policy route whose port is `DOWN` is now passed over"))
        return changes

    def pick_text(self, p) -> str:
        if p["pick"] == "FIRST":
            return "the first of them in list order"
        return ("the one with the longest network, whatever its place in the list. Two policy routes whose networks "
                "have the same length and that one address matches have the same network, so they are one policy "
                "route and there is no tie")

    def skip_text(self, spec, p) -> str:
        if spec.has("linkdown") and p["down"] == "SKIP":
            return ", leaving out those whose port is `DOWN` at that moment (see Link failures)"
        return ""

    def use_text(self, spec, p) -> str:
        if not spec.has("linkdown"):
            return ""
        if p["down"] == "SKIP":
            return (" The rules of Link failures on the routes of a packet do not act on policy routes: only this "
                    "rule leaves out policy routes to ports that are `DOWN`.")
        return (" The state of the port of a policy route does not matter: a policy route whose port is `DOWN` gives "
                "its port all the same, and the packet may wait in the queue of that port (see Link failures). The "
                "rules of Link failures on the routes of a packet do not act on policy routes.")

    def order_text(self, spec) -> str:
        earlier = earlier_titles(spec)
        sentences = []
        if earlier:
            sentences.append(before_text(earlier, "is not seen by the policy routes"))
        if spec.has("multicast"):
            sentences.append("This rule acts before the rule of Groups: a packet to a group address whose source "
                             "address matches a policy route goes to the port of the policy route, and no replica "
                             "is made (see Groups).")
        return " ".join(sentences)

    def section(self, spec, p):
        return "\n\n".join(s for s in [
            "The router holds a list of policy routes, in list order, the order in which they were added. A policy "
            "route has a source network and a port. At tick 0 the list is empty. A `POLICY` command that takes "
            "effect when the router has the port that it names adds a policy route with the network `src` and that "
            "port at the end of the list, when no policy route has that network; when a policy route has that "
            "network, that policy route now goes to that port and keeps its place in the list and its hits. In both "
            "cases the simulator writes `POLICY_SET <network> <port>`. When the router lacks the port, the command "
            "changes nothing, and the simulator writes `POLICY_FAILED <network>`. Policy routes are not routes: they "
            "are not numbered with the routes, and the rules of the Routes section do not act on them.",
            "When the forwarding step takes a packet, before its route is looked up, the router finds the policy "
            f"routes whose network the source address of the packet matches{self.skip_text(spec, p)}. When there is "
            "none, the packet goes on, and its route is looked up as usual. Otherwise the policy route that the "
            f"packet takes is {self.pick_text(p)}. The hits of that policy route grow by 1, the simulator writes "
            "`POLICY <packet> <port>`, with the port of the policy route, and that port is the out port of the "
            "packet." + self.use_text(spec, p) + " " + routeless_text(spec, "each later forwarding step that takes it checks it against the "
                                                  "policy routes again, as any packet that it takes."),
            self.order_text(spec),
        ] if s)

    def commands(self, spec, p):
        return ["`POLICY at=<tick> src=<network> port=<port>`: the packets whose source address matches the network "
                "go to the port (see Policy routes)."]

    def workload_notes(self, spec, p):
        return ["In the network `src` of a POLICY command too, every bit of the address after the first bits, as "
                "many as its length, is 0."]

    def events(self, spec, p):
        return [Event("POLICY_SET", "network, port", "A POLICY command made the policy route of the source network "
                                                     "go to the port."),
                Event("POLICY_FAILED", "network", "A POLICY command named a port that the router lacks."),
                Event("POLICY", "packet, port", "A policy route gave the packet the port as its out port.")]

    def forward_rules(self, spec, p):
        return ["A packet whose source address matches a policy route goes to the port of the policy route instead "
                "of taking a route (see Policy routes)."]

    def report_lines(self, spec, p):
        return ["A line per policy route, in list order: `PBR <network> <port> <hits>`, with its source network, "
                "its port at the end and its hits, the number of `POLICY` events that it caused; no line when the "
                "list is empty."]

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        commands = []
        for _ in range(rnd.randint(2, 4) if focus else rnd.choice((0, 0, 1))):
            if gen.chance(0.8):
                net, length = rnd.choice(gen.nets)
            else:
                net, length = rnd.choice(gen.hosts), 32
            tick = 0 if gen.chance(0.5) else rnd.randint(1, min(gen.end - 1, 14))
            commands.append((tick, f"POLICY at={tick} src={net_text(net, length)} port={gen.port()}"))
        return commands
