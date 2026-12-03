"""Shared time slices: a child that an F instruction creates takes a share of the ticks left of the time slice of its
parent, as the length of its first time slice."""

from ..feature import Feature


class Forkslice(Feature):
    NAME = "forkslice"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.share = {}  # child -> its share, until it starts its second time slice
        self.dispatched = set()  # children with a share that have been dispatched
        self.keeps = {}  # child with a share -> whether it keeps its time slice at its next dispatch

    def on_create(self, proc, parent):
        if parent is None:
            return
        length = self.sim.current_slice(parent)
        if length is None or length - parent.used <= 0:
            return
        share = -(-(length - parent.used) // self.params["divisor"])
        if self.params["pays"]:
            parent.used += share
        self.share[proc] = share

    def slice_adjust(self, proc, slice_):
        return self.share.get(proc, slice_)

    def on_enter_ready(self, proc, how):
        if proc in self.share:
            self.keeps[proc] = proc.keep

    def on_dispatch(self, proc, cpu):
        if proc not in self.share:
            return
        if proc in self.dispatched and not self.keeps[proc]:  # it started a new time slice
            del self.share[proc]
        self.dispatched.add(proc)
