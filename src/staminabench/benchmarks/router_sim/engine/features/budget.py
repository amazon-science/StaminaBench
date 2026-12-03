"""Port budgets: a port may send at most `budget` bytes in each window of `window` ticks; the bytes count at SEND or
at SENT. A port whose first packet does not fit its budget begins no packet (WAIT), or it sends the first packet that
fits (SKIP)."""

from ..feature import Feature


class Budget(Feature):
    NAME = "budget"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.used = {port: 0 for port in sim.ports}  # bytes counted in the current window
        self.held = {port: 0 for port in sim.ports}
        self.sending = False  # whether the sending step is running

    def within(self, port, size):
        return self.used[port] + size <= self.params["budget"]

    def before_step(self, step):
        if step == "TRANSMISSION" and self.sim.t % self.params["window"] == 0:
            for port in self.sim.ports:
                self.used[port] = 0
        if step == "SENDING":
            self.sending = True

    def on_step(self, step):
        if step == "SENDING":
            self.sending = False

    def can_send(self, port, packet):
        # Under WAIT the sending step holds the port on its first packet (send_instead); a packet that cuts through
        # in the forwarding step must fit.
        return (self.params["over"] == "WAIT" and self.sending) or self.within(port, packet.size)

    def send_instead(self, port, packet):
        if self.params["over"] == "WAIT":
            held = packet is not None and not self.within(port, packet.size)
        else:
            others = [f for f in self.sim.features if f is not self]
            held = packet is None and any(all(f.can_send(port, p) for f in others) for p in port.queue)
        if held:
            self.held[port] += 1
        return held

    def on_send(self, port, packet):
        if self.params["count"] == "SEND":
            self.used[port] += packet.size

    def on_sent(self, port, packet):
        if self.params["count"] == "SENT":
            self.used[port] += packet.size

    def port_fields(self, port):
        return [self.used[port], self.held[port]]
