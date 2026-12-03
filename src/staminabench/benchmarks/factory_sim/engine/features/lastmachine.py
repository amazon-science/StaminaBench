"""Last machine: a job that comes back to a station starts on the machine of its last START there, when that machine
is idle, or, with `wait`, only on that machine."""

from ..feature import Feature


class Lastmachine(Feature):
    NAME = "lastmachine"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.last = {}  # (job, station) -> the machine of the job's last START at the station

    def on_start(self, job, machine):
        self.last[(job, machine.station)] = machine

    def can_start(self, job, machine):
        if not self.params["wait"]:
            return True
        last = self.last.get((job, machine.station))
        return last is None or last is machine

    def pick_machine(self, job, machines):
        last = self.last.get((job, job.station))
        return last if last in machines else None
