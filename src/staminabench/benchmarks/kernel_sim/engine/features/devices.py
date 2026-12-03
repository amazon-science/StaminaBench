"""Devices: the I instructions of a process with a device are requests that the device serves one at a time."""

from ..feature import Feature

COUNT = 2


class Request:
    def __init__(self, proc, ticks):
        self.proc = proc
        self.ticks = ticks  # ticks of service
        self.start = None  # tick at which the device started it


class Devices(Feature):
    NAME = "devices"
    SPAWN_KEYS = ("dev",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.device = {}  # proc -> its device
        self.serving = {d: None for d in range(1, COUNT + 1)}  # the request in service
        self.queue = {d: [] for d in range(1, COUNT + 1)}  # the waiting requests, in queue order
        self.done = {d: 0 for d in range(1, COUNT + 1)}
        self.busy_ticks = {d: 0 for d in range(1, COUNT + 1)}

    def on_spawn(self, proc, fields):
        if "dev" in fields:
            self.device[proc] = int(fields["dev"])

    def on_create(self, proc, parent):
        if parent in self.device:
            self.device[proc] = self.device[parent]

    def io(self, proc, ticks):
        d = self.device.get(proc)
        if d is None:
            return False
        request = Request(proc, ticks * self.params["factors"][d - 1])
        if self.serving[d] is not None and any(f.device_full(proc, d, request) for f in self.sim.features):
            return True
        self.sim.block(proc, "IO")
        if self.serving[d] is None:
            self.start(d, request)
        else:
            self.queue[d].append(request)
        return True

    def start(self, d, request):
        request.start = self.sim.t
        self.serving[d] = request
        self.sim.emit("IO_START", request.proc.name, d)

    def stop(self, d):
        """The device stops serving its request, which finished or whose process terminated."""
        request = self.serving[d]
        self.busy_ticks[d] += self.sim.t - request.start
        self.serving[d] = None
        return request

    def start_next(self, d):
        queue = self.queue[d]
        if not queue:
            return
        if self.params["order"] == "FIFO":
            request = queue[0]
        else:
            request = min(queue, key=lambda r: r.ticks)  # the first of the shortest ones
        queue.remove(request)
        self.start(d, request)
        self.dequeued(d)

    def dequeued(self, d):
        for f in self.sim.features:
            f.on_dequeue(d)

    def on_step(self, step):
        if step != "WAKE":
            return
        for d in self.serving:
            request = self.serving[d]
            if request is None or request.start + request.ticks != self.sim.t:
                continue
            self.stop(d)
            self.done[d] += 1
            self.sim.wake(request.proc)
            self.start_next(d)

    def on_terminate(self, proc):
        d = self.device.get(proc)
        if d is None:
            return
        if any(r.proc is proc for r in self.queue[d]):
            self.queue[d] = [r for r in self.queue[d] if r.proc is not proc]
            self.dequeued(d)
        if self.serving[d] is not None and self.serving[d].proc is proc:
            self.stop(d)
            self.start_next(d)

    def report(self):
        lines = []
        for d, request in self.serving.items():
            busy = self.busy_ticks[d] + (0 if request is None else self.sim.t - request.start)
            lines.append(f"DEVICE {d} {self.done[d]} {busy}")
        return lines
