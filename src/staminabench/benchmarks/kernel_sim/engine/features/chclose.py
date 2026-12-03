"""Closing channels: the command CLOSE closes a channel for good. Its waiting senders lose their messages and its
waiting receivers get an end of file; later sends are lost (or kill the sender) and later receives on an empty buffer
get an end of file, while the messages already in the buffer can still be received."""

from ..core_names import KILLED, TERMINATED
from ..feature import Feature
from .channel import COUNT


class Chclose(Feature):
    NAME = "chclose"
    COMMANDS = ("CLOSE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.closed_at = {q: None for q in range(1, COUNT + 1)}
        self.lost = {q: 0 for q in range(1, COUNT + 1)}

    def is_closed(self, q):
        return self.closed_at[q] is not None

    def command(self, name, fields):
        q = int(fields["channel"])
        if self.is_closed(q):
            self.sim.emit("CLOSE_FAILED", q)
            return
        self.sim.emit("CHANNEL_CLOSED", q)
        self.closed_at[q] = self.sim.t
        channel = self.sim.feature("channel")
        senders, receivers = list(channel.senders[q]), list(channel.receivers[q])
        assert not (senders and receivers), "a channel never has waiting senders and waiting receivers at once"
        waiters = senders + receivers  # in the order in which they joined their queue
        if self.params["order"] == "URGENCY":
            waiters = sorted(waiters, key=lambda p: -self.sim.rank(p))
        for proc in waiters:
            if proc.state in TERMINATED:  # the clean-up of a termination before its turn killed it
                continue
            channel.leave(proc)
            if proc in senders:
                if not self.lose(proc, q):
                    self.sim.wake(proc)
            else:
                self.sim.emit("EOF", proc.name, q)
                self.sim.wake(proc)

    def lose(self, proc, q):
        """The message of `proc` on the closed channel `q` is lost, and the sender is killed when the parameter says
        so. Return True when it was killed."""
        self.sim.emit("LOST", proc.name, q)
        self.lost[q] += 1
        if self.params["broken"] == "KILL":
            self.sim.terminate(proc, KILLED)
            return True
        return False

    def closed_instruction(self, proc, op, q):
        """`proc` reached M or R on the closed channel `q`. Return True when it left its CPU."""
        if op == "M":
            return self.lose(proc, q)
        buffer = self.sim.feature("channel").buffer[q]
        if buffer:
            self.sim.emit("RECEIVED", proc.name, q, buffer.pop(0))
        else:
            self.sim.emit("EOF", proc.name, q)
        return False

    def report(self):
        return [f"CLOSE {q} {'-' if self.closed_at[q] is None else self.closed_at[q]} {self.lost[q]}"
                for q in range(1, COUNT + 1)]
