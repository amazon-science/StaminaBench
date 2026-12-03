"""Access lists: PERMIT and DENY commands build a list of rules; when the forwarding step takes a packet, before its
route is looked up, the rule that matches its destination or source address (the first one in list order, or the
one with the longest network) lets it go on or drops it, and a default action decides when none matches."""

from ..core_names import matches, net_text, parse_net
from ..feature import Feature


class AclRule:
    def __init__(self, net, length, action):
        self.net = net
        self.length = length
        self.action = action  # PERMIT or DENY
        self.hits = 0  # times it decided on a packet


class Acl(Feature):
    NAME = "acl"
    COMMANDS = ("PERMIT", "DENY")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.rules = []  # list order
        self.by_net = {}

    def command(self, name, fields):
        net, length = parse_net(fields["net"])
        rule = self.by_net.get((net, length))
        if rule is None:
            rule = AclRule(net, length, name)
            self.rules.append(rule)
            self.by_net[(net, length)] = rule
        else:
            rule.action = name
        self.sim.emit("ACL_SET", name, net_text(net, length))

    def deciding_rule(self, packet):
        address = packet.dst if self.params["field"] == "DST" else packet.src
        rules = [r for r in self.rules if matches(address, r.net, r.length)]
        if not rules:
            return None
        if self.params["match"] == "FIRST":
            return rules[0]
        return max(rules, key=lambda r: r.length)  # LONGEST: one address matches one network per length

    def forward_instead(self, packet):
        rule = self.deciding_rule(packet)
        if rule is None:
            action = self.params["default"]
        else:
            rule.hits += 1
            action = rule.action
        if action == "PERMIT":
            return False
        self.sim.drop(packet, "DENIED")
        return True

    def report(self):
        return [f"ACL {r.action} {net_text(r.net, r.length)} {r.hits}" for r in self.rules]
