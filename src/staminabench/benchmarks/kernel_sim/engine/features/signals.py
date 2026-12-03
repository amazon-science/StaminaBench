"""Signals: the command SIGNAL gives a process a handler of some ticks, which it runs on its CPU before it goes on with
its program; a signal can end an I/O wait or a sleep at once."""

from ..core_names import BLOCKED, READY, RUNNING
from ..feature import Feature
from .stop import STOPPED

INTERRUPTIBLE = ("IO", "SLEEP")  # the reasons of the core's timed waits that a signal ends


class Signals(Feature):
    NAME = "signals"
    COMMANDS = ("SIGNAL",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.handlers = {}  # proc -> ticks left of its handlers, in the order in which it got them
        self.handled = {}  # proc -> number of handlers it ended

    def command(self, name, fields):
        proc = self.sim.by_name.get(fields["name"])
        if proc is None or proc.state not in (RUNNING, READY, BLOCKED, STOPPED):
            self.sim.emit("SIGNAL_FAILED", fields["name"])
            return
        ticks = int(fields["ticks"])
        self.sim.emit("SIGNALED", proc.name, ticks)
        self.handlers.setdefault(proc, []).append(ticks)
        if self.params["blocked"] == "INTERRUPT" and proc.state == BLOCKED:
            timer = next((t for t in self.sim.timers if t[2] is proc), None)
            if timer is not None and timer[3] in INTERRUPTIBLE:
                self.sim.timers.remove(timer)
                self.sim.emit("INTERRUPTED", proc.name)
                self.sim.wake(proc)

    def current(self, proc):
        """The index of the handler that `proc` runs, or None when it runs none: a spinner runs no handler."""
        if not self.handlers.get(proc):
            return None
        spinlock = self.sim.feature("spinlock")
        if spinlock is not None and proc in spinlock.spinning:
            return None
        return 0 if self.params["order"] == "FIFO" else len(self.handlers[proc]) - 1

    def stalls(self, proc, cpu):
        return self.current(proc) is not None

    def ran(self, proc, cpu):
        k = self.current(proc)
        if k is not None:
            self.handlers[proc][k] -= 1

    def before_expiry(self, proc):
        handlers = self.handlers.get(proc)
        if handlers and 0 in handlers:  # the handler it ran in the tick before ended
            handlers.remove(0)
            self.handled[proc] = self.handled.get(proc, 0) + 1
            self.sim.emit("HANDLED", proc.name)
        return False

    def on_terminate(self, proc):
        self.handlers.pop(proc, None)

    def proc_fields(self, proc):
        return (self.handled.get(proc, 0),)
