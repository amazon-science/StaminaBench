"""Shaping: each port has a send credit in bytes that grows at the start of every sending step; a port begins to send
a packet only when its credit covers the packet's size, and a port whose packet does not fit sends nothing (HOLD) or
sends the first packet that fits (SKIP)."""

from ..feature import Feature


class Shaper(Feature):
    NAME = "shaper"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.credit = {port: params["burst"] for port in sim.ports}
        self.held = {port: 0 for port in sim.ports}  # sending steps in which the credit kept the port from sending

    def before_step(self, step):
        if step == "SENDING":
            for port in self.sim.ports:
                self.credit[port] = min(self.params["burst"], self.credit[port] + self.params["fill"])

    def can_send(self, port, packet):
        return self.params["skip"] == "HOLD" or packet.size <= self.credit[port]

    def send_instead(self, port, packet):
        if self.params["skip"] == "HOLD":
            held = packet is not None and packet.size > self.credit[port]
        else:  # SKIP: held when the other rules let it send a packet but none fits
            others = [f for f in self.sim.features if f is not self]
            held = packet is None and any(all(f.can_send(port, p) for f in others) for p in port.queue)
        if held:
            self.held[port] += 1
        return held

    def on_send(self, port, packet):
        self.credit[port] -= packet.size

    def port_fields(self, port):
        return [self.credit[port], self.held[port]]
