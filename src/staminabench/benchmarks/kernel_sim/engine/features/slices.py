"""Time slices by priority: the time slice of the policy is longer or shorter by the band of the effective priority
of the process at the moment of the check."""

from ..core_names import MAX_PRIO
from ..feature import Feature


def band(sim, proc):
    """The band of the effective priority of `proc`: 0 for the three most urgent priorities, 1 for the middle three
    and 2 for the three least urgent ones."""
    return (MAX_PRIO - sim.rank(proc)) // 3


class Slices(Feature):
    NAME = "slices"

    def slice_adjust(self, proc, slice_):
        return max(1, slice_ + self.params["extra"][band(self.sim, proc)])
