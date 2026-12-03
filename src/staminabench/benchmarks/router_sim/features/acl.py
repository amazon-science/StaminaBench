"""Access lists (see engine/features/acl.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import matches, net_text
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

# The features whose rules act on a packet that the forwarding step takes, before its route is looked up, in
# registry order, with their titles: the model feature ttl and the features of batch F1.
FORWARD_RULES = (("ttl", "Hop limits"), ("acl", "Access lists"), ("police", "Policing"),
                 ("nat", "Address translation"), ("conntrack", "Stateful firewall"), ("quota", "Byte quotas"),
                 ("local", "Local delivery"), ("rpf", "Source checks"))
NEVER_DROP = ("nat",)  # Address translation changes the destination of a packet before the lookup, but never drops it


def earlier_rules(spec, name: str, then: str) -> str:
    """The sentence "The rules of A and B act before this one ...: <then>" for the features of FORWARD_RULES that
    come before `name`, are on and may drop a packet, or "" when none is. In `then`, "{them}" stands for "it" or "one
    of them"."""
    names = [n for n, _ in FORWARD_RULES]
    titles = [title for n, title in FORWARD_RULES[:names.index(name)] if spec.has(n) and n not in NEVER_DROP]
    if not titles:
        return ""
    one = len(titles) == 1
    return (f"The {'rule' if one else 'rules'} of {and_list(titles)} {'acts' if one else 'act'} before this one in "
            "the forwarding step (see Forwarding): " + then.format(them="it" if one else "one of them"))


