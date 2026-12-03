"""Policy routes: POLICY commands build a list of policy routes, each a source network and a port. A packet whose
source address matches a policy route goes to its port without a route lookup; by parameters, the first matching
policy route in list order or the one with the longest network, and a policy route to a DOWN port is skipped or
used."""

from ..core_names import net_text, packet_name, matches, parse_net
from ..feature import Feature
from .linkdown import DOWN


def to_port(sim, packet, route, port):
    """`packet` goes on from the point where its out port `port` was found, as in the core's forwarding: the
    features' out_port rules act (route is None for a packet that took no route), then it asks to enter the queue
    of its out port."""
    for f in sim.features:
        port = f.out_port(packet, route, port)
        if port is None:  # the feature took care of the packet
            return
    sim.admit(packet, port)


class Policy:
    def __init__(self, net, length, port):
        self.net = net
        self.length = length
        self.port = port  # the name of a port of the router
        self.hits = 0


class Pbr(Feature):
    NAME = "pbr"
    COMMANDS = ("POLICY",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.policies = []  # in list order

    def command(self, name, fields):
        sim = self.sim
        net, length = parse_net(fields["src"])
        if sim.port(fields["port"]) is None:
            sim.emit("POLICY_FAILED", net_text(net, length))
            return
        policy = next((q for q in self.policies if (q.net, q.length) == (net, length)), None)
        if policy is None:
            self.policies.append(Policy(net, length, fields["port"]))
        else:
            policy.port = fields["port"]
        sim.emit("POLICY_SET", net_text(net, length), fields["port"])

    def forward_instead(self, packet):
        sim = self.sim
        policies = [q for q in self.policies if matches(packet.src, q.net, q.length)
                    and (self.params["down"] == "USE" or sim.port(q.port).state != DOWN)]
        if not policies:
            return False
        if self.params["pick"] == "FIRST":
            policy = policies[0]
        else:  # LONGEST: two matching policy routes of one length have the same network
            policy = max(policies, key=lambda q: q.length)
        policy.hits += 1
        sim.emit("POLICY", packet_name(packet), policy.port)
        to_port(sim, packet, None, sim.port(policy.port))
        return True

    def report(self):
        return [f"PBR {net_text(q.net, q.length)} {q.port} {q.hits}" for q in self.policies]
