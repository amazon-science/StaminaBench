"""Egress filters: FILTER and UNFILTER commands give a port a list of networks. When a port takes a packet in the
sending step, its filters drop the packets whose destination matches one of them (DENY) or matches none of them
(ALLOW), instead of sending them; the port then takes its next packet (NEXT) or begins no packet in that step
(WAIT)."""

from ..core_names import matches, net_text, parse_net
from ..feature import Feature


class Egress(Feature):
    NAME = "egress"
    COMMANDS = ("FILTER", "UNFILTER")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.filters = {port: [] for port in sim.ports}  # port -> its filters (net, length) in list order
        self.hits = {}  # (port, (net, length)) -> hits of that filter
        self.filtered = {port: 0 for port in sim.ports}  # packets dropped FILTERED by the port that took them

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        net = parse_net(fields["net"])
        if port is None or (name == "FILTER") == (net in self.filters[port]):
            sim.emit("FILTER_FAILED", fields["port"], net_text(*net))
            return
        if name == "FILTER":
            self.filters[port].append(net)
            self.hits[(port, net)] = 0
            sim.emit("FILTER_SET", port.name, net_text(*net))
            return
        self.filters[port].remove(net)
        del self.hits[(port, net)]
        sim.emit("FILTER_GONE", port.name, net_text(*net))

    def first_match(self, port, packet):
        return next((net for net in self.filters[port] if matches(packet.dst, *net)), None)

    def lets(self, port, packet):
        """Whether the filters of `port` let it send `packet`, without counting a hit."""
        hit = self.first_match(port, packet)
        if self.params["mode"] == "DENY":
            return hit is None
        return hit is not None or not self.filters[port]  # ALLOW

    def passes(self, port, packet):
        """Whether the filters of `port` let it send `packet`; the first filter that matches gets a hit."""
        hit = self.first_match(port, packet)
        if hit is not None:
            self.hits[(port, hit)] += 1
        return self.lets(port, packet)

    def send_instead(self, port, packet):
        """The port took `packet`. When its filters drop it, the port takes its next packet with the rules of the
        features before this one (NEXT), or begins no packet in this step (WAIT)."""
        if packet is None or self.passes(port, packet):
            return False
        sim = self.sim
        before = sim.features[:sim.features.index(self)]
        while True:
            sim.drop(packet, "FILTERED")
            self.filtered[port] += 1
            if self.params["again"] == "WAIT":
                return True
            packet = sim.next_packet(port)
            if any(f.send_instead(port, packet) for f in before) or packet is None:
                return True
            if self.passes(port, packet):
                sim.start_send(port, packet)
                return True

    def port_fields(self, port):
        return [self.filtered[port]]

    def report(self):
        return [f"FILTER {port.name} {net_text(*net)} {self.hits[(port, net)]}"
                for port in self.sim.ports for net in self.filters[port]]
