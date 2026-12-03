"""Rerouting: the command REROUTE replaces the rest of the route of a job, from its next operation on; a job on a
machine leaves it at once (NOW) or keeps its operation and goes on with the new route after it (AFTER)."""

from ..core_names import BUSY, QUEUED, STATION_LETTERS, TERMINATED
from ..feature import Feature
from .buffers import BLOCKED
from .hold import HELD


def next_operation(job):
    """The index of the next operation of `job`: the first operation of its route from job.pc on, or None. While the
    job is queued, on a machine, blocked or waits for a move, job.pc is the index of its operation; while it waits
    after a W or F step, the index of the operation after that step."""
    return next((i for i in range(job.pc, len(job.route)) if job.route[i][0] in STATION_LETTERS), None)


class Reroute(Feature):
    NAME = "reroute"
    COMMANDS = ("REROUTE",)

    def command(self, name, fields):
        from ..core import parse_route  # not at import time: core imports the features
        job = self.sim.by_name.get(fields["name"])
        if job is None or job.state in TERMINATED:
            self.sim.emit("REROUTE_FAILED", fields["name"])
            return
        self.sim.emit("REROUTE", job.name)
        route = parse_route(fields["route"])
        if job.state == BUSY and self.params["mode"] == "AFTER":
            job.route = job.route[:job.pc + 1] + route
            return
        # It leaves its queue, its blocked list or its machine and goes on with the new route. A job in the state HELD
        # goes on too, so that hold parks it again until it is freed, then to go on with the new route instead of
        # entering the queue of its old operation.
        placed = job.state in (QUEUED, BLOCKED, BUSY, HELD)
        if job.state == BUSY:
            self.sim.leave_machine(job, "REROUTE")
            if job.state in TERMINATED:  # its cancel was pending: it terminates with its route as it was
                return
        elif job.state == QUEUED:
            self.sim.queues[job.station].remove(job)
            job.state = None
        elif job.state == BLOCKED:
            self.sim.feature("buffers").leave(job)
            job.state = None
        # With no operation left in its route (next_operation None), the new route comes after the whole route.
        job.route = job.route[:next_operation(job)] + route
        if placed:
            self.sim.proceed(job)
        else:
            job.moving = False  # a job that waited for a move goes on with its route when its wait ends
