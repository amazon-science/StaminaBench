"""Timeline: a report line per machine with the runs of the jobs that it processed (or, by `stopped` HOLD, held) in
the run steps, and optionally the gaps between them. By `cut` STARTS, a START of the job on the machine begins a new
run."""

from ..feature import Feature


class Timeline(Feature):
    NAME = "timeline"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.runs = {m: [] for m in sim.machines}  # machine -> [[job or None, first tick, last tick]], in tick order
        self.processed = set()  # the machines that processed their job in this run step
        self.started = set()  # (machine, job) of the START events of this tick

    def on_start(self, job, machine):
        self.started.add((machine, job))

    def ran(self, job, machine):
        self.processed.add(machine)

    def on_step(self, step):
        if step != "RUN":
            return
        t = self.sim.t
        for machine in self.sim.machines:
            had = machine.job is not None and (machine in self.processed or self.params["stopped"] == "HOLD")
            job = machine.job if had else None
            runs = self.runs[machine]
            cut = job is not None and self.params["cut"] == "STARTS" and (machine, job) in self.started
            if runs and runs[-1][0] is job and runs[-1][2] == t - 1 and not cut:
                runs[-1][2] = t
            else:
                runs.append([job, t, t])
        self.processed.clear()
        self.started.clear()

    def report(self):
        lines = []
        for machine in self.sim.machines:
            runs = [r for r in self.runs[machine] if r[0] is not None or self.params["gaps"] == "SHOW"]
            items = [f"{'-' if job is None else job.name}:{first}-{last}" for job, first, last in runs]
            lines.append(" ".join(["TIMELINE", machine.name] + items))
        return lines
