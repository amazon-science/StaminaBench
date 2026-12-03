"""Local delivery: ADDR commands give the router addresses of its own; a packet that the forwarding step takes and
whose destination is one of them is delivered before its route is looked up, and by a parameter the router answers
it with an echo."""

from ..core_names import DELIVERED, address_text, packet_name, parse_address
from ..feature import Feature


class Local(Feature):
    NAME = "local"
    COMMANDS = ("ADDR",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.addresses = set()
        self.commanded = set()  # packets that a PACKET command created: only they get echoes
        self.delivered = 0
        self.echoes = 0

    def command(self, name, fields):
        address = parse_address(fields["addr"])
        if address in self.addresses:
            self.sim.emit("ADDR_FAILED", address_text(address))
            return
        self.addresses.add(address)
        self.sim.emit("ADDR_SET", address_text(address))

    def on_packet(self, packet, fields):
        self.commanded.add(packet)

    def forward_instead(self, packet):
        if packet.dst not in self.addresses:
            return False
        sim = self.sim
        packet.state = DELIVERED
        packet.finish = sim.t
        self.delivered += 1
        sim.emit("DELIVER", packet_name(packet))
        if self.params["echo"] == "ECHO" and packet in self.commanded:
            echo = sim.new_packet(packet.port_in, packet.dst, packet.src, packet.size, 1)
            self.echoes += 1
            sim.emit("ECHO", packet_name(echo), packet_name(packet))
        return True

    def report(self):
        return [f"LOCAL {self.delivered} {self.echoes}"]
