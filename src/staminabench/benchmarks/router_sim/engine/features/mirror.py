"""Port mirroring: a MIRROR command gives a port a mirror port; by a parameter, every packet that arrives on the port,
that it begins to send or that it sends is copied, and the copy asks to enter the queue of the mirror port at once.
Copies are never copied."""

from ..core_names import packet_name
from ..feature import Feature


class Mirror(Feature):
    NAME = "mirror"
    COMMANDS = ("MIRROR",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.target = {}  # port -> its mirror port
        self.copies = set()  # the packets that are copies
        self.made = {}  # port -> copies made of its packets

    def command(self, name, fields):
        sim = self.sim
        source, target = sim.port(fields["from"]), sim.port(fields["to"])
        if source is None or target is None:
            sim.emit("MIRROR_FAILED", fields["from"], fields["to"])
        elif source is target:
            self.target.pop(source, None)
            sim.emit("MIRROR_OFF", source.name)
        else:
            self.target[source] = target
            sim.emit("MIRROR_SET", source.name, target.name)

    def copy(self, port, packet):
        target = self.target.get(port)
        if target is None or packet in self.copies:
            return
        sim = self.sim
        prio = 3 if self.params["prio"] == "LOW" else packet.prio
        copy = sim.new_packet(packet.port_in, packet.src, packet.dst, packet.size, prio)
        self.copies.add(copy)
        self.made[port] = self.made.get(port, 0) + 1
        sim.emit("COPY", packet_name(copy), packet_name(packet))
        sim.admit(copy, target)

    def on_arrive(self, packet):
        if self.params["when"] == "ARRIVE":
            self.copy(self.sim.port(packet.port_in), packet)

    def on_send(self, port, packet):
        if self.params["when"] == "SEND":
            self.copy(port, packet)

    def on_sent(self, port, packet):
        if self.params["when"] == "SENT":
            self.copy(port, packet)

    def port_fields(self, port):
        return [self.made.get(port, 0)]
