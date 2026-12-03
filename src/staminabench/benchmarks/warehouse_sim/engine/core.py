"""The simulator: orders and their lines, lots of stock, the allocation policies, pick tasks, pickers, shipping, the
steps of a tick and the report, with hooks that call the optional features."""

import json
import sys

from .core_names import (BUSY, DONE, DROPPED, IDLE, OPEN, PICKER_NAMES, PICKING, SHIPPED, TERMINATED,  # noqa: F401
                         WAITING, lot_name, task_name)
from .features import FEATURES


class Line:
    def __init__(self, order, index, item, qty):
        self.order = order
        self.index = index  # position in the order's lines
        self.item = item
        self.qty = qty  # units ordered
        self.alloc = 0  # units allocated and not yet picked
        self.picked = 0  # units picked and not yet shipped
        self.shipped = 0  # units shipped

    def need(self):
        """The units of the line that are not yet allocated."""
        return self.qty - self.alloc - self.picked - self.shipped


class Order:
    def __init__(self, name, number, prio, created):
        self.name = name
        self.number = number  # creation order, from 1
        self.prio = prio  # 1 is the most urgent
        self.created = created
        self.lines = []
        self.state = OPEN
        self.finish = None  # tick at which it terminated
        self.wait = 0  # tally steps in which it needed units

    def units(self):
        return sum(line.qty for line in self.lines)

    def need(self):
        return sum(line.need() for line in self.lines)

    def alloc(self):
        return sum(line.alloc for line in self.lines)

    def picked(self):
        return sum(line.picked for line in self.lines)

    def shipped(self):
        return sum(line.shipped for line in self.lines)


class Lot:
    def __init__(self, number, item, qty, received):
        self.number = number  # creation order, from 1
        self.item = item
        self.qty = qty  # units on hand
        self.reserved = 0  # units of tasks that are not yet picked
        self.received = received

    def free(self):
        return self.qty - self.reserved


class Task:
    def __init__(self, number, line, lot, units):
        self.number = number  # creation order, from 1
        self.line = line
        self.order = line.order
        self.lot = lot
        self.units = units
        self.state = WAITING
        self.picker = None


class Picker:
    def __init__(self, name, index):
        self.name = name
        self.index = index  # position in picker order
        self.state = IDLE
        self.task = None
        self.left = 0  # while busy: ticks until it finishes its task
        self.done = 0  # tasks finished
        self.busy = 0  # tally steps in which it was busy


def parse_line(line):
    name, *pairs = line.split()
    fields = dict(pair.split("=", 1) for pair in pairs)
    return name, fields


def parse_lines(text):
    """`item:qty,item:qty` -> [(item, qty)]."""
    result = []
    for part in text.split(","):
        item, qty = part.split(":")
        result.append((item, int(qty)))
    return result


class CorePolicy:
    """FIFO, PRIORITY or SMALLEST: the order in which the allocation step allocates the orders."""

    def __init__(self, name):
        self.name = name

    def rank(self, orders):
        if self.name == "FIFO":
            return sorted(orders, key=lambda o: o.number)
        if self.name == "PRIORITY":
            return sorted(orders, key=lambda o: (o.prio, o.number))
        return sorted(orders, key=lambda o: (o.need(), o.number))  # SMALLEST


class CoreLotPolicy:
    """FIFO or LIFO: the order in which a line takes units from the lots of its item."""

    def __init__(self, name):
        self.name = name

    def lot_rank(self, lots, line):
        return sorted(lots, key=lambda lot: lot.number if self.name == "FIFO" else -lot.number)


