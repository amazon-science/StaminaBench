"""Watchdog: a process that has been BLOCKED in `limit` run steps, in a row or in all, is killed at the start of the
next tick, in the order in which the processes blocked."""

from ..core_names import BLOCKED, KILLED, TERMINATED
from ..feature import Feature


class Watchdog(Feature):
    NAME = "watchdog"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # proc -> its watchdog count
        self.blocked_at = {}  # proc -> the number of its latest BLOCK event among all BLOCK events
        self.blocks = 0

    def on_block(self, proc):
        self.blocks += 1
        self.blocked_at[proc] = self.blocks

    def on_step(self, step):
        if step == "START":
            self.kill_stuck()
        elif step == "RUN":
            for proc in self.sim.procs:
                if proc.state == BLOCKED:
                    self.count[proc] = self.count.get(proc, 0) + 1
                elif self.params["count"] == "ROW" and proc.state not in TERMINATED:
                    self.count[proc] = 0

    def kill_stuck(self):
        stuck = [p for p in self.sim.procs if p.state == BLOCKED and self.count.get(p, 0) >= self.params["limit"]]
        for proc in sorted(stuck, key=lambda p: self.blocked_at[p]):
            if proc.state != BLOCKED:  # the clean-up of an earlier kill ended its wait or killed it
                continue
            self.sim.emit("WATCHDOG", proc.name)
            self.sim.terminate(proc, KILLED)

    def proc_fields(self, proc):
        return (self.count.get(proc, 0),)
