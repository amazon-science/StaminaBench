"""The simulator side of an optional feature.

The core calls every feature of the spec at fixed points, in registry order (engine/features/__init__.py), which is
also the order of their sections in the specification. A feature overrides only the hooks it needs and keeps its
own state, keyed by order, line, lot, task or picker, instead of adding attributes to the core's objects.
"""


class Feature:
    NAME = ""
    COMMANDS = ()  # names of the workload commands the feature adds
    ORDER_KEYS = ()  # keys the feature adds to ORDER commands
    RECEIVE_KEYS = ()  # keys the feature adds to RECEIVE commands
    POLICIES = ()  # names of the allocation policies the feature adds
    LOT_POLICIES = ()  # names of the lot policies the feature adds

    def __init__(self, sim, params):
        self.sim = sim
        self.params = params  # key -> value

    # Workload
    def order_lines(self, lines):
        """The (item, units) lines of the order that an ORDER command creates, from `lines`, their list after the
        key `lines` and the features before."""
        return lines

    def on_order(self, order, fields):
        """An ORDER command created `order`, before its PLACED event; `fields` holds the command's keys."""

    def on_placed(self, order):
        """`order` was placed, after its PLACED event."""

    def uncut_units(self, line):
        """The units of `line` that no task holds and that are not needed, which a cut of its units ordered (amend)
        may not take, such as units on the way from the supplier (dropship)."""
        return 0

    def on_new_lot(self, lot):
        """`lot` was created, by a RECEIVE command or by a feature (sim.new_lot), before any event about it."""

    def receive_units(self, fields, units):
        """The units of the lot that a RECEIVE command is about to create, from `units`, their number after the core
        (`qty`) and the features before; the command creates no lot when they are 0."""
        return units

    def on_receive(self, lot, fields):
        """A RECEIVE command created `lot`, after its RECEIVE event; `fields` holds the command's keys."""

    def command(self, name, fields):
        """Process one of the feature's own commands."""
        raise NotImplementedError

    def before_command(self, name, fields):
        """A command of a feature (not ORDER or RECEIVE) is about to take effect, before its owner processes it."""

    # Allocation
    def rank(self, orders):
        """For a feature policy: the orders that take part in the allocation step, in the order in which they are
        allocated."""
        raise NotImplementedError

    def lot_rank(self, lots, line):
        """For a feature lot policy: the lots that `line` can take units from, in the order in which it takes
        them."""
        raise NotImplementedError

    def takes_part(self, order):
        """Whether the open `order`, which needs units, takes part in the allocation step."""
        return True

    def order_order(self, orders):
        """The orders of the allocation step in the order in which they are allocated, from their order after the
        policy and the features before."""
        return orders

    def order_first(self, order):
        """A sort key of `order` that comes on top of the allocation policy and of every order_order: after them, the
        orders of the allocation step are sorted by the keys of all the features, in registry order, with a stable
        sort. The default, 0, keeps the order."""
        return 0

    def line_order(self, order, lines):
        """The lines of `order` that need units, in the order in which they are allocated, from their order after
        the core (line order) and the features before."""
        return lines

    def usable(self, lot, line):
        """Whether `line` can take units from `lot`, which holds free units of its item."""
        return True

    def offer(self, lot, line, units):
        """The number of units that `line` can take from `lot`, from `units`, their number after the core (the free
        units of the lot) and the features before."""
        return units

    def taking_lots(self, line, lots):
        """The lots that `line` takes units from, from `lots`: the lots it can take units from (usable, in the order
        of the lot policy) after the features before. The units that the line can take are what these lots offer."""
        return lots

    def line_units(self, line, units):
        """The units that `line` can take in all (sim.available), from `units`, their number after the core (the sum
        of what its taking lots offer it) and the features before."""
        return units

    def allocate_instead(self, order):
        """`order` is about to be allocated. Return True when the feature allocates it instead (the core then does
        nothing for it)."""
        return False

    def allocation_instead(self, orders):
        """The allocation step is about to allocate `orders`, the orders that take part in the order of the step
        (after rank, order_order and order_first). Return True when the feature allocates the whole step instead
        (the core then allocates no order in this step); the feature then calls the on_allocated hooks itself."""
        return False

    def on_allocated(self, order):
        """The allocation step allocated `order` (the core, or a feature instead), after its ALLOC events."""

    def task_parts(self, line, lot, parts):
        """The units of the tasks that are created when `line` takes free units of `lot` (sim.new_task), one task
        per element, in order, from `parts`, their list after the core (one element: all the units) and the features
        before."""
        return parts

    def on_alloc(self, task):
        """An allocation created `task`, after its ALLOC event."""

    # Picking
    def picker_order(self, pickers):
        """The pickers in the order in which the picking step takes them, from their order after the core (picker
        order) and the features before."""
        return pickers

    def task_key(self, picker, task, key):
        """The sort key of the waiting `task` in the task order of `picker`, from `key`, its key after the core (the
        core task order) and the features before. The core sorts the tasks that the picker can take by it; task_order
        and task_first come on top of it."""
        return key

    def task_order(self, tasks, picker):
        """The waiting tasks that `picker` can take, in the order in which it considers them, from their order
        after the core and the features before."""
        return tasks

    def task_first(self, task):
        """A sort key of the waiting `task` that comes on top of the core task order and of every task_order: after
        them, the tasks that a picker can take are sorted by the keys of all the features, in registry order, with a
        stable sort. The default, 0, keeps the order."""
        return 0

    def can_take(self, picker, task):
        """Whether the idle `picker` can take the waiting `task`."""
        return True

    def takes_tasks(self, picker):
        """Whether the idle `picker` takes a task in this picking step."""
        return True

    def work_instead(self, picker, task):
        """The idle `picker`, which takes tasks in this picking step, found `task` (None when it found none). Return
        True when the feature gives the picker other work instead (the core then does not start `task`)."""
        return False

    def pick_ticks(self, picker, task, ticks):
        """The ticks that `picker` takes to pick `task`, from `ticks`, their number after the core and the features
        before; asked when the picker begins the task."""
        return ticks

    def stands_still(self, picker):
        """Whether the remaining ticks of the busy `picker` stand still in this completion step: they do not go
        down, and no feature's completion_instead is asked for it."""
        return False

    def completion_instead(self, picker):
        """The completion step reaches the busy `picker`. Return True when the feature handles the picker in this
        step instead of the core (its remaining ticks then do not go down)."""
        return False

    def on_pick(self, picker, task):
        """`picker` began `task`, after its PICK event."""

    def on_task_picked(self, task):
        """A picker finished `task`, after its PICKED event: every task that is finished, also each task of a
        batch (see batching)."""

    def on_picked(self, picker, task):
        """`picker` finished its task `task` (with batching: the last task of its batch) and is idle, after the
        on_task_picked hooks of that task."""

    def on_drop(self, task, was):
        """`task` was dropped; `was` is its state before (WAITING or PICKING)."""

    def on_requeue(self, picker, task):
        """`picker` stopped picking `task`, which waits in the task queue again (sim.requeue)."""

    # Shipping
    def can_ship(self, order):
        """Whether the open `order`, which the core would ship in this shipping step, ships."""
        return True

    def ship_units(self, order, units):
        """The units of picked lines that `order` ships, from `units` ({line: units}), after the core and the
        features before."""
        return units

    def ship_order(self, orders):
        """The orders in the order in which the shipping step takes them, from their order after the core (order
        number) and the features before."""
        return orders

    def ship_instead(self, order, units):
        """`order` is about to ship `units` ({line: units}, not empty), after can_ship and ship_units. Return True
        when the feature keeps it from shipping in this step instead (the core then does not ship it, and the
        features after this one are not asked)."""
        return False

    def on_ship(self, order, units):
        """`order` shipped `units` units, after its SHIP event (before it terminates when nothing is left)."""

    def on_terminate(self, order):
        """`order` terminated (its state is set)."""

    # Ticks
    def skips_step(self, step):
        """Whether the step `step` (COMPLETION, COMMANDS, ALLOCATION, PICKING, SHIPPING, TALLY) does not take place
        at this tick: the core does not run it, and no feature's before_step or on_step is called for it."""
        return False

    def before_step(self, step):
        """A step of the tick begins: COMPLETION, COMMANDS, ALLOCATION, PICKING, SHIPPING, TALLY."""

    def on_step(self, step):
        """A step of the tick ends: START (before the end check), COMPLETION, COMMANDS, ALLOCATION, PICKING,
        SHIPPING, TALLY."""

    # Report
    def order_fields(self, order):
        return ()

    def item_fields(self, item):
        return ()

    def picker_fields(self, picker):
        return ()

    def report(self):
        return ()
