"""CPU time limit: a process whose CPU time reaches the limit is killed, before the completion step or at its end."""

from ..core_names import KILLED, TERMINATED
from ..feature import Feature


class Cpulimit(Feature):
    NAME = "cpulimit"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.ran_on = {}  # cpu -> the process that ran on it in the last run step

    def ran(self, proc, cpu):
        self.ran_on[cpu] = proc

    def on_step(self, step):
        check = self.params["check"]
        if step == "START" and check == "BEFORE" and self.sim.t > 0:
            self.kill_over([p for p in self.sim.running if p is not None])
        elif step == "COMPLETION" and check == "AFTER":
            self.kill_over([self.ran_on[cpu] for cpu in sorted(self.ran_on)])
        elif step == "DISPATCH":
            self.ran_on = {}

    def kill_over(self, procs):
        """Kill, in the order of `procs`, those that have not terminated and reached the limit."""
        for proc in procs:
            if proc.state not in TERMINATED and proc.cpu_time >= self.params["limit"]:
                self.sim.emit("LIMIT", proc.name)
                self.sim.terminate(proc, KILLED)
