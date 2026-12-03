"""Device queues: the queue of a device holds at most `depth` requests; a request that finds it full waits in the
overflow list of the device, and moves into the queue when a request leaves it."""

from ..feature import Feature
from .devices import COUNT

IOFULL = "IOFULL"


class Ioqueue(Feature):
    NAME = "ioqueue"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.overflow = {d: [] for d in range(1, COUNT + 1)}  # the requests outside the queue, in list order
        self.overflows = {d: 0 for d in range(1, COUNT + 1)}  # requests that joined the overflow list

    def device_full(self, proc, d, request):
        if len(self.sim.feature("devices").queue[d]) < self.params["depth"]:
            return False
        self.sim.block(proc, IOFULL)
        self.overflow[d].append(request)
        self.overflows[d] += 1
        return True

    def on_dequeue(self, d):
        if self.overflow[d]:
            request = self.overflow[d].pop(0)
            self.sim.feature("devices").queue[d].append(request)
            self.sim.emit("IO_QUEUE", request.proc.name, d)

    def on_terminate(self, proc):
        for d in self.overflow:
            self.overflow[d] = [r for r in self.overflow[d] if r.proc is not proc]

    def report(self):
        return [f"OVERFLOW {d} {n}" for d, n in self.overflows.items()]
