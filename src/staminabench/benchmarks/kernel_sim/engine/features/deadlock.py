"""Deadlock detection: every so many ticks, at the start of the tick, cycles of processes that wait for mutexes held
by each other are broken by killing a victim of each, one cycle after another."""

from ..core_names import KILLED
from ..feature import Feature


class Deadlock(Feature):
    NAME = "deadlock"

    def on_step(self, step):
        if step != "START" or self.sim.t % self.params["period"] != 0:
            return
        mutex = self.sim.feature("mutex")
        while True:
            cycle = self.first_cycle(mutex)
            if cycle is None:
                return
            victim = self.victim(cycle)
            self.sim.emit("DEADLOCK", victim.name)
            self.sim.terminate(victim, KILLED)

    def holder_awaited(self, mutex, proc):
        """The holder of the mutex that `proc` waits for, or None when it waits for no mutex."""
        m = mutex.waiting_for(proc)
        return None if m is None else mutex.holder[m]

    def first_cycle(self, mutex):
        """The cycle that holds the earliest-created process of any cycle, or None."""
        for proc in self.sim.procs:
            chain = [proc]
            nxt = self.holder_awaited(mutex, proc)
            while nxt is not None and nxt not in chain:
                chain.append(nxt)
                nxt = self.holder_awaited(mutex, nxt)
            if nxt is proc:
                return chain
        return None

    def victim(self, cycle):
        if self.params["victim"] == "NEWEST":
            return max(cycle, key=lambda p: p.order)
        return min(cycle, key=lambda p: (self.sim.rank(p), -p.order))
