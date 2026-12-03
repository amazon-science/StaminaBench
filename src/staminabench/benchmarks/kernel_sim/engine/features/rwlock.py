"""Read-write locks: Q takes a lock shared, E exclusively, X releases it; a released lock passes on to waiting
processes by the preference of the spec."""

from ..feature import Feature

COUNT = 2
SHARED, EXCLUSIVE = "SHARED", "EXCLUSIVE"


class Rwlock(Feature):
    NAME = "rwlock"
    INSTRUCTIONS = ("Q", "E", "X")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.mode = {lock: None for lock in range(1, COUNT + 1)}  # None when free, else SHARED or EXCLUSIVE
        self.holders = {lock: [] for lock in range(1, COUNT + 1)}
        self.waiters = {lock: [] for lock in range(1, COUNT + 1)}  # (proc, SHARED or EXCLUSIVE), in queue order

    def instruction(self, proc, op, arg):
        if op == "X":
            if proc in self.holders[arg]:
                self.release(proc, arg)
            return False
        kind = SHARED if op == "Q" else EXCLUSIVE
        if self.can_take(arg, kind):
            self.take(proc, arg, kind)
            return False
        self.sim.block(proc, "READ" if kind == SHARED else "WRITE")
        self.waiters[arg].append((proc, kind))
        return True

    def can_take(self, lock, kind):
        """Whether a process that reaches Q or E on `lock` takes it at once."""
        if kind == EXCLUSIVE:
            return self.mode[lock] is None
        if self.mode[lock] == EXCLUSIVE:
            return False
        prefer = self.params["prefer"]
        if prefer == "READERS":
            return True
        if prefer == "WRITERS":
            return all(k == SHARED for _, k in self.waiters[lock])
        return not self.waiters[lock]

    def take(self, proc, lock, kind):
        self.mode[lock] = kind
        self.holders[lock].append(proc)
        self.sim.emit("RLOCK" if kind == SHARED else "WLOCK", proc.name, lock)

    def takers(self, lock):
        """The waiters that take `lock` when it passes on, in queue order."""
        if self.mode[lock] == EXCLUSIVE:
            return []
        waiters = self.waiters[lock]
        free = self.mode[lock] is None
        writers = [w for w in waiters if w[1] == EXCLUSIVE]
        readers = [w for w in waiters if w[1] == SHARED]
        prefer = self.params["prefer"]
        if prefer == "READERS":
            return readers or (writers[:1] if free else [])
        if prefer == "WRITERS":
            return (writers[:1] if free else []) if writers else readers
        if not waiters:
            return []
        if waiters[0][1] == EXCLUSIVE:
            return waiters[:1] if free else []
        run = []
        for w in waiters:
            if w[1] == EXCLUSIVE:
                break
            run.append(w)
        return run

    def pass_on(self, lock):
        takers = self.takers(lock)
        for w in takers:
            self.waiters[lock].remove(w)
            self.take(w[0], lock, w[1])
        for proc, _ in takers:
            self.sim.wake(proc)

    def release(self, proc, lock):
        self.sim.emit("RWUNLOCK", proc.name, lock)
        self.holders[lock].remove(proc)
        if not self.holders[lock]:
            self.mode[lock] = None
        self.pass_on(lock)

    def on_terminate(self, proc):
        for lock, waiters in self.waiters.items():
            for w in waiters:
                if w[0] is proc:
                    waiters.remove(w)
                    self.pass_on(lock)
                    break
        for lock in range(1, COUNT + 1):
            if proc in self.holders[lock]:
                self.release(proc, lock)

    def report(self):
        return [f"RWLOCK {lock} {self.mode[lock] or 'FREE'} {len(self.holders[lock])} {len(self.waiters[lock])}"
                for lock in range(1, COUNT + 1)]
