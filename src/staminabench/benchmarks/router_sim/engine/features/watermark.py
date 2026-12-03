"""Queue watermarks: the bytes of the queue of a port are measured, when it holds a packet, each time a packet enters
it (ENTER) or at the end of every tally step (TALLY), by a parameter; a PEAK event for every measure above the earlier
ones, and PORT fields with the largest measure and the first or last tick (by a parameter) at which it was
measured."""

from ..feature import Feature


class Watermark(Feature):
    NAME = "watermark"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.peak = {}  # port -> (bytes, tick) of its peak

    def measure(self, port):
        if not port.queue:
            return
        size = self.sim.queue_bytes(port)
        old = self.peak.get(port)
        if old is None or size > old[0]:
            self.peak[port] = (size, self.sim.t)
            self.sim.emit("PEAK", port.name, size)
        elif size == old[0] and self.params["ties"] == "LAST":
            self.peak[port] = (size, self.sim.t)

    def on_queue(self, packet):
        if self.params["at"] == "ENTER":
            self.measure(packet.out)

    def on_step(self, step):
        if step == "TALLY" and self.params["at"] == "TALLY":
            for port in self.sim.ports:
                self.measure(port)

    def port_fields(self, port):
        return list(self.peak.get(port, ("-", "-")))
