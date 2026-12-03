"""Memory: a new process that needs memory gets a block of consecutive units, or waits until one is free."""

from ..feature import Feature

MEMWAIT = "MEMWAIT"


class Memory(Feature):
    NAME = "memory"
    SPAWN_KEYS = ("mem",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.need = {}  # proc -> units
        self.address = {}  # proc -> address of the block it got, also after it terminated
        self.held = {}  # proc -> (address, units) of the blocks of live processes
        self.queue = []  # the processes in the state MEMWAIT, in queue order
        self.since = {}  # proc -> the tick at which it last joined the memory queue

    def on_spawn(self, proc, fields):
        if "mem" in fields:
            self.need[proc] = int(fields["mem"])

    def on_create(self, proc, parent):
        if parent in self.need:
            self.need[proc] = self.need[parent]

    def holes(self):
        """(address, units) of the holes, in ascending order of address."""
        holes, at = [], 0
        for address, units in sorted(self.held.values()):
            if address > at:
                holes.append((at, address - at))
            at = address + units
        if at < self.params["size"]:
            holes.append((at, self.params["size"] - at))
        return holes

    def place(self, proc):
        """The address of the block that `proc` would get now, or None."""
        fits = [h for h in self.holes() if h[1] >= self.need[proc]]
        if not fits:
            return None
        if self.params["fit"] == "BEST":
            return min(fits, key=lambda h: (h[1], h[0]))[0]
        if self.params["fit"] == "WORST":
            return min(fits, key=lambda h: (-h[1], h[0]))[0]
        return fits[0][0]

    def fit(self, proc):
        """The address of the block that `proc` gets now, once the features made room for it, or None."""
        address = self.place(proc)
        while address is None and any(f.make_room(proc) for f in self.sim.features):
            address = self.place(proc)
        return address

    def allocate(self, proc, address):
        self.held[proc] = (address, self.need[proc])
        self.address[proc] = address
        self.sim.emit("ALLOC", proc.name, address)

    def hold_arrival(self, proc):
        if proc not in self.need:
            return False
        address = None if self.params["order"] == "STRICT" and self.queue else self.fit(proc)
        if address is None:
            self.sim.emit("MEM_WAIT", proc.name)
            proc.state = MEMWAIT
            self.queue.append(proc)
            self.since[proc] = self.sim.t
            return True
        self.allocate(proc, address)
        return False

    def give(self, proc, address):
        """A waiting process gets its block and goes on to enter the ready queue at its tail."""
        self.queue.remove(proc)
        self.allocate(proc, address)
        self.sim.admit(proc, "ARRIVE" if proc.parent is None else "FORK", after=self)

    def retry(self):
        if self.params["order"] == "STRICT":
            while self.queue:
                address = self.fit(self.queue[0])
                if address is None:
                    return
                self.give(self.queue[0], address)
            return
        for proc in list(self.queue):
            address = self.fit(proc)
            if address is not None:
                self.give(proc, address)

    def on_terminate(self, proc):
        if proc in self.queue:
            self.queue.remove(proc)
        self.held.pop(proc, None)
        self.retry()

    def proc_fields(self, proc):
        return (self.address.get(proc, "-"),)