class Simulator:
    def __init__(self, spec, lenient=False):
        self.spec = spec
        # Lenient: commands and keys of features that the spec lacks do nothing, as in a simulator that ignores
        # them. Only the generation of witnesses uses it.
        self.lenient = lenient
        self.t = 0
        self.end = None  # the tick of the END command
        self.pickers = [Picker(PICKER_NAMES[k], k) for k in range(spec["pickers"])]
        self.picker_by_name = {p.name: p for p in self.pickers}
        self.orders = []  # creation order
        self.by_name = {}
        self.lots = []  # creation order
        self.items = set()  # items named by RECEIVE and ORDER commands that took effect
        self.tasks = []  # creation order
        self.events = []
        self.commands = []
        self.next_command = 0
        self.features = [FEATURES[name](self, params) for name, params in spec["features"].items()]
        self.by_feature = {f.NAME: f for f in self.features}
        self.command_owner = {name: f for f in self.features for name in f.COMMANDS}
        owners = [f for f in self.features if spec["policy"] in f.POLICIES]
        self.policy = owners[0] if owners else CorePolicy(spec["policy"])
        owners = [f for f in self.features if spec["lots"] in f.LOT_POLICIES]
        self.lot_policy = owners[0] if owners else CoreLotPolicy(spec["lots"])

    # ------------------------------------------------------------------
    # Helpers for the features
    # ------------------------------------------------------------------

    def emit(self, *parts):
        self.events.append(" ".join(str(p) for p in (self.t,) + parts))

    def feature(self, name):
        return self.by_feature.get(name)

    def open_orders(self):
        return [o for o in self.orders if o.state == OPEN]

    def waiting_tasks(self):
        return [task for task in self.tasks if task.state == WAITING]

    def tasks_of(self, order, states=(WAITING, PICKING)):
        return [task for task in self.tasks if task.order is order and task.state in states]

    def lots_of(self, item):
        return [lot for lot in self.lots if lot.item == item]

    def usable_lots(self, line, item=None):
        """The lots of `item` (by default the line's item) that `line` can take units from, in the order of the lot
        policy."""
        item = line.item if item is None else item
        lots = [lot for lot in self.lots if lot.item == item and lot.free() > 0
                and all(f.usable(lot, line) for f in self.features)]
        return self.lot_policy.lot_rank(lots, line)

    def offer(self, lot, line):
        units = lot.free()
        for f in self.features:
            units = f.offer(lot, line, units)
        return max(0, units)

    def taking_lots(self, line):
        """The usable lots that `line` takes units from, in the order in which it takes them, after the features."""
        lots = self.usable_lots(line)
        for f in self.features:
            lots = f.taking_lots(line, lots)
        return lots

    def available(self, line):
        """The units that `line` can take from the lots of its item."""
        units = sum(self.offer(lot, line) for lot in self.taking_lots(line))
        for f in self.features:
            units = f.line_units(line, units)
        return units

    def takes_part(self, order):
        return order.state == OPEN and order.need() > 0 and all(f.takes_part(order) for f in self.features)

    def core_task_key(self, task):
        if self.spec["tasks"] == "ORDER":
            return (task.order.number, task.number)
        return (task.number,)

    def task_key(self, picker, task):
        """The sort key of `task` in the task order of `picker`: the core task order, which features extend
        (Feature.task_key)."""
        key = self.core_task_key(task)
        for f in self.features:
            key = f.task_key(picker, task, key)
        return key

    # ------------------------------------------------------------------
    # Transitions
    # ------------------------------------------------------------------

    def new_lot(self, item, qty):
        lot = Lot(len(self.lots) + 1, item, qty, self.t)
        self.lots.append(lot)
        self.items.add(item)
        for f in self.features:
            f.on_new_lot(lot)
        return lot

    def new_task(self, line, lot, units):
        """`line` takes `units` free units of `lot`: a new task, which waits in the task queue, or one task per part
        when a feature splits the units (Feature.task_parts). Returns the last task created."""
        parts = [units]
        for f in self.features:
            parts = f.task_parts(line, lot, parts)
        for units in parts:
            task = Task(len(self.tasks) + 1, line, lot, units)
            self.tasks.append(task)
            lot.reserved += units
            line.alloc += units
            self.emit("ALLOC", task_name(task), line.order.name, lot.item, units, lot_name(lot))
            for f in self.features:
                f.on_alloc(task)
        return task

    def take(self, line, units):
        """`line` takes `units` units from its usable lots, in lot order, as much as each lot offers."""
        for lot in self.taking_lots(line):
            if units <= 0:
                break
            k = min(units, self.offer(lot, line))
            if k > 0:
                self.new_task(line, lot, k)
                units -= k

    def drop_task(self, task):
        """A waiting or picking task is dropped: its units are no longer reserved and its line needs them again. A
        picker that was picking it becomes idle."""
        was = task.state
        assert was in (WAITING, PICKING), f"{task_name(task)} is dropped in the state {was}"
        task.state = DROPPED
        task.lot.reserved -= task.units
        task.line.alloc -= task.units
        if was == PICKING:
            picker = task.picker
            picker.task = None
            picker.state = IDLE
        for f in self.features:
            f.on_drop(task, was)

    def requeue(self, picker):
        """`picker` stops picking its task, which waits in the task queue again with its number and units; the
        picker becomes idle (a feature may then put it in another state)."""
        task = picker.task
        task.state = WAITING
        task.picker = None
        picker.task = None
        picker.state = IDLE
        picker.left = 0
        for f in self.features:
            f.on_requeue(picker, task)

    def start(self, picker, task):
        task.state = PICKING
        task.picker = picker
        picker.state = BUSY
        picker.task = task
        ticks = self.spec["pick_ticks"]
        for f in self.features:
            ticks = f.pick_ticks(picker, task, ticks)
        picker.left = ticks
        self.emit("PICK", picker.name, task_name(task))
        for f in self.features:
            f.on_pick(picker, task)

    def finish_task(self, picker, task):
        """`picker` finishes `task`: its units leave the lot and become picked units of its line. Batching finishes
        the other tasks of a batch with it."""
        task.state = DONE
        task.lot.qty -= task.units
        task.lot.reserved -= task.units
        task.line.alloc -= task.units
        task.line.picked += task.units
        picker.done += 1
        self.emit("PICKED", picker.name, task_name(task))
        for f in self.features:
            f.on_task_picked(task)

    def finish(self, picker):
        task = picker.task
        picker.task = None
        picker.state = IDLE
        self.finish_task(picker, task)
        for f in self.features:
            f.on_picked(picker, task)

    def ship(self, order, units):
        """`order` ships `units` ({line: units}) of its picked units."""
        for line, k in units.items():
            line.picked -= k
            line.shipped += k
        total = sum(units.values())
        rest = order.units() - order.shipped()
        self.emit("SHIP", order.name, total, rest)
        for f in self.features:
            f.on_ship(order, total)
        if rest == 0 and order.state == OPEN:
            self.terminate(order, SHIPPED)

    def terminate(self, order, how):
        """`order` terminates in the state `how` (SHIPPED, or a feature's terminal state after the feature's event).
        Its waiting and picking tasks are the business of the feature that terminates it."""
        assert order.state not in TERMINATED, f"{order.name} terminates twice"
        order.state = how
        order.finish = self.t
        for f in self.features:
            f.on_terminate(order)

    # ------------------------------------------------------------------
    # Steps
    # ------------------------------------------------------------------

    def completion_step(self):
        for picker in self.pickers:
            if (picker.state != BUSY or any(f.stands_still(picker) for f in self.features)
                    or any(f.completion_instead(picker) for f in self.features)):
                continue
            picker.left -= 1
            if picker.left <= 0:
                self.finish(picker)

    def command_step(self):
        while self.next_command < len(self.commands):
            name, fields = self.commands[self.next_command]
            if int(fields["at"]) != self.t:
                break
            self.next_command += 1
            if name == "RECEIVE":
                self.receive(fields)
            elif name == "ORDER":
                self.order(fields)
            elif name == "END":
                pass
            elif not (self.lenient and name not in self.command_owner):
                for f in self.features:
                    f.before_command(name, fields)
                self.command_owner[name].command(name, fields)

    def receive(self, fields):
        self.items.add(fields["item"])
        units = int(fields["qty"])
        for f in self.features:
            units = f.receive_units(fields, units)
        if units <= 0:  # a feature turned the whole receipt away: no lot
            return
        lot = self.new_lot(fields["item"], units)
        self.emit("RECEIVE", lot_name(lot), lot.item, lot.qty)
        for f in self.features:
            f.on_receive(lot, fields)

    def order(self, fields):
        order = Order(fields["name"], len(self.orders) + 1, int(fields["prio"]), self.t)
        lines = parse_lines(fields["lines"])
        for f in self.features:
            lines = f.order_lines(lines)
        for k, (item, qty) in enumerate(lines):
            order.lines.append(Line(order, k, item, qty))
            self.items.add(item)
        self.orders.append(order)
        self.by_name[order.name] = order
        for f in self.features:
            f.on_order(order, fields)
        if order.state != OPEN:  # a feature terminated it already
            return
        self.emit("PLACED", order.name, order.units())
        for f in self.features:
            f.on_placed(order)

    def allocation_step(self):
        orders = self.policy.rank([o for o in self.orders if self.takes_part(o)])
        for f in self.features:
            orders = f.order_order(orders)
        orders = sorted(orders, key=lambda o: [f.order_first(o) for f in self.features])
        if any(f.allocation_instead(orders) for f in self.features):
            return
        for order in orders:
            if not self.takes_part(order):
                continue
            if not any(f.allocate_instead(order) for f in self.features):
                self.allocate(order)
            for f in self.features:
                f.on_allocated(order)

    def allocate(self, order):
        lines = [line for line in order.lines if line.need() > 0]
        for f in self.features:
            lines = f.line_order(order, lines)
        fill = self.spec["fill"]
        if fill == "ORDER":
            if all(self.available(line) >= line.need() for line in lines):
                for line in lines:
                    self.take(line, line.need())
            return
        for line in lines:
            if fill == "LINE":
                if self.available(line) >= line.need():
                    self.take(line, line.need())
            else:  # PARTIAL
                self.take(line, line.need())

    def picking_step(self):
        pickers = list(self.pickers)
        for f in self.features:
            pickers = f.picker_order(pickers)
        for picker in pickers:
            if picker.state != IDLE or not all(f.takes_tasks(picker) for f in self.features):
                continue
            task = self.next_task(picker)
            if any(f.work_instead(picker, task) for f in self.features):
                continue
            if task is not None:
                self.start(picker, task)

    def next_task(self, picker):
        tasks = sorted((task for task in self.waiting_tasks() if all(f.can_take(picker, task) for f in self.features)),
                       key=lambda task: self.task_key(picker, task))
        for f in self.features:
            tasks = f.task_order(tasks, picker)
        tasks = sorted(tasks, key=lambda task: [f.task_first(task) for f in self.features])
        return tasks[0] if tasks else None

    def shipping_step(self):
        orders = list(self.orders)
        for f in self.features:
            orders = f.ship_order(orders)
        for order in orders:
            if order.state != OPEN or order.picked() == 0:
                continue
            if self.spec["ship"] == "COMPLETE" and (order.need() > 0 or order.alloc() > 0):
                continue
            if not all(f.can_ship(order) for f in self.features):
                continue
            units = {line: line.picked for line in order.lines if line.picked > 0}
            for f in self.features:
                units = f.ship_units(order, units)
            if units and not any(f.ship_instead(order, units) for f in self.features):
                self.ship(order, units)

    def tally_step(self):
        for order in self.orders:
            if order.state == OPEN and order.need() > 0:
                order.wait += 1
        for picker in self.pickers:
            if picker.state == BUSY:
                picker.busy += 1

    def steps(self, name):
        for f in self.features:
            f.on_step(name)

    def step(self, name, fn):
        if any(f.skips_step(name) for f in self.features):
            return
        for f in self.features:
            f.before_step(name)
        fn()
        self.steps(name)

    def run(self, lines):
        self.commands = [parse_line(line) for line in lines if line.strip()]
        self.end = max(int(fields["at"]) for name, fields in self.commands if name == "END")
        while True:
            self.steps("START")
            if self.t >= self.end:
                break
            self.step("COMPLETION", self.completion_step)
            self.step("COMMANDS", self.command_step)
            middle = [("ALLOCATION", self.allocation_step), ("PICKING", self.picking_step)]
            for name, fn in (middle[::-1] if self.spec["pick_first"] else middle):
                self.step(name, fn)
            self.step("SHIPPING", self.shipping_step)
            self.step("TALLY", self.tally_step)
            self.t += 1
        return self.events + self.report()

    def report(self):
        lines = [f"END {self.t}"]
        for o in self.orders:
            fields = [o.name, o.state, o.shipped(), o.units(), "-" if o.finish is None else o.finish, o.wait]
            for f in self.features:
                fields += list(f.order_fields(o))
            lines.append(" ".join(str(x) for x in ["ORDER"] + fields))
        for item in sorted(self.items):
            lots = self.lots_of(item)
            need = sum(line.need() for o in self.open_orders() for line in o.lines if line.item == item)
            fields = [item, sum(lot.qty for lot in lots), sum(lot.reserved for lot in lots), need]
            for f in self.features:
                fields += list(f.item_fields(item))
            lines.append(" ".join(str(x) for x in ["ITEM"] + fields))
        for p in self.pickers:
            fields = [p.name, p.done, p.busy]
            for f in self.features:
                fields += list(f.picker_fields(p))
            lines.append(" ".join(str(x) for x in ["PICKER"] + fields))
        for f in self.features:
            lines += list(f.report())
        return lines


def run_workload(spec, lines, lenient=False):
    """The output lines of the simulator on a workload, for a spec in its plain-dict form."""
    return Simulator(spec, lenient).run(lines)


def main():
    spec = json.loads(open(sys.argv[1]).read())
    lines = open(sys.argv[2]).read().splitlines()
    sys.stdout.write("\n".join(run_workload(spec, lines)) + "\n")
