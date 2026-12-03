"""Null routes: a NULL command makes a route that goes to no port; a packet that takes it is dropped, with an
unreachable reply to its source by a parameter."""

from ..core_names import packet_name, parse_net
from ..feature import Feature

NULL = "null"  # the port of a null route, which names no port of the router
REPLY_SIZE = 64


class Blackhole(Feature):
    NAME = "blackhole"
    COMMANDS = ("NULL",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.commanded = set()  # the packets that PACKET commands created
        self.dropped = 0
        self.replies = 0

    def on_packet(self, packet, fields):
        self.commanded.add(packet)

    def command(self, name, fields):
        sim = self.sim
        net, length = parse_net(fields["net"])
        route = sim.route_by_net.get((net, length))
        if route is None:
            route = sim.new_route(net, length, NULL)
        else:
            route.port = NULL
        sim.emit("ROUTE_SET", route.text(), NULL)
        for f in sim.features:
            f.on_route(route, fields)

    def route_instead(self, packet, route):
        if route.port != NULL:
            return False
        sim = self.sim
        sim.drop(packet, "NULLED")
        self.dropped += 1
        if self.params["reply"] == "SEND" and packet in self.commanded:
            reply = sim.new_packet(packet.port_in, packet.dst, packet.src, REPLY_SIZE, packet.prio)
            self.replies += 1
            sim.emit("UNREACH", packet_name(reply), packet_name(packet))
        return True

    def report(self):
        return [f"BLACKHOLE {self.dropped} {self.replies}"]
