"""Prorata: the allocation policy PRORATA. At the start of the allocation step, the pool of every item whose claims (the
lines of the orders that take part that need it) need more units than its lots can give is shared among the claims
in proportion to their needs (in one tier, or tier by tier by priority); then the orders are allocated in number
order and each line takes at most its share.

The module also holds the allocation of an order on targets (`fill_targets`), which roundrobin uses for its turns:
the fill rule on targets, with the caps of Caps."""

from ..feature import Feature


def smallest(*values):
    """The smallest of the values that are not None."""
    return min(v for v in values if v is not None)


def ordered_lines(sim, order):
    """The lines of `order` that need units, in the order in which they are allocated."""
    lines = [line for line in order.lines if line.need() > 0]
    for f in sim.features:
        lines = f.line_order(order, lines)
    return lines


def cap_room(caps, taken, allocated):
    """What the cap of Caps leaves an order or a line that took `taken` units earlier in this step and has
    `allocated` allocated units."""
    used = allocated if caps.params["scope"] == "HELD" else taken
    return max(0, caps.params["cap"] - used)


def fill_targets(sim, order, lines, own, shared, taken):
    """`order` takes units with `lines` (in the order of allocation) by the fill rule on targets: the target of a line
    is the smallest of its need, its own bound (`own`: line -> units, or None), what the lines have left of the bound
    that they share (`shared`, or None) and what the cap leaves it (with Caps). `taken` (order or line -> units)
    counts the units taken in this allocation step. Returns the units taken and whether the cap made a target smaller
    than it would be without the cap."""
    caps = sim.feature("caps")
    order_cap, line_cap = None, {}
    if caps is not None:
        if caps.params["per"] == "ORDER":
            order_cap = cap_room(caps, taken.get(order, 0), order.alloc())
        else:
            line_cap = {line: cap_room(caps, taken.get(line, 0), line.alloc) for line in lines}
    left = {"shared": shared, "cap": order_cap}
    capped = False

    def target(line):
        nonlocal capped
        free = smallest(line.need(), own[line] if own is not None else None, left["shared"])
        units = smallest(free, line_cap.get(line), left["cap"])
        capped |= units < free
        return units

    def use(units):
        for key in left:
            if left[key] is not None:
                left[key] -= units

    def take(line, units):
        before = line.need()
        sim.take(line, units)
        k = before - line.need()
        taken[order] = taken.get(order, 0) + k
        taken[line] = taken.get(line, 0) + k
        return k

    fill = sim.spec["fill"]
    if fill == "ORDER":  # the targets one after another, as if each line took its target, then all or nothing
        targets = []
        for line in lines:
            targets.append(target(line))
            use(targets[-1])
        if not all(sim.available(line) >= units for line, units in zip(lines, targets)):
            return 0, capped
        return sum(take(line, units) for line, units in zip(lines, targets) if units > 0), capped
    total = 0
    for line in lines:
        units = target(line)
        if units > 0 and (fill == "PARTIAL" or sim.available(line) >= units):
            k = take(line, units)
            use(k)
            total += k
    return total, capped


def count_capped(sim, order):
    """The cap made a target of `order` smaller in this allocation step: the field of Caps counts the step."""
    caps = sim.feature("caps")
    caps.capped[order] = caps.capped.get(order, 0) + 1


class Prorata(Feature):
    NAME = "prorata"
    POLICIES = ("PRORATA",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.share = {}  # line -> its share in this allocation step
        self.shared = {}  # item -> allocation steps in which it was short

    def rank(self, orders):
        return sorted(orders, key=lambda o: o.number)

    def lots_for(self, line):
        """The lots that `line` can take units from, those of the substitutes of its item too (subs), before a
        single lot is chosen (nomix)."""
        items = [line.item]
        subs = self.sim.feature("subs")
        if subs is not None:
            items += subs.subs.get(line.item, [])
        return [lot for item in items for lot in self.sim.usable_lots(line, item)]

    def pool(self, claims):
        """The units that the lots can give `claims`: for each lot that one of them can take units from, the most
        that it offers one of them."""
        most = {}
        for line in claims:
            for lot in self.lots_for(line):
                most[lot] = max(most.get(lot, 0), self.sim.offer(lot, line))
        return sum(most.values())

    def rest_key(self, pool, demand):
        rest = self.params["rest"]
        if rest == "NEED":
            return lambda line: (-line.need(), line.order.number)
        if rest == "REMAINDER":
            return lambda line: (-(pool * line.need() % demand), line.order.number)
        return lambda line: line.order.number

    def split(self, claims, pool):
        """Shares `pool` units among `claims` in proportion to their needs; returns what is left of the pool."""
        demand = sum(line.need() for line in claims)
        if pool >= demand:
            for line in claims:
                self.share[line] = line.need()
            return pool - demand
        for line in claims:
            self.share[line] = pool * line.need() // demand
        rest = pool - sum(self.share[line] for line in claims)
        for line in sorted(claims, key=self.rest_key(pool, demand))[:rest]:
            self.share[line] += 1
        return 0

    def make_shares(self, orders):
        sim = self.sim
        self.share = {}
        claims = {}
        for order in orders:
            for line in order.lines:
                if line.need() > 0:
                    claims.setdefault(line.item, []).append(line)
        for item in sorted(claims):
            lines = sorted(claims[item], key=lambda line: line.order.number)
            pool = self.pool(lines)
            demand = sum(line.need() for line in lines)
            if 0 < pool < demand:
                sim.emit("SHARE", item, pool, demand)
                self.shared[item] = self.shared.get(item, 0) + 1
            if self.params["tiers"] == "ALL":
                self.split(lines, pool)
                continue
            for prio in (1, 2, 3):
                pool = self.split([line for line in lines if line.order.prio == prio], pool)

    def allocation_instead(self, orders):
        sim = self.sim
        if sim.spec["policy"] != "PRORATA":
            return False
        self.make_shares(orders)
        fill = sim.spec["fill"]
        for order in orders:
            if not sim.takes_part(order):
                continue
            lines = ordered_lines(sim, order)
            whole = [line for line in lines if self.share[line] >= line.need()]
            if fill == "PARTIAL" or (fill == "LINE" and whole) or (fill == "ORDER" and whole == lines):
                _, capped = fill_targets(sim, order, lines if fill == "PARTIAL" else whole, self.share, None, {})
                if capped:
                    count_capped(sim, order)
            for f in sim.features:
                f.on_allocated(order)
        return True

    def item_fields(self, item):
        return [self.shared.get(item, 0)]
