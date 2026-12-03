"""Trylock: the instruction J takes a free mutex as L does, and never waits for a held one: the process goes on, or it
gives up its CPU and enters the ready queue."""

from ..feature import Feature


class Trylock(Feature):
    NAME = "trylock"
    INSTRUCTIONS = ("J",)

    def instruction(self, proc, op, arg):
        mutex = self.sim.feature("mutex")
        if mutex.holder[arg] is None:
            mutex.take(proc, arg)
            return False
        self.sim.emit("TRYFAIL", proc.name, arg)
        if self.params["fail"] == "GO_ON":
            return False
        self.sim.leave_cpu(proc, "TRYFAIL")
        proc.keep = self.params["slice"] == "KEEP"
        self.sim.enter_ready(proc, "TRYFAIL")
        return True
