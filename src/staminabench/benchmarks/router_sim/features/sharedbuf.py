"""Shared buffer (see engine/features/sharedbuf.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest

POOLS = (400, 600, 800, 1000)
CAPS = (200, 300, 400, 600)


class SharedbufDef(FeatureDef):
    NAME = "sharedbuf"
    TITLE = "Shared buffer"
    ADDED = "The queues now share a pool of bytes beyond their own room"

    def sample_params(self, spec, rnd):
        return {"pool": rnd.choice(POOLS), "cap": rnd.choice(CAPS), "share": rnd.choice(("ALL", "HALF")),
                "low": rnd.choice(("POOL", "OWN"))}

    def param_changes(self, spec, p, rnd):
        share = "HALF" if p["share"] == "ALL" else "ALL"
        low = "OWN" if p["low"] == "POOL" else "POOL"
        pool = rnd.choice([v for v in POOLS if v != p["pool"]])
        cap = rnd.choice([v for v in CAPS if v != p["cap"]])
        return [
            ParamChange("share", share, "A queue may now take only half of the free pool bytes" if share == "HALF"
                        else "A queue may now take all the free pool bytes"),
            ParamChange("low", low, "Packets of priority 3 may now not use the shared pool" if low == "OWN"
                        else "Packets of priority 3 may now use the shared pool like the others"),
            ParamChange("pool", pool, f"The shared pool now holds {pool} bytes instead of {p['pool']}"),
            ParamChange("cap", cap, f"A queue may now hold at most {cap} pool bytes instead of {p['cap']}"),
        ]

    def section(self, spec, p):
        free = ("the free pool bytes" if p["share"] == "ALL" else "half of the free pool bytes, rounded down")
        low = (" A packet whose priority is 3 at that moment has no share of the pool: the room of the queue for it "
               "is the own room of the queue only." if p["low"] == "OWN" else
               " Packets of every priority have a share of the pool.")
        return "\n\n".join([
            f"The queues of all ports share a pool of {p['pool']} bytes. The pool bytes of a queue are the bytes of "
            f"the queue minus {spec.buffer}, or 0 when the queue holds {spec.buffer} bytes or less. The used pool "
            "bytes are the sum of the pool bytes of the queues of all ports, and the free pool bytes are "
            f"{p['pool']} minus the used pool bytes. The pool bytes of a queue change whenever its bytes change, "
            "whatever the reason.",
            "When a packet asks to enter the queue of a port, the room of the queue is its own room plus its share "
            f"of the pool. Its own room is {spec.buffer} minus the bytes of the queue, or 0 when that is below 0. Its "
            f"share of the pool is the smaller of two numbers, {free} on one side and {p['cap']} minus the pool bytes "
            "of the queue on the other, or 0 when that smaller number is below 0." + low
            + " The drop rule works on this room (see Queues).",
        ])

    def queue_rules(self, spec, p):
        return ["The room of a queue also holds the bytes that it may take from a shared pool (see Shared buffer)."]

    def report_lines(self, spec, p):
        return ["`POOL <used> <peak>`, where used is the number of used pool bytes at the end and peak the largest "
                "number of used pool bytes at the start of a tally step (see Shared buffer)."]

    def shape(self, gen, p, focus):
        if focus:
            congest(gen, 0.8, n_hot=2)
            for packet in gen.packets:
                if gen.chance(0.4):
                    packet.size = gen.rnd.choice((300, 400, 500))
