"""Reserved room: the last `reserved` bytes of the room of every queue are for urgent packets (priority 1, or 1 and
2, by a parameter); by a parameter the reserve is fixed, or the queued urgent packets use it up."""

from ..feature import Feature


class Reserve(Feature):
    NAME = "reserve"

    def protected(self, prio):
        return prio <= (1 if self.params["who"] == "URGENT" else 2)

    def reserve(self, port):
        if self.params["mode"] == "FIXED":
            return self.params["reserved"]
        used = sum(p.size for p in port.queue if self.protected(p.prio))
        return max(0, self.params["reserved"] - used)

    def room(self, port, packet, room):
        return room if self.protected(packet.prio) else room - self.reserve(port)
