"""Queue time: at the end of the completion step, a queued job that entered its queue `limit` or more ticks ago is
overdue: it is scrapped, or expedited (to the head of its queue, with the most urgent priority until it next leaves a
machine)."""

from ..core_names import MAX_PRIO, MIN_PRIO, QUEUED, SCRAPPED
from ..feature import Feature


class Qtime(Feature):
    NAME = "qtime"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.entered = {}  # job -> tick of its last QUEUE event
        self.checked = set()  # queued jobs that were overdue since they last entered their queue
        self.expedited = set()  # jobs that were overdue and have not left a machine since
        self.overdue = {}  # job -> its QTIME events

    def on_queue(self, job, station, how):
        self.entered[job] = self.sim.t
        self.checked.discard(job)

    def is_overdue(self, job, station):
        return (job.state == QUEUED and job.station == station and job not in self.checked
                and self.sim.t - self.entered[job] >= self.params["limit"])

    def on_step(self, step):
        if step != "COMPLETION":
            return
        for station in self.sim.stations:
            queue = self.sim.queues[station]
            due = []
            for job in list(queue):
                # A job that a clean-up earlier in this check terminated, or moved, is no longer overdue here.
                if not self.is_overdue(job, station):
                    continue
                due.append(job)
                self.sim.emit("QTIME", job.name, station)
                self.overdue[job] = self.overdue.get(job, 0) + 1
                if self.params["mode"] == "SCRAP":
                    self.sim.terminate(job, SCRAPPED)
                else:
                    self.checked.add(job)
                    self.expedited.add(job)
            if self.params["mode"] == "EXPEDITE":
                queue[:] = due + [j for j in queue if j not in due]

    def priority(self, job, value):
        if job in self.expedited:
            return MAX_PRIO if self.sim.spec["urgent"] == "HIGH" else MIN_PRIO
        return value

    def on_leave_machine(self, job, machine, how):
        self.expedited.discard(job)

    def on_terminate(self, job):
        self.checked.discard(job)
        self.expedited.discard(job)

    def job_fields(self, job):
        return (self.overdue.get(job, 0),)
