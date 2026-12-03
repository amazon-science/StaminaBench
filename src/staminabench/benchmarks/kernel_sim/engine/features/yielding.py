"""Yielding: the instruction Y makes the running process leave its CPU and enter the ready queue, always or only when
another process is ready."""

from ..feature import Feature


class Yield(Feature):
    NAME = "yielding"
    INSTRUCTIONS = ("Y",)

    def yields(self, proc):
        when = self.params["when"]
        if when == "ALWAYS":
            return True
        if when == "OTHERS":
            return bool(self.sim.ready)
        return any(self.sim.rank(p) >= self.sim.rank(proc) for p in self.sim.ready)

    def instruction(self, proc, op, arg):
        if not self.yields(proc):
            return False
        self.sim.emit("YIELD", proc.name)
        self.sim.leave_cpu(proc, "YIELD")
        self.sim.enter_ready(proc, "YIELD", head=self.params["place"] == "HEAD")
        return True
