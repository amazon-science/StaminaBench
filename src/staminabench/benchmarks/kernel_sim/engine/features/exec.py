"""Exec: the command EXEC replaces the program of a process, from its current C instruction on, with a new program;
the process keeps everything else, and by a parameter a running or ready process goes to the tail of the ready
queue."""

from ..core_names import READY, RUNNING, TERMINATED
from ..feature import Feature


class Exec(Feature):
    NAME = "exec"
    COMMANDS = ("EXEC",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.execs = {}  # proc -> number of its EXEC events

    def command(self, name, fields):
        proc = self.sim.by_name.get(fields["name"])
        if proc is None or proc.state in TERMINATED:
            self.sim.emit("EXEC_FAILED", fields["name"])
            return
        from ..core import parse_program  # here, since the core imports the features
        self.sim.emit("EXEC", proc.name)
        self.execs[proc] = self.execs.get(proc, 0) + 1
        proc.prog = parse_program(fields["prog"])
        proc.pc = 0
        proc.left = proc.prog[0][1]
        if self.params["requeue"] == "STAY":
            return
        if proc.state == RUNNING:
            self.sim.leave_cpu(proc, "EXEC")
            proc.keep = False
            self.sim.enter_ready(proc, "EXEC")
        elif proc.state == READY:
            self.sim.ready.remove(proc)
            self.sim.enter_ready(proc, "EXEC")

    def proc_fields(self, proc):
        return (self.execs.get(proc, 0),)
