"""Newest first: the drop rule NEWEST, which drops queued packets from the end of the queue, the last in queue order
first; by a parameter any packet, or only those whose priority is not better than that of the packet that asks to
enter."""

from ..feature import Feature


class Newest(Feature):
    NAME = "newest"
    DROPS = ("NEWEST",)

    def victims(self, port, packet):
        same = self.params["prio"] == "SAME"
        return sorted((p for p in port.queue if not same or p.prio >= packet.prio), key=lambda p: -p.seq)
