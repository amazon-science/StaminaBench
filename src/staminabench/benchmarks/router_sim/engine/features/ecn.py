"""Congestion marks: a PACKET key `ecn`; an ECN-capable packet is marked when it enters a queue, or when a port
begins to send it, while the queue holds at least `mark` bytes (by a parameter); red may mark it instead of dropping
it."""

from ..core_names import packet_name
from ..feature import Feature


class Ecn(Feature):
    NAME = "ecn"
    PACKET_KEYS = ("ecn",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.marked = {}  # ECN-capable packet -> whether it is marked
        self.before = {}  # ENTER: ECN-capable packet that is entering a queue -> the bytes of the queue right before
        self.counts = {}  # port -> MARKED events of packets whose out port it was at that moment

    def capable(self, packet):
        return packet in self.marked

    def mark(self, packet):
        """Mark the ECN-capable `packet`, unless it is marked already."""
        if not self.marked[packet]:
            self.marked[packet] = True
            self.counts[packet.out] = self.counts.get(packet.out, 0) + 1
            self.sim.emit("MARKED", packet_name(packet))

    def on_packet(self, packet, fields):
        if int(fields.get("ecn", "0")) >= 1:
            self.marked[packet] = False

    def before_queue(self, packet, port):
        if self.params["when"] == "ENTER" and self.capable(packet):
            self.before[packet] = self.sim.queue_bytes(port)

    def on_queue(self, packet):
        # The bytes right before it entered: a packet that a rule before this one put back in the queue since then,
        # such as a packet that the entering one preempted, does not count.
        if (self.params["when"] == "ENTER" and self.capable(packet)
                and self.before.pop(packet) >= self.params["mark"]):
            self.mark(packet)

    def on_send(self, port, packet):
        if self.params["when"] == "SEND" and self.capable(packet) and self.sim.queue_bytes(port) >= self.params["mark"]:
            self.mark(packet)

    def packet_fields(self, packet):
        if not self.capable(packet):
            return ["-"]
        return [1 if self.marked[packet] else 0]

    def port_fields(self, port):
        return [self.counts.get(port, 0)]
