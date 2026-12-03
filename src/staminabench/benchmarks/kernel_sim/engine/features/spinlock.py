"""Spin locks: O acquires a spin lock, spinning on its CPU while another process holds it, and Z releases it. A
spinner that has spun `spin` ticks blocks in the wait queue of the lock, which a release serves before any spinner."""

from ..feature import Feature

COUNT = 2


class Spinlock(Feature):
    NAME = "spinlock"
    INSTRUCTIONS = ("O", "Z")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.holder = {s: None for s in range(1, COUNT + 1)}
        self.waiters = {s: [] for s in range(1, COUNT + 1)}  # blocked processes, in queue order
        self.spinning = {}  # spinner -> the spin lock it spins on
        self.count = {}  # spinner -> its spin count
        self.spun = {}  # proc -> the ticks it spun in all

    def instruction(self, proc, op, arg):
        if op == "O":
            if self.holder[arg] is None:
                self.take(proc, arg)
            else:
                self.sim.emit("SPIN", proc.name, arg)
                self.spinning[proc] = arg
                self.count[proc] = 0
            return False
        if self.holder[arg] is proc:
            self.release(proc, arg)
        return False

    def take(self, proc, s):
        self.holder[s] = proc
        self.sim.emit("SPIN_LOCK", proc.name, s)

    def release(self, proc, s):
        self.sim.emit("SPIN_UNLOCK", proc.name, s)
        self.holder[s] = None
        if self.waiters[s]:
            nxt = self.waiters[s].pop(0)
            self.take(nxt, s)
            self.sim.wake(nxt)

    def stalls(self, proc, cpu):
        return proc in self.spinning

    def ran(self, proc, cpu):
        if proc in self.spinning:
            self.count[proc] += 1
            self.spun[proc] = self.spun.get(proc, 0) + 1

    def on_dispatch(self, proc, cpu):
        if proc in self.spinning and self.params["count"] == "ROW":
            self.count[proc] = 0

    def before_expiry(self, proc):
        s = self.spinning.get(proc)
        if s is None:
            return False
        if self.holder[s] is None:
            del self.spinning[proc]
            self.take(proc, s)
            return False
        if self.count[proc] >= self.params["spin"]:
            del self.spinning[proc]
            self.sim.block(proc, "SPIN")
            self.waiters[s].append(proc)
            return True
        return False

    def on_terminate(self, proc):
        self.spinning.pop(proc, None)
        for waiters in self.waiters.values():
            if proc in waiters:
                waiters.remove(proc)
        for s in [s for s, holder in self.holder.items() if holder is proc]:
            self.release(proc, s)

    def proc_fields(self, proc):
        return (self.spun.get(proc, 0),)

    def report(self):
        lines = []
        for s, holder in self.holder.items():
            spinners = sum(1 for lock in self.spinning.values() if lock == s)
            lines.append(f"SPINLOCK {s} {'-' if holder is None else holder.name} {spinners} {len(self.waiters[s])}")
        return lines
