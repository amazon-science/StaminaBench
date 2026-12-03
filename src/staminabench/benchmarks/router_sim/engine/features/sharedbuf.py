"""Shared buffer: a pool of bytes that all queues share. The bytes of a queue beyond the buffer are pool bytes, and the
room of a queue grows by the pool bytes that it may still take."""

from ..feature import Feature


class Sharedbuf(Feature):
    NAME = "sharedbuf"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.peak = 0  # the largest used pool bytes at the start of a tally step

    def pool_bytes(self, port):
        return max(0, self.sim.queue_bytes(port) - self.sim.spec["buffer"])

    def used(self):
        return sum(self.pool_bytes(port) for port in self.sim.ports)

    def room(self, port, packet, room):
        if self.params["low"] == "OWN" and packet.prio == 3:
            return max(0, room)
        free = self.params["pool"] - self.used()
        if self.params["share"] == "HALF":
            free = free // 2
        return max(0, room) + max(0, min(free, self.params["cap"] - self.pool_bytes(port)))

    def before_step(self, step):
        if step == "TALLY":
            self.peak = max(self.peak, self.used())

    def report(self):
        return [f"POOL {self.used()} {self.peak}"]
