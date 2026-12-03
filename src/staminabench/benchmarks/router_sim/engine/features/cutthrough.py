"""Cut-through: a packet that enters the queue of an idle port with no other queued packet in the forwarding step
begins to be sent at once, when it is small enough (and, by a parameter, urgent), with `extra` more ticks."""

from ..core_names import IDLE
from ..feature import Feature


class Cutthrough(Feature):
    NAME = "cutthrough"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.forwarding = False  # whether the forwarding step is running
        self.cutting = None  # the packet that is cutting through, while its port begins to send it
        self.cut = {}  # port -> packets that cut through at it

    def before_step(self, step):
        if step == "FORWARDING":
            self.forwarding = True

    def on_step(self, step):
        if step == "FORWARDING":
            self.forwarding = False

    def cuts(self, port, packet):
        sim = self.sim
        shaper = sim.feature("shaper")  # under HOLD its can_send lets every packet through: the credit must cover it
        return (self.forwarding and port.state == IDLE and port.queue == [packet]
                and packet.size <= self.params["size"] and (self.params["prios"] == "ALL" or packet.prio == 1)
                and all(f.sends(port) for f in sim.features) and all(f.can_send(port, packet) for f in sim.features)
                and (shaper is None or packet.size <= shaper.credit[port]))

    def on_queue(self, packet):
        port = packet.out
        if not self.cuts(port, packet):
            return
        self.cut[port] = self.cut.get(port, 0) + 1
        self.cutting = packet
        self.sim.start_send(port, packet)
        self.cutting = None

    def send_ticks(self, port, packet, ticks):
        return ticks + self.params["extra"] if packet is self.cutting else ticks

    def port_fields(self, port):
        return [self.cut.get(port, 0)]
