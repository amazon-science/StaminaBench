"""Flow times: a JOB field with the flow time of every terminated job (finish tick minus creation tick), and a line
with the averages of the flow, work and queue times of the jobs that finished their routes, with a rounding."""

from ..core_names import DONE
from ..feature import Feature


def average(total, n, rounding):
    if rounding == "FLOOR":
        return total // n
    if rounding == "CEIL":
        return -(-total // n)
    return (2 * total + n) // (2 * n)  # NEAREST, a half rounds up


class Flowstats(Feature):
    NAME = "flowstats"

    def flow(self, job):
        return None if job.finish is None else job.finish - job.created

    def job_fields(self, job):
        flow = self.flow(job)
        return ("-" if flow is None else flow,)

    def report(self):
        done = [j for j in self.sim.jobs if j.state == DONE]
        if not done:
            return ["FLOW 0 - - -"]
        n, rounding = len(done), self.params["rounding"]
        values = [average(sum(f(j) for j in done), n, rounding)
                  for f in (self.flow, lambda j: j.work, lambda j: j.queue_time)]
        return [" ".join(str(x) for x in ["FLOW", n] + values)]
