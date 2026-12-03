"""CPU timeline: report lines that give, per CPU, the runs of the processes it ran, tick by tick."""

from ..feature import Feature


class Timeline(Feature):
    NAME = "timeline"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.ran_at = [{} for _ in range(sim.ncpus)]  # cpu -> {tick: name of the process it ran}

    def ran(self, proc, cpu):
        self.ran_at[cpu][self.sim.t] = proc.name

    def runs(self, cpu):
        """[name or None, first tick, last tick] of the runs of `cpu`, in tick order."""
        runs = []
        for t in range(self.sim.t):
            name = self.ran_at[cpu].get(t)
            if runs and runs[-1][0] == name:
                runs[-1][2] = t
            else:
                runs.append([name, t, t])
        return runs

    def written(self, name, first, last):
        size = f"{first}-{last}" if self.params["form"] == "SPAN" else str(last - first + 1)
        return f"{'-' if name is None else name}:{size}"

    def report(self):
        lines = []
        for cpu in range(self.sim.ncpus):
            runs = [self.written(*run) for run in self.runs(cpu) if run[0] is not None or self.params["gaps"] == "SHOW"]
            lines.append(" ".join([f"TIMELINE {cpu}"] + runs))
        return lines
