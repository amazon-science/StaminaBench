"""Kits: a KIT command defines a kit, an item made of parts. A line of an ORDER command whose item is a defined kit
becomes lines of its parts, merged with the order's lines of the same items; the lines are built in the order of the
key `lines` (INLINE) or the ordinary lines first (LAST). With TOGETHER, an order does not ship while a line that got
units from a kit has needed or allocated units."""

from ..feature import Feature


def parse(text):
    from ..core import parse_lines  # here, as the core imports the features
    return parse_lines(text)


class Kits(Feature):
    NAME = "kits"
    COMMANDS = ("KIT",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.kits = {}  # kit -> [(part, units of the part per unit of the kit)]
        self.part_lines = {}  # order -> its lines that got units from a kit line
        self.kit_units = {}  # order -> the units of the kit lines of its ORDER command

    def command(self, name, fields):
        parts = parse(fields["parts"])
        self.kits[fields["item"]] = parts
        self.sim.emit("KIT", fields["item"], sum(n for _, n in parts))

    def given(self, lines):
        """The (item, units) that the lines of an ORDER command give to its order, in the order in which they give
        them."""
        if self.params["place"] == "LAST":
            lines = [x for x in lines if x[0] not in self.kits] + [x for x in lines if x[0] in self.kits]
        result = []
        for item, qty in lines:
            if item in self.kits:
                result += [(part, qty * n) for part, n in self.kits[item]]
            else:
                result.append((item, qty))
        return result

    def order_lines(self, lines):
        merged = {}  # item -> units, in the order in which the items first come
        for item, units in self.given(lines):
            merged[item] = merged.get(item, 0) + units
        return list(merged.items())

    def on_order(self, order, fields):
        lines = parse(fields["lines"])
        parts = {part for item, _ in lines for part, _ in self.kits.get(item, [])}
        self.part_lines[order] = [line for line in order.lines if line.item in parts]
        self.kit_units[order] = sum(qty for item, qty in lines if item in self.kits)

    def can_ship(self, order):
        if self.params["ship"] == "APART":
            return True
        return all(line.need() == 0 and line.alloc == 0 for line in self.part_lines[order])

    def order_fields(self, order):
        return [self.kit_units[order]]
