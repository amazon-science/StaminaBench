"""Statistics: the response and turnaround of every process in its PROC line, and a line of averages."""

from ..feature import Feature


def average(values, rounding):
    if not values:
        return "-"
    x, n = sum(values), len(values)
    if rounding == "FLOOR":
        return x // n
    if rounding == "CEIL":
        return -(-x // n)
    return (2 * x + n) // (2 * n)


class Stats(Feature):
    NAME = "stats"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.first = {}  # proc -> tick of its first dispatch

    def on_dispatch(self, proc, cpu):
        self.first.setdefault(proc, self.sim.t)

    def response(self, proc):
        return self.first[proc] - proc.created if proc in self.first else None

    def turnaround(self, proc):
        return None if proc.finish is None else proc.finish - proc.created

    def proc_fields(self, proc):
        return tuple("-" if v is None else v for v in (self.response(proc), self.turnaround(proc)))

    def report(self):
        rounding = self.params["rounding"]
        responses = [v for v in map(self.response, self.sim.procs) if v is not None]
        turnarounds = [v for v in map(self.turnaround, self.sim.procs) if v is not None]
        return [f"STATS {average(responses, rounding)} {average(turnarounds, rounding)}"]
