"""Stopping and continuing: the commands STOP and CONT. A stopped process never runs and never enters the ready
queue; a stopped blocked process stays blocked, and when its wait ends it enters the state STOPPED."""

from ..core_names import BLOCKED, READY, RUNNING
from ..feature import Feature

STOPPED = "STOPPED"


class Stop(Feature):
    NAME = "stop"
    COMMANDS = ("STOP", "CONT")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.stopped = []

    def command(self, name, fields):
        proc = self.sim.by_name.get(fields["name"])
        if name == "STOP":
            self.stop(proc, fields["name"])
        else:
            self.cont(proc, fields["name"])

    def stop(self, proc, name):
        if proc is None or proc.state not in (RUNNING, READY, BLOCKED) or proc in self.stopped:
            self.sim.emit("STOP_FAILED", name)
            return
        self.sim.emit("STOPPED", proc.name)
        self.stopped.append(proc)
        if proc.state == RUNNING:
            self.sim.leave_cpu(proc, "STOP")
            proc.keep = self.params["slice"] == "KEEP"
            proc.state = STOPPED
        elif proc.state == READY:
            self.sim.ready.remove(proc)
            if self.params["slice"] == "NEW":
                proc.keep = False
            proc.state = STOPPED

    def cont(self, proc, name):
        if proc is None or proc not in self.stopped:
            self.sim.emit("CONT_FAILED", name)
            return
        self.sim.emit("CONTINUED", proc.name)
        self.stopped.remove(proc)
        if proc.state == STOPPED:
            self.sim.enter_ready(proc, "CONT", head=self.params["cont_queue"] == "HEAD")

    def wake_instead(self, proc):
        if proc in self.stopped:
            proc.state = STOPPED
            return True
        return False

    def on_terminate(self, proc):
        if proc in self.stopped:
            self.stopped.remove(proc)
