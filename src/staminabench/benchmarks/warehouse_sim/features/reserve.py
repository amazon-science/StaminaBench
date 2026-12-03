"""Reserve (see engine/features/reserve.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, ticks_text

HOLDS = (3, 4, 5, 6, 7, 8)


def short_text(p) -> str:
    if p["short"] == "PART":
        return ("It fails too when the lots of the item have no unheld unit. Otherwise the reservation holds `qty` "
                "units, or all the unheld units of the lots of the item when they have fewer than `qty`.")
    return ("It fails too when the lots of the item have fewer than `qty` unheld units in all. Otherwise the "
            "reservation holds `qty` units.")


def split_text(p) -> str:
    first = "the smallest first" if p["split"] == "FIRST" else "the largest first"
    return (f"The lots give these units in the order of their numbers, {first}, whatever the lot policy: each lot "
            "gives as many of its unheld units as the reservation still lacks.")


def silent_lots(spec) -> list:
    """The lots of the features on that offer no unit to any line for a while, though they are not expired."""
    lots = []
    if spec.has("quarantine"):
        lots.append("a lot in quarantine (see Quarantine)")
    if spec.has("putaway"):
        lots.append("a lot that is not yet stored (see Putaway)")
    if spec.has("locks"):
        lots.append("a locked lot (see Locks)")
    if spec.has("counts") and spec.param("counts", "mode") != "TASKS":
        lots.append("a lot of an item that is being counted (see Counts)")
    return lots


def silent_text(spec) -> str:
    lots = silent_lots(spec)
    if not lots:
        return ""
    return (" A lot that offers no unit to any line at that moment, such as " + and_list(lots, "or") + ", gives a "
            "reservation its unheld units like any other lot: they stay held while the lot offers nothing, and the "
            "order of the reservation can take them once the lot offers units again.")


def losses(spec) -> list:
    """The ways in which a lot loses free units, held ones too, by the features on."""
    ways = []
    if spec.has("expiry"):
        ways.append("when it expires (see Expiry), its free units are scrapped in the completion step")
    if spec.has("quarantine"):
        ways.append("when it fails its quarantine (see Quarantine), its free units are scrapped in the completion "
                    "step")
    if spec.has("damage"):
        ways.append("a DAMAGE command loses free units of it, held ones too, in the commands step (see Damage), and "
                    "the lot then holds more units than its free units until the end of the next completion step")
    return ways


def loss_text(spec) -> str:
    ways = losses(spec)
    if not ways:
        return ""
    return ("A lot can lose free units that it holds for reservations: " + "; ".join(ways) + ". While a lot holds "
            "more units than its free units, it has no unheld unit. At the end of every completion step, before the "
            "holds that end at that tick end, each lot that holds more units than its free units, one after another "
            "in the order of their numbers, holds fewer: the difference comes off the units that the reservations "
            "hold in it, those of the reservation made last first, each down to 0. A reservation that then holds no "
            "unit ends at once, without an event.")


class ReserveDef(FeatureDef):
    NAME = "reserve"
    TITLE = "Reservations"
    ADDED = "Units of an item can now be reserved for an order with a RESERVE command"
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"hold": rnd.choice(HOLDS), "short": rnd.choice(("PART", "FAIL")),
                "split": rnd.choice(("FIRST", "LAST"))}

    def param_changes(self, spec, p, rnd):
        hold = rnd.choice([h for h in HOLDS if h != p["hold"]])
        short = "FAIL" if p["short"] == "PART" else "PART"
        split = "LAST" if p["split"] == "FIRST" else "FIRST"
        return [
            ParamChange("hold", hold, f"The hold of a reservation is now {ticks_text(hold)}, instead of "
                                      f"{ticks_text(p['hold'])}"),
            ParamChange("short", short, "A RESERVE command now fails when the lots of its item have fewer unheld "
                                        "units than it asks for" if short == "FAIL" else
                        "A RESERVE command now holds what the lots of its item have when they have fewer unheld "
                        "units than it asks for"),
            ParamChange("split", split, "Reserved units are now held in the lots with the largest numbers first"
                        if split == "LAST" else "Reserved units are now held in the lots with the smallest numbers "
                                                "first"),
        ]

    def section(self, spec, p):
        dead = and_list([kind for name, kind in (("expiry", "an expired lot"),
                                                 ("recall", "a recalled lot (see Recall)")) if spec.has(name)], "or")
        expired = (f" {dead[:1].upper()}{dead[1:]} gives a reservation no unit, and its unheld units do not count "
                   "here." if dead else "")
        paragraphs = [
            "A `RESERVE` command makes a reservation of units of an item for the order named by `for`, which may be "
            "placed later or never. A reservation holds free units of lots of the item, and these lots offer the "
            "held units to no other order. Held units stay free units of their lots; they are not reserved units, "
            "which are the units of tasks. The unheld units of a lot are its free units minus the units that it "
            "holds for all reservations, or 0 when that is less than 0.",
            "When a RESERVE command takes effect, it fails when an order with the name of `for` exists and has "
            "terminated, when such an order exists and has no line of the item, or when a reservation for that "
            "name and that item exists and has not ended. " + short_text(p) + expired + silent_text(spec) + " "
            + split_text(p)
            + " The simulator writes `RESERVED <name> <item> <units>`, with the name of `for` and the number of "
            "units that the reservation holds. A command that fails changes nothing, and the simulator writes "
            "`RESERVE_FAILED <name> <item>`, with the name of `for` and the item of the command.",
            "A lot offers a line its free units minus the units that it holds for reservations whose name is not "
            "the name of the line's order, or none when that is less than 1: the order of a reservation can take the units held for it, and other "
            "orders cannot. When a line takes units from a lot that holds units for a reservation of its order, "
            "the lot holds that many fewer units for the reservation, down to 0: the units that the line takes "
            "come first off the units held for its order there. The units held for the order in other lots stay "
            "held. A lot never gets held units in any other way: a lot created after the command holds nothing for "
            "the reservation.",
            "A reservation ends when it holds no unit any more, when its order terminates, or when its hold ends, "
            "and its held units are then unheld free units. No event is written when it ends in the first two "
            f"ways. The hold of a reservation made at tick t ends at tick t + {p['hold']}, in the completion step "
            "(see Ticks): the reservation ends, and the simulator writes `EXPIRED_RESERVE <name> <item> <units>`, "
            "with the number of units that it still held. When several holds end at the same tick, these "
            "reservations end in the order of their RESERVE commands.",
        ]
        loss = loss_text(spec)
        if loss:
            paragraphs.append(loss)
        return "\n\n".join(paragraphs)

    def commands(self, spec, p):
        return ["`RESERVE at=<tick> item=<item> qty=<units> for=<order>`: units of the item are held for the order "
                "(see Reservations)."]

    def workload_notes(self, spec, p):
        return ["The `item` and the `for` of a RESERVE command are words of lowercase letters, `for` need not be "
                "the name of an order, and `qty` is 1 or more."]

    def events(self, spec, p):
        return [Event("RESERVED", "name, item, units", "A reservation for the name holds the units of the item."),
                Event("RESERVE_FAILED", "name, item", "A RESERVE command for the name and the item failed."),
                Event("EXPIRED_RESERVE", "name, item, units", "The hold of the reservation for the name and the "
                                                              "item ended while it held the units.")]

    def stock_rules(self, spec, p):
        return ["A lot can also hold some of its free units for reservations (see Reservations); held units stay "
                "free units of the lot."]

    def lot_rules(self, spec, p):
        return ["A lot offers a line none of the units that it holds for reservations of other orders (see "
                "Reservations)."]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["Then the reservations whose hold ends at tick t end (see Reservations)."]}

    def item_report_fields(self, spec, p):
        return ["`<held>` is the number of units that the lots of the item hold for reservations at the end"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 5) if focus else gen.rnd.choice((0, 1, 1, 2))
        commands = []
        for _ in range(n):
            if gen.orders and gen.chance(0.85):
                o = gen.rnd.choice(gen.orders)
                name, tick = o.name, o.tick + gen.rnd.randint(-5, 3)
                item = gen.rnd.choice([item for item, _ in o.lines]) if gen.chance(0.85) else gen.item()
            else:
                name, tick, item = gen.new_name(), gen.rnd.randint(0, 18), gen.item()
            tick = max(0, min(tick, gen.end - 1))
            commands.append((tick, f"RESERVE at={tick} item={item} qty={gen.rnd.randint(1, 5)} for={name}"))
        return commands
