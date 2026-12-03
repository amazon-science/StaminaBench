"""Channels: M sends a message (the sender's name) on a channel and R receives one; buffers of a fixed capacity,
queues of waiting senders and receivers, and waits that time out."""

from ..feature import Feature

COUNT = 2


class Channel(Feature):
    NAME = "channel"
    INSTRUCTIONS = ("M", "R")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.buffer = {q: [] for q in range(1, COUNT + 1)}  # names of the senders, oldest first
        self.senders = {q: [] for q in range(1, COUNT + 1)}
        self.receivers = {q: [] for q in range(1, COUNT + 1)}
        self.deadlines = []  # [tick, proc, channel] of the waiting processes, in the order in which they blocked

    def instruction(self, proc, op, arg):
        closing = self.sim.feature("chclose")
        if closing is not None and closing.is_closed(arg):
            return closing.closed_instruction(proc, op, arg)
        if op == "M":
            return self.send(proc, arg)
        return self.receive(proc, arg)

    def first(self, waiters):
        """The first waiting process of a queue, which leaves it."""
        if self.params["serve"] == "FIFO":
            proc = waiters[0]
        else:
            proc = sorted(waiters, key=lambda p: -self.sim.rank(p))[0]
        self.leave(proc)
        return proc

    def leave(self, proc):
        for queues in (self.senders, self.receivers):
            for waiters in queues.values():
                if proc in waiters:
                    waiters.remove(proc)
        self.deadlines = [d for d in self.deadlines if d[1] is not proc]

    def wait(self, proc, q, reason, queue):
        self.sim.block(proc, reason)
        queue[q].append(proc)
        self.deadlines.append([self.sim.t + self.params["timeout"], proc, q])
        return True

    def send(self, proc, q):
        if self.receivers[q]:
            receiver = self.first(self.receivers[q])
            self.sim.emit("SENT", proc.name, q)
            self.sim.emit("RECEIVED", receiver.name, q, proc.name)
            self.sim.wake(receiver)
            return False
        if len(self.buffer[q]) < self.params["capacities"][q - 1]:
            self.sim.emit("SENT", proc.name, q)
            self.buffer[q].append(proc.name)
            return False
        return self.wait(proc, q, "SEND", self.senders)

    def receive(self, proc, q):
        if self.buffer[q]:
            self.sim.emit("RECEIVED", proc.name, q, self.buffer[q].pop(0))
            if self.senders[q]:
                sender = self.first(self.senders[q])
                self.sim.emit("SENT", sender.name, q)
                self.buffer[q].append(sender.name)
                self.sim.wake(sender)
            return False
        if self.senders[q]:
            sender = self.first(self.senders[q])
            self.sim.emit("SENT", sender.name, q)
            self.sim.emit("RECEIVED", proc.name, q, sender.name)
            self.sim.wake(sender)
            return False
        return self.wait(proc, q, "RECV", self.receivers)

    def on_step(self, step):
        if step != "WAKE":
            return
        for _, proc, q in [d for d in self.deadlines if d[0] == self.sim.t]:
            if proc in self.senders[q] or proc in self.receivers[q]:
                self.sim.emit("CHANNEL_TIMEOUT", proc.name, q)
                self.leave(proc)
                self.sim.wake(proc)

    def on_terminate(self, proc):
        self.leave(proc)

    def report(self):
        return [f"CHANNEL {q} {len(self.buffer[q])} {len(self.senders[q])} {len(self.receivers[q])}"
                for q in range(1, COUNT + 1)]