class AclDef(FeatureDef):
    NAME = "acl"
    TITLE = "Access lists"
    ADDED = "The router now has an access list, built by PERMIT and DENY commands, that can drop packets"

    def sample_params(self, spec, rnd):
        return {"field": rnd.choice(("DST", "DST", "SRC")),
                "default": rnd.choice(("PERMIT", "PERMIT", "PERMIT", "DENY")),
                "match": rnd.choice(("FIRST", "LONGEST"))}

    def param_changes(self, spec, p, rnd):
        field = "SRC" if p["field"] == "DST" else "DST"
        default = "DENY" if p["default"] == "PERMIT" else "PERMIT"
        match = "LONGEST" if p["match"] == "FIRST" else "FIRST"
        return [
            ParamChange("field", field, "The access list now matches the source addresses of packets instead of "
                                        "their destination addresses" if field == "SRC" else
                        "The access list now matches the destination addresses of packets instead of their source "
                        "addresses"),
            ParamChange("default", default, "A packet that no rule of the access list matches is now dropped"
                        if default == "DENY" else "A packet that no rule of the access list matches now goes on"),
            ParamChange("match", match, "The rule of the access list that decides on a packet is now the matching "
                                        "rule with the longest network" if match == "LONGEST" else
                        "The rule of the access list that decides on a packet is now the first matching rule in list "
                        "order"),
        ]

    def address(self, p) -> str:
        return "destination address" if p["field"] == "DST" else "source address"

    def match_text(self, p) -> str:
        if p["match"] == "FIRST":
            return "Of them, the first one in list order decides."
        return ("Of them, the one with the longest network decides, the one whose network has the largest length, "
                "whatever its place in the list. Two rules whose networks have the same length and that one address "
                "matches have the same network, so they are one rule and there is no tie.")

    def default_text(self, p) -> str:
        if p["default"] == "PERMIT":
            return "When no rule matches the packet, no rule's hits grow, and the packet goes on."
        return ("When no rule matches the packet, no rule's hits grow, and the packet is dropped with the reason "
                "`DENIED`, as above.")

    def section(self, spec, p):
        address = self.address(p)
        decide = " ".join([
            f"When the forwarding step takes a packet, before its route is looked up, the access list decides on it "
            f"by its {address}. The rules that match the packet are the rules whose network its {address} matches.",
            self.match_text(p),
            "The hits of the rule that decides grow by 1. When its action is `DENY`, the packet is dropped with the "
            "reason `DENIED`: its route is not looked up, and no route's hits grow. When its action is `PERMIT`, the "
            "packet goes on.",
            self.default_text(p),
        ])
        notes = ["Every packet that the step takes is decided on in the same way, whether a PACKET command or the "
                 "router created it."]
        if spec.has("ttl"):
            notes.append("The rule of Hop limits acts before this one in the forwarding step (see Forwarding): the "
                         "ttl of a packet that has one goes down before the access list decides on it, and a packet "
                         "that the rule of Hop limits drops is not decided on and adds no hits.")
        if spec.has("linkdown"):
            notes.append("The access list does not look at ports: it decides in the same way whatever the states "
                         "of the ports, also on a packet whose in port is `DOWN`.")
        return "\n\n".join([
            "The router holds an access list: a list of rules, each with a network, an action, `PERMIT` or `DENY`, "
            "and hits, the number of times that it decided on a packet. At tick 0 the list is empty. When a "
            "`PERMIT` or `DENY` command takes effect and no rule of the list has its network, a new rule with that "
            "network and 0 hits is added at the end of the list; when a rule has its network, that rule keeps its "
            "place in the list and its hits. In both cases the rule now has the action of the command, `PERMIT` for "
            "a PERMIT command and `DENY` for a DENY command, and the simulator writes `ACL_SET <action> <network>`, "
            "with that action and the network. A rule stays in the list for the whole run.",
            decide,
            " ".join(notes),
        ])

    def commands(self, spec, p):
        return ["`PERMIT at=<tick> net=<network>`: the rule of the access list for the network lets packets go on "
                "(see Access lists).",
                "`DENY at=<tick> net=<network>`: the rule of the access list for the network drops packets (see "
                "Access lists)."]

    def workload_notes(self, spec, p):
        return ["In the network of a PERMIT or DENY command, every bit of the address after the first bits, as many "
                "as its length, is 0."]

    def events(self, spec, p):
        return [Event("ACL_SET", "action, network", "A PERMIT or DENY command gave the rule of the access list with "
                                                    "the network the action, `PERMIT` or `DENY`.")]

    def drop_reasons(self, spec, p):
        return [("DENIED", "the access list denied it (see Access lists)")]

    def forward_rules(self, spec, p):
        return ["A packet may be dropped by the access list before its route is looked up (see Access lists)."]

    def report_lines(self, spec, p):
        return ["A line per rule of the access list, in list order: `ACL <action> <network> <hits>`, with the "
                "action of the rule at the end, its network and its hits. There is no such line when the list is "
                "empty."]

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        commands = []
        used = []
        # Rules that differ from the default show it: mostly DENY rules under PERMIT, PERMIT rules under DENY. Under
        # DENY, most PERMIT rules hold an address of the workload's packets, so that some traffic goes on. Outside
        # focus, DENY rules hold few packets, and under DENY a PERMIT rule for 0.0.0.0/0 lets most traffic go on.
        other = "DENY" if p["default"] == "PERMIT" else "PERMIT"
        if not focus and other == "PERMIT":
            commands.append((0, "PERMIT at=0 net=0.0.0.0/0"))
        n = rnd.randint(2, 5) if focus else rnd.randint(1, 3)
        for _ in range(n + (1 if other == "PERMIT" and focus else 0)):
            tick = 0 if gen.chance(0.6) else rnd.randint(1, min(16, gen.end - 1))
            if used and gen.chance(0.2):
                net = rnd.choice(used)
            elif other == "PERMIT" and gen.packets and gen.chance(0.7):
                net = self.covering(gen, p, rnd.choice(gen.packets))
            elif gen.chance(0.75):
                net = net_text(*rnd.choice(gen.nets))
            elif gen.chance(0.7):
                net = net_text(rnd.choice(gen.hosts), 32)
            else:
                net = rnd.choice(("0.0.0.0/0", f"{rnd.choice((8, 9, 77))}.0.0.0/8"))
            used.append(net)
            if net == "0.0.0.0/0":
                action = "PERMIT"  # a DENY rule for every address would leave little traffic
            elif other == "PERMIT":
                action = other if gen.chance(0.8) else p["default"]
            else:
                action = other if gen.chance(0.55 if focus else 0.4) else p["default"]
            if action == "DENY" and not focus:
                net = self.rare(gen, p)
            commands.append((tick, f"{action} at={tick} net={net}"))
        return commands

    def rare(self, gen, p) -> str:
        """A network that holds few packets of the workload: the address of one packet that no other packet has, or
        a network of addresses outside the workload's networks."""
        addresses = [k.dst if p["field"] == "DST" else k.src for k in gen.packets]
        lone = [address for address in addresses if addresses.count(address) == 1]
        if lone and gen.chance(0.7):
            return net_text(gen.rnd.choice(lone), 32)
        return f"{gen.rnd.choice((8, 9, 77, 203))}.0.0.0/8"

    def covering(self, gen, p, packet) -> str:
        """A network of the workload that holds the address of `packet` that the rules match, or that address."""
        address = packet.dst if p["field"] == "DST" else packet.src
        nets = [(net, length) for net, length in gen.nets if length > 0 and matches(address, net, length)]
        return net_text(*gen.rnd.choice(nets)) if nets else net_text(address, 32)
