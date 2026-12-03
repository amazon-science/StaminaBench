"""Largest packets first: the drop rule LARGEST, which drops the queued packets larger than the packet that asks to
enter, the largest first and of equal size the last in queue order first; by a parameter, packets of the packet's
own size may be dropped too, after the larger ones."""

from ..feature import Feature


class Largest(Feature):
    NAME = "largest"
    DROPS = ("LARGEST",)

    def victims(self, port, packet):
        also = self.params["equal"] == "ALSO"
        return sorted((p for p in port.queue if p.size > packet.size or (also and p.size == packet.size)),
                      key=lambda p: (-p.size, -p.seq))
