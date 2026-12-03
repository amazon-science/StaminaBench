"""Port rates: a RATE command sets the rate of one port, which the packets that it begins later use; a busy port keeps
its remaining ticks (KEEP) or gets new ones from the bytes that it has still to send (REDO)."""

from ..core_names import BUSY
from ..feature import Feature


def ceil_ticks(size, rate):
    return max(1, -(-size // rate))


class Rates(Feature):
    NAME = "rates"
    COMMANDS = ("RATE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.rate = {}  # port -> the rate that a RATE command gave it
        self.sent = {}  # busy port -> the bytes of its packet sent since its SEND event
        self.before = {}  # during the transmission step: busy port -> (its packet, its remaining ticks) before it

    def rate_of(self, port):
        return self.rate.get(port, self.sim.spec["rate"])

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        if port is None:
            sim.emit("RATE_FAILED", fields["port"])
            return
        self.rate[port] = int(fields["bytes"])
        sim.emit("RATE_SET", port.name, self.rate[port])
        if self.params["busy"] == "REDO" and port.state == BUSY:
            port.left = ceil_ticks(max(1, port.packet.size - self.sent[port]), self.rate[port])

    def send_ticks(self, port, packet, ticks):
        return ceil_ticks(packet.size, self.rate[port]) if port in self.rate else ticks

    def on_send(self, port, packet):
        self.sent[port] = 0

    def before_step(self, step):
        if step == "TRANSMISSION":
            self.before = {port: (port.packet, port.left) for port in self.sim.ports if port.state == BUSY}

    def on_step(self, step):
        if step == "TRANSMISSION":
            for port, (packet, left) in self.before.items():
                if port.packet is packet and port.left == left - 1:
                    self.sent[port] += self.rate_of(port)

    def port_fields(self, port):
        return [self.rate_of(port)]
