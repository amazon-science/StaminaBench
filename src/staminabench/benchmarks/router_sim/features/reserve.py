"""Reserved room (see engine/features/reserve.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest
from staminabench.benchmarks.router_sim.texts import and_list, priority_changers

RESERVES = (100, 150, 200, 300)


class ReserveDef(FeatureDef):
    NAME = "reserve"
    TITLE = "Reserved room"
    ADDED = "Part of the room of every queue is now reserved for urgent packets"

    def sample_params(self, spec, rnd):
        return {"reserved": rnd.choice(RESERVES), "who": rnd.choice(("URGENT", "HIGH")),
                "mode": rnd.choice(("FIXED", "USED"))}

    def param_changes(self, spec, p, rnd):
        reserved = rnd.choice([v for v in RESERVES if v != p["reserved"]])
        if p["who"] == "URGENT":
            who = ParamChange("who", "HIGH", "The reserved room of a queue is now for the packets of priority 1 and 2")
        else:
            who = ParamChange("who", "URGENT", "The reserved room of a queue is now for the packets of priority 1 "
                                               "only")
        if p["mode"] == "FIXED":
            mode = ParamChange("mode", "USED", "The queued packets that the reserved room is for now use it up")
        else:
            mode = ParamChange("mode", "FIXED", "The reserve of a queue is now always the same, whatever its "
                                                "packets")
        return [who, mode, ParamChange("reserved", reserved, f"The reserved room of a queue now has {reserved} "
                                                             f"bytes instead of {p['reserved']}")]

    def urgent(self, p) -> str:
        return "1" if p["who"] == "URGENT" else "1 or 2"

    def others(self, p) -> str:
        return "2 or 3" if p["who"] == "URGENT" else "3"

    def reserve_text(self, p) -> str:
        r = p["reserved"]
        if p["mode"] == "FIXED":
            return f"The reserve of a queue is {r} bytes at every moment, whatever the packets of the queue."
        return (f"The reserve of a queue is {r} bytes minus the bytes of its queued packets of priority "
                f"{self.urgent(p)}, or 0 when that is below 0: the packets that the reserved room is for use it up "
                "while they are queued. A packet that a port is sending is not in its queue, and it does not use the "
                "reserve.")

    def changed_text(self, spec) -> str:
        """The sentence on priorities that change, when a feature that changes them is on, else ""."""
        titles = priority_changers(spec)
        if not titles:
            return ""
        return (" The priorities are those that the packets have at that moment, which may differ from those that "
                f"they had when they were created (see {and_list(titles)}).")

    def room_text(self, spec, p) -> str:
        if spec.has("sharedbuf"):
            own = (", or its own room only for a packet of priority 3" if spec.param("sharedbuf", "low") == "OWN"
                   else "")
            room = ("the room that it would have without this section, as Shared buffer gives it: its own room and "
                    f"its share of the pool together{own}")
        else:
            room = "the room that it would have without this section"
        again = (", and the reserve is not found again, even when some of those packets are of priority "
                 f"{self.urgent(p)}" if p["mode"] == "USED" else "")
        return (f"When a packet of priority {self.others(p)} asks to enter the queue of a port, the room of the queue "
                f"for it is {room}, less the reserve of the queue at that moment, and it may be below 0. A packet of "
                f"priority {self.urgent(p)} has the whole room.{self.changed_text(spec)} The drop rule works on "
                "this room (see Queues), so it may drop packets of the queue to "
                "make room for the packet up to the room less the reserve. The room and the reserve are found once, "
                "when the packet asks to enter: the packets that the drop rule drops for it add their bytes to that "
                f"room as the Queues section says{again}.")

    def meetings_text(self, spec, p) -> str:
        notes = []
        if spec.has("classes"):
            notes.append("The cap check of Class limits comes before the room is checked, and it does not look at "
                         "the reserve.")
        if spec.has("spill"):
            spill = ("A packet spills when its size is larger than the room of the queue of its out port, and that "
                     "room is the room that this section gives, so a packet may spill because of the reserve (see "
                     "Overflow ports).")
            if spec.param("spill", "push") == "ROOM":
                spill += " The room of the queue of the spill port for the packet is also less the reserve of that queue."
            notes.append(spill)
        return (" " + " ".join(notes)) if notes else ""

    def section(self, spec, p):
        return "\n\n".join([
            f"The last {p['reserved']} bytes of the room of every queue are reserved for the packets of priority "
            f"{self.urgent(p)}. " + self.reserve_text(p),
            self.room_text(spec, p) + self.meetings_text(spec, p),
        ])

    def queue_rules(self, spec, p):
        return [f"For a packet of priority {self.others(p)}, the room of a queue is smaller by its reserve (see "
                "Reserved room)."]

    def shape(self, gen, p, focus):
        if not focus:
            return
        congest(gen, 0.7)
        for packet in gen.packets:
            if gen.chance(0.3):
                packet.prio = 1
