"""Priority changes: the command RENICE sets the priority of a process."""

from ..core_names import READY, TERMINATED
from ..feature import Feature


class Renice(Feature):
    NAME = "renice"
    COMMANDS = ("RENICE",)

    def command(self, name, fields):
        proc = self.sim.by_name.get(fields["name"])
        if proc is None or proc.state in TERMINATED:
            self.sim.emit("RENICE_FAILED", fields["name"])
            return
        proc.prio = int(fields["prio"])
        self.sim.emit("RENICE", proc.name, proc.prio)
        requeue = self.params["requeue"]
        if proc.state == READY and requeue != "STAY":
            self.sim.ready.remove(proc)
            if requeue == "HEAD":
                self.sim.ready.insert(0, proc)
            else:
                self.sim.ready.append(proc)
