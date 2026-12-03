"""Defects: every `every`-th FINISH of a machine (count MACHINE) or of a station (STATION) is defective. Right after
its FINISH, the job writes DEFECT and repeats the operation: it gets all the ticks of the operation again and enters
the queue of the station of the machine again, at its head or tail (`queue`), without a move and without taking the
steps after the operation."""

from ..core_names import TERMINATED
from ..feature import Feature


class Defects(Feature):
    NAME = "defects"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.ended = {}  # machine or station -> its FINISH events so far
        self.defects = {}  # job -> its DEFECT events

    def before_finish(self, job, machine):
        key = machine if self.params["count"] == "MACHINE" else machine.station
        self.ended[key] = self.ended.get(key, 0) + 1
        if self.ended[key] % self.params["every"]:
            return False
        # The FINISH and the leave of the core's completion step, then the repeat instead of going on.
        self.sim.emit("FINISH", job.name, machine.name)
        self.sim.leave_machine(job, "FINISH")
        if job.state in TERMINATED:  # a pending cancel or an expiry ended it as it left the machine
            return True
        self.sim.emit("DEFECT", job.name, machine.name)
        self.defects[job] = self.defects.get(job, 0) + 1
        job.left = self.sim.operation_ticks(job)
        self.sim.enter_queue(job, machine.station, "DEFECT", head=self.params["queue"] == "HEAD")
        return True

    def job_fields(self, job):
        return (self.defects.get(job, 0),)
