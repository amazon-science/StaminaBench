"""Transport: a move to another station by a job that has started an operation needs a vehicle, which carries it for
`ticks` ticks (a MOVE wait) instead of the core's transfer. A job that finds no free vehicle waits for one in the
vehicle queue (FIFO). A vehicle is free again right after the wakeups step of the tick at which its ride ends, or,
with `back`, `ticks` ticks later; the free vehicles then go to the jobs of the vehicle queue."""

from ..feature import Feature


class Transport(Feature):
    NAME = "transport"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.rides = {v: 0 for v in range(1, params["vehicles"] + 1)}  # vehicle -> its LOAD events
        self.busy_until = {}  # vehicle -> the tick right after whose wakeups step it is free again
        self.queue = []  # the jobs that wait for a vehicle, in FIFO order

    def free(self):
        return [v for v in self.rides if v not in self.busy_until]

    def hold_move(self, job, station, how):
        if job.at is None or station == job.at:
            return False
        job.moving = True  # from now on it moves to the station, until it enters its queue
        free = self.free()
        if free:
            self.load(job, free[0])
        else:
            self.queue.append(job)
            self.sim.wait(job, "VEHICLE")
        return True

    def load(self, job, vehicle):
        ticks = self.params["ticks"]
        self.sim.emit("LOAD", job.name, vehicle)
        self.rides[vehicle] += 1
        self.busy_until[vehicle] = self.sim.t + (2 * ticks if self.params["back"] else ticks)
        self.sim.wait_until(job, "MOVE", self.sim.t + ticks)

    def on_step(self, step):
        if step != "WAKE":
            return
        for vehicle in [v for v, t in self.busy_until.items() if t == self.sim.t]:
            del self.busy_until[vehicle]
        while self.queue and self.free():
            self.load(self.queue.pop(0), self.free()[0])

    def on_terminate(self, job):
        if job in self.queue:
            self.queue.remove(job)

    def report(self):
        return [f"VEHICLE {v} {n}" for v, n in self.rides.items()]
