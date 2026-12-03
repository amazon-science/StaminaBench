"""Station statistics: a report line per station with its starts (START events or different jobs), its queue time
(the jobs in its queue, summed over the run steps) and its longest queue (at any moment or in a run step)."""

from ..feature import Feature


class Stationstats(Feature):
    NAME = "stationstats"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.starts = {s: 0 for s in sim.stations}  # START events
        self.started = {s: set() for s in sim.stations}  # the jobs that started there
        self.waited = {s: 0 for s in sim.stations}
        self.longest = {s: 0 for s in sim.stations}

    def on_start(self, job, machine):
        self.starts[machine.station] += 1
        self.started[machine.station].add(job)

    def on_queue(self, job, station, how):
        if self.params["longest"] == "ANY":
            self.longest[station] = max(self.longest[station], len(self.sim.queues[station]))

    def on_step(self, step):
        if step != "RUN":
            return
        for station, queue in self.sim.queues.items():
            self.waited[station] += len(queue)
            if self.params["longest"] == "RUN":
                self.longest[station] = max(self.longest[station], len(queue))

    def report(self):
        lines = []
        for s in self.sim.stations:
            starts = self.starts[s] if self.params["starts"] == "EVENTS" else len(self.started[s])
            lines.append(f"STATION {s} {starts} {self.waited[s]} {self.longest[s]}")
        return lines
