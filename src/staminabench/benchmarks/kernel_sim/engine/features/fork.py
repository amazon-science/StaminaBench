"""Fork: the instruction F creates a child that runs the rest of the program."""

from ..core_names import RUNNING
from ..feature import Feature


class Fork(Feature):
    NAME = "fork"
    INSTRUCTIONS = ("F",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.children = {}  # name -> number of children created

    def instruction(self, proc, op, arg):
        k = self.children.get(proc.name, 0) + 1
        self.children[proc.name] = k
        prio = proc.prio if self.params["child_prio"] == "SAME" else self.sim.lowered(proc.prio, 1)
        child = self.sim.create(f"{proc.name}.{k}", prio, proc.prog[proc.pc:], parent=proc)
        for f in self.sim.features:
            f.on_create(child, proc)
        self.sim.emit("FORK", proc.name, child.name)
        self.sim.admit(child, "FORK", head=self.params["child_queue"] == "HEAD")
        for f in self.sim.features:
            f.on_fork(proc, child)
        return proc.state != RUNNING

    def proc_fields(self, proc):
        return ("-" if proc.parent is None else proc.parent.name,)
