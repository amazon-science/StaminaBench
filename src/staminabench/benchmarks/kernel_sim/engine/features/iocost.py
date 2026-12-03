"""I/O cost: at its first dispatch after an I instruction, a process reloads: the C instruction after the I
instruction gets `extra` more ticks, on every CPU or only on another CPU than the one it took the I instruction on."""

from ..feature import Feature


class Iocost(Feature):
    NAME = "iocost"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.decided = {}  # proc -> (program, index of the C instruction) for which its first dispatch came

    def on_dispatch(self, proc, cpu):
        pc = proc.pc
        if pc == 0 or proc.prog[pc - 1][0] != "I":
            return
        decided = self.decided.get(proc)
        if decided is not None and decided[0] is proc.prog and decided[1] == pc:
            return
        self.decided[proc] = (proc.prog, pc)
        if self.params["where"] == "OTHER" and proc.last_cpu == cpu:
            return
        proc.left += self.params["extra"]
        self.sim.emit("RELOAD", proc.name, self.params["extra"])
