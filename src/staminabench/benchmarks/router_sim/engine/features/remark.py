"""Priority marking: MARK commands make a list of marking rules; the rule of a packet gives it its priority, right
after its ARRIVE event or when the forwarding step takes it, by a parameter `when`."""

from ..core_names import matches, net_text, packet_name, parse_net
from ..feature import Feature
from .linkdown import DOWN


class MarkRule:
    def __init__(self, net, length):
        self.net = net
        self.length = length
        self.prio = None
        self.matched = 0  # packets whose rule it was when they were marked


class Remark(Feature):
    NAME = "remark"
    COMMANDS = ("MARK",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.rules = []  # list order

    def command(self, name, fields):
        net, length = parse_net(fields["net"])
        rule = next((r for r in self.rules if (r.net, r.length) == (net, length)), None)
        if rule is None:
            rule = MarkRule(net, length)
            self.rules.append(rule)
        rule.prio = int(fields["prio"])
        self.sim.emit("MARK_SET", net_text(net, length), rule.prio)

    def rule_of(self, packet):
        rules = [r for r in self.rules if matches(packet.dst, r.net, r.length)]
        if not rules:
            return None
        return rules[0] if self.params["match"] == "FIRST" else max(rules, key=lambda r: r.length)

    def mark(self, packet):
        rule = self.rule_of(packet)
        if rule is None:
            return
        rule.matched += 1
        if rule.prio != packet.prio:
            packet.prio = rule.prio
            self.sim.emit("REMARK", packet_name(packet), packet.prio)

    def on_arrive(self, packet):
        if self.params["when"] == "ARRIVAL" and self.sim.port(packet.port_in).state != DOWN:
            self.mark(packet)

    def forward_instead(self, packet):
        if self.params["when"] == "FORWARD":
            self.mark(packet)
        return False

    def packet_fields(self, packet):
        return [packet.prio]

    def report(self):
        return [f"MARK {net_text(r.net, r.length)} {r.prio} {r.matched}" for r in self.rules]
