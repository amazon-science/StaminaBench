"""Growing time slices: a factor that doubles at every expiry, up to a maximum, and goes back to 1 (or is halved) when
the process blocks, multiplies the length of its time slice."""

from ..feature import Feature


class Slicegrow(Feature):
    NAME = "slicegrow"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.factor = {}  # proc -> its slice factor

    def on_create(self, proc, parent):
        self.factor[proc] = 1

    def slice_adjust(self, proc, slice_):
        return slice_ * self.factor[proc]

    def on_leave_cpu(self, proc, how):
        if how == "EXPIRE":
            self.factor[proc] = min(self.params["max"], 2 * self.factor[proc])

    def on_block(self, proc):
        self.factor[proc] = 1 if self.params["block"] == "RESET" else max(1, self.factor[proc] // 2)
