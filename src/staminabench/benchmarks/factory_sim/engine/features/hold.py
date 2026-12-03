"""Holding: the commands HOLD and FREE. A held job never starts an operation, never enters a queue, does not wake
and does not go on with its route: it enters the state HELD instead, until it is freed. By parameters, a queued job
that is held leaves its queue or stays in it, and a job on a machine that is held leaves it at once or ends its
operation first."""

from ..core_names import BUSY, QUEUED, TERMINATED
from ..feature import Feature

HELD = "HELD"


class Hold(Feature):
    NAME = "hold"
    COMMANDS = ("HOLD", "FREE")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.held = set()
        # A job in the state HELD -> the station whose queue it enters when it is freed, or None when it then goes
        # on with its route.
        self.parked = {}

    def command(self, name, fields):
        job = self.sim.by_name.get(fields["name"])
        if name == "HOLD":
            self.hold(job, fields["name"])
        else:
            self.free(job, fields["name"])

    def hold(self, job, name):
        if job is None or job.state in TERMINATED or job in self.held:
            self.sim.emit("HOLD_FAILED", name)
            return
        self.sim.emit("HELD", job.name)
        self.held.add(job)
        if job.state == QUEUED and self.params["queued"] == "LEAVE":
            self.sim.queues[job.station].remove(job)
            self.park(job, job.station)
        elif job.state == BUSY and self.params["busy"] == "LEAVE":  # it leaves its machine as a preempted job does
            station = job.machine.station
            self.sim.leave_machine(job, "HOLD")
            if job.state in TERMINATED:
                return
            if not self.sim.spec["resume"]:
                job.left = self.sim.operation_ticks(job)
            self.park(job, station)

    def free(self, job, name):
        if job not in self.held:
            self.sim.emit("FREE_FAILED", name)
            return
        self.sim.emit("FREED", job.name)
        self.held.remove(job)
        if job not in self.parked:
            return
        station = self.parked.pop(job)
        if station is None:
            self.sim.proceed(job)
        else:
            self.sim.enter_queue(job, station, "FREE", head=self.params["free_to"] == "HEAD")

    def park(self, job, station):
        job.state = HELD
        self.parked[job] = station

    def wake_instead(self, job):
        if job not in self.held:
            return False
        station = None
        if job.moving:  # it enters the queue of the station it moved to when it is freed
            job.moving = False
            station = job.operation()[0]
        self.park(job, station)
        return True

    def hold_proceed(self, job):
        if job not in self.held or job.pc == len(job.route):  # a held job finishes its route as usual
            return False
        self.park(job, None)
        return True

    def hold_entry(self, job, station, how):
        if job not in self.held:
            return False
        self.park(job, station)
        return True

    def can_start(self, job, machine):
        return job not in self.held

    def left_out(self, job):
        """Held jobs in a queue (queued STAY) are left out of the rule order: they come last and can start nowhere,
        so that they neither start nor preempt."""
        return job in self.held

    def on_terminate(self, job):
        self.held.discard(job)
        self.parked.pop(job, None)
