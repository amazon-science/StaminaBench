"""Preemption: a packet of priority 1 that enters the queue of a port that is sending a less urgent packet stops that
sending; the stopped packet is queued again with its place in queue order, and is later sent from the start
(RESTART) or with the remaining ticks it had (RESUME)."""

from ..core_names import BUSY, packet_name
from ..feature import Feature


class Preempt(Feature):
    NAME = "preempt"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.left = {}  # RESUME: stopped packet -> the remaining ticks it had when it was stopped
        self.stops = {port: 0 for port in sim.ports}

    def on_queue(self, packet):
        port = packet.out
        lowest = 3 if self.params["lower"] == "LOWEST" else 2
        if packet.prio != 1 or port.state != BUSY or port.packet.prio < lowest:
            return
        stopped = port.packet
        if self.params["resume"] == "RESUME":
            self.left[stopped] = port.left
        self.sim.emit("PREEMPT", port.name, packet_name(stopped))
        self.sim.requeue(port)
        self.stops[port] += 1

    def on_send(self, port, packet):
        if packet in self.left:
            port.left = self.left.pop(packet)

    def port_fields(self, port):
        return [self.stops[port]]
