"""Wait statistics: report lines `WAITS <reason> <count> <ticks>`, one per reason of the WAIT events of the log, in
alphabetical order: the number of its WAIT events (count EVENTS) or of the different jobs with one (JOBS), and the
run steps in which jobs in the state WAITING had it as the reason of their latest WAIT event, summed (ticks TOTAL)
or of its longest wait (LONGEST). A wait is one WAIT event: its run steps are those in which its job is WAITING and
that event is the job's latest WAIT event. The feature reads the WAIT events from the event log."""

from ..core_names import WAITING
from ..feature import Feature


class Waitstats(Feature):
    NAME = "waitstats"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.read = 0  # the number of event lines read so far
        self.waits = []  # [reason, job, run steps] per WAIT event, in log order
        self.latest = {}  # job -> its latest wait

    def read_log(self):
        for event in self.sim.events[self.read:]:
            parts = event.split(" ")
            if parts[1] == "WAIT":
                wait = [parts[3], self.sim.by_name[parts[2]], 0]
                self.waits.append(wait)
                self.latest[wait[1]] = wait
        self.read = len(self.sim.events)

    def on_step(self, step):
        if step != "RUN":
            return
        self.read_log()
        for job in self.sim.jobs:
            if job.state == WAITING:
                self.latest[job][2] += 1

    def report(self):
        self.read_log()  # the WAIT events of the last tick, which has no run step
        lines = []
        for reason in sorted({w[0] for w in self.waits}):
            waits = [w for w in self.waits if w[0] == reason]
            count = len(waits) if self.params["count"] == "EVENTS" else len({w[1] for w in waits})
            steps = [w[2] for w in waits]
            ticks = sum(steps) if self.params["ticks"] == "TOTAL" else max(steps)
            lines.append(f"WAITS {reason} {count} {ticks}")
        return lines
