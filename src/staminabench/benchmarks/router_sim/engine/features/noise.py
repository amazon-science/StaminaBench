"""Noisy links: a NOISE command makes the link of a port noisy for some ticks; a packet that the port finishes
sending in the transmission step of a noisy tick is lost, then queued again or dropped by a parameter."""

from ..core_names import packet_name
from ..feature import Feature


class Noise(Feature):
    NAME = "noise"
    COMMANDS = ("NOISE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.until = {}  # port -> the last tick whose transmission step is noisy
        self.resent = {}  # packet -> the times it was queued again after a loss
        self.lost = {}  # port -> the packets it lost

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        if port is None:
            sim.emit("NOISE_FAILED", fields["port"])
            return
        self.until[port] = max(self.until.get(port, -1), sim.t + int(fields["ticks"]))
        sim.emit("NOISY", port.name, self.until[port])

    def transmit_instead(self, port):
        sim = self.sim
        if self.until.get(port, -1) < sim.t or port.left > 1:
            return False
        packet = port.packet
        port.left = 0
        self.lost[port] = self.lost.get(port, 0) + 1
        sim.emit("LOST", port.name, packet_name(packet))
        if self.params["retry"] == "DROP" or self.resent.get(packet, 0) >= self.params["tries"]:
            sim.drop(packet, "ERROR")
            return True
        self.resent[packet] = self.resent.get(packet, 0) + 1
        if self.params["place"] == "LAST":
            packet.seq = sim.queued
            sim.queued += 1
        sim.requeue(port)
        return True

    def port_fields(self, port):
        return [self.lost.get(port, 0)]
