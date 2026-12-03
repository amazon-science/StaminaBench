"""Event flags: G waits for a flag and H sets it, the command RESET clears it. A manual flag stays set and lets every
waiter go; an automatic flag lets one waiter go, or stays set until the next G."""

from ..core_names import TERMINATED
from ..feature import Feature

COUNT = 2


class Events(Feature):
    NAME = "events"
    INSTRUCTIONS = ("G", "H")
    COMMANDS = ("RESET",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.set = {e: False for e in range(1, COUNT + 1)}
        self.waiting = {e: [] for e in range(1, COUNT + 1)}  # in the order in which they began to wait

    def manual(self, e):
        return self.params["modes"][e - 1] == "MANUAL"

    def instruction(self, proc, op, arg):
        if op == "G":
            if not self.set[arg]:
                self.sim.block(proc, "FLAG")
                self.waiting[arg].append(proc)
                return True
            if not self.manual(arg):
                self.set[arg] = False
            return False
        self.sim.emit("FLAG_SET", proc.name, arg)
        if self.manual(arg):
            self.set[arg] = True
            released, self.waiting[arg] = self.waiting[arg], []
            for waiter in released:
                if waiter.state not in TERMINATED:  # the clean-up of an earlier waiter's termination killed it
                    self.sim.wake(waiter)
        elif self.waiting[arg]:
            waiter = self.next_waiter(arg)
            self.waiting[arg].remove(waiter)
            self.sim.wake(waiter)
        else:
            self.set[arg] = True
        return False

    def next_waiter(self, e):
        waiting = self.waiting[e]
        if self.params["pick"] == "FIFO":
            return waiting[0]
        return sorted(waiting, key=lambda p: -self.sim.rank(p))[0]

    def command(self, name, fields):
        e = int(fields["flag"])
        self.sim.emit("FLAG_RESET", e)
        self.set[e] = False

    def on_terminate(self, proc):
        for waiting in self.waiting.values():
            if proc in waiting:
                waiting.remove(proc)

    def report(self):
        return [f"FLAG {e} {'SET' if self.set[e] else 'CLEAR'} {','.join(p.name for p in self.waiting[e]) or '-'}"
                for e in range(1, COUNT + 1)]
