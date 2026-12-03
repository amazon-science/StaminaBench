"""Alternates: every station has an alternate station. A job that moves to a station whose queue holds more jobs than
the queue of its alternate moves to the alternate instead: its operation becomes an operation at the alternate, with
1 more tick when `extra` is on."""

from ..feature import Feature


class Alternates(Feature):
    NAME = "alternates"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.alternate = dict(zip(sim.stations, params["alt"]))  # station -> its alternate
        self.moved = {}  # job -> the route index of the operation that it moved to an alternate for

    def before_move(self, job, how):
        self.moved.pop(job, None)
        station, ticks = job.operation()
        alternate = self.alternate[station]
        if len(self.sim.queues[station]) <= len(self.sim.queues[alternate]):
            return
        job.route = job.route[:job.pc] + [(alternate, ticks)] + job.route[job.pc + 1:]
        self.moved[job] = job.pc
        self.sim.emit("ALTERNATE", job.name, alternate)

    def operation_ticks(self, job, ticks):
        if self.params["extra"] and self.moved.get(job) == job.pc:
            return ticks + 1
        return ticks
