"""Priority inheritance: a process that holds a mutex takes the most urgent of its priority and the priorities of the
processes that wait for it, or is raised by one level per such process; they wait for it directly or through chains
of holders."""

from ..feature import Feature


class Inherit(Feature):
    NAME = "inherit"

    def waiting_for(self, proc):
        """The processes that wait for `proc`: in the wait queues of the mutexes it holds and, with chains, in those
        of the mutexes that these processes hold, and so on. Each process once, also through a cycle."""
        mutex = self.sim.feature("mutex")
        found = []
        frontier = [proc]
        while frontier:
            holder = frontier.pop()
            for m in mutex.held_by(holder):
                for waiter in mutex.waiters[m]:
                    if waiter is not proc and waiter not in found:
                        found.append(waiter)
                        if self.params["reach"] == "CHAIN":
                            frontier.append(waiter)
        return found

    def priority(self, proc, value):
        waiters = self.waiting_for(proc)
        if self.params["mode"] == "LEVELS":
            return self.sim.raised(value, len(waiters))
        for waiter in waiters:
            value = self.sim.more_urgent(value, waiter.prio)
        return value
