"""Swapping: when no hole is large enough for a process, blocked processes lose their blocks; a swapped-out process
gets a block again, or waits for one in the memory queue, before it enters the ready queue."""

from ..core_names import BLOCKED
from ..feature import Feature


class Swap(Feature):
    NAME = "swap"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.out = set()  # the swapped-out processes
        self.swaps = {}  # proc -> number of times it was swapped out

    def make_room(self, proc):
        memory = self.sim.feature("memory")
        candidates = [p for p in self.sim.procs if p.state == BLOCKED and p in memory.held]
        if not candidates:
            return False
        sign = -1 if self.params["pick"] == "LARGEST" else 1
        victim = min(candidates, key=lambda p: (sign * memory.held[p][1], p.order))
        del memory.held[victim]
        self.out.add(victim)
        self.swaps[victim] = self.swaps.get(victim, 0) + 1
        self.sim.emit("SWAP_OUT", victim.name)
        return True

    def hold_entry(self, proc, how):
        """A swapped-out process gets its block, by the rules of a new process, before it enters the ready queue."""
        if proc not in self.out:
            return False
        if self.sim.feature("memory").hold_arrival(proc):
            return True  # it waits in the memory queue; hold_arrival below lets it in
        self.swap_in(proc)
        return False

    def hold_arrival(self, proc):
        """A swapped-out process got its block from the memory queue: it enters the ready queue at its tail, and the
        features after this one (the process limit) do not see it."""
        if proc not in self.out:
            return False
        self.swap_in(proc)
        self.sim.enter_ready(proc, "SWAP_IN")
        return True

    def swap_in(self, proc):
        self.out.remove(proc)
        self.sim.emit("SWAP_IN", proc.name)

    def on_terminate(self, proc):
        self.out.discard(proc)

    def proc_fields(self, proc):
        return (self.swaps.get(proc, 0),)
