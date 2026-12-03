"""Load-dependent time slices: at every check, the load slice max(min, target // n), with n the number of processes that
are ready or running, replaces the length of the time slice or caps it."""

from ..feature import Feature


class Dynslice(Feature):
    NAME = "dynslice"

    def load(self, proc):
        """The process itself and the other processes that are READY or RUNNING at this moment."""
        others = [p for p in self.sim.ready + self.sim.running if p is not None and p is not proc]
        return 1 + len(others)

    def slice_adjust(self, proc, slice_):
        length = max(self.params["min"], self.params["target"] // self.load(proc))
        return length if self.params["mode"] == "REPLACE" else min(slice_, length)
