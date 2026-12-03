"""Operation-count rules: the dispatching rules FOPNR (fewest operations remaining first) and MOPNR (most)."""

from ..core_names import STATION_LETTERS
from ..feature import Feature


def operations_remaining(job):
    """The operation steps of the route of the queued `job` from the step of its operation on, that one included."""
    return sum(1 for op, _ in job.route[job.pc:] if op in STATION_LETTERS)


class Opsrules(Feature):
    NAME = "opsrules"
    RULES = ("FOPNR", "MOPNR")

    def order(self, queue, station):
        sign = 1 if self.sim.spec["rule"] == "FOPNR" else -1
        return self.sim.ranked(queue, lambda j: sign * operations_remaining(j))
