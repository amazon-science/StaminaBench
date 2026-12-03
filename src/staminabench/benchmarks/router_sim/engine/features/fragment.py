"""Fragmentation: MTU commands set the largest packet that may enter the queue of a port in one piece. A larger packet
is split into pieces when it asks to enter the queue (by a parameter, full pieces and the rest, or even pieces), or
dropped when it has df."""

from ..core_names import packet_name
from ..feature import Feature


def piece_sizes(size, mtu, pieces):
    n = -(-size // mtu)
    if pieces == "FULL":
        return [mtu] * (n - 1) + [size - (n - 1) * mtu]
    return [size // n + (1 if k < size % n else 0) for k in range(n)]  # EVEN


class Fragment(Feature):
    NAME = "fragment"
    COMMANDS = ("MTU",)
    PACKET_KEYS = ("df",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.mtu = {}  # port -> its MTU; 0 or none: no limit
        self.df = set()  # the packets that may not be split
        self.split = {}  # port -> packets split at its queue

    def on_packet(self, packet, fields):
        if int(fields.get("df", "0")) != 0:
            self.df.add(packet)

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        if port is None:
            sim.emit("MTU_FAILED", fields["port"])
            return
        self.mtu[port] = int(fields["mtu"])
        sim.emit("MTU_SET", port.name, self.mtu[port])

    def admit_instead(self, packet, port):
        mtu = self.mtu.get(port, 0)
        if mtu == 0 or packet.size <= mtu:
            return False
        sim = self.sim
        if packet in self.df:
            sim.drop(packet, "TOOBIG")
            return True
        sizes = piece_sizes(packet.size, mtu, self.params["pieces"])
        packet.size = sizes[0]
        fragments = [sim.new_packet(packet.port_in, packet.src, packet.dst, size, packet.prio) for size in sizes[1:]]
        sim.emit("FRAGMENT", packet_name(packet), len(sizes))
        self.split[port] = self.split.get(port, 0) + 1
        for piece in [packet] + fragments:
            sim.admit(piece, port)
        return True

    def port_fields(self, port):
        return [self.mtu.get(port, 0), self.split.get(port, 0)]
