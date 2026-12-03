"""Spec -> the natural-language specification, as an ordered list of sections.

The core sections come first, in a fixed order, then one section per feature in registry order. Features extend the
core sections through the hooks of FeatureDef. A turn message gives the full new text of every section whose text
changed (changes.describe_turn), so every rule lives in exactly one section and no section quotes another.
"""

from typing import List, Tuple

from staminabench.benchmarks.warehouse_sim.engine.core_names import FEATURE_TERMINALS
from staminabench.benchmarks.warehouse_sim.features import active, lot_policy_owner, policy_owner
from staminabench.benchmarks.warehouse_sim.spec import CORE_LOT_POLICIES, CORE_POLICIES, WarehouseSpec
from staminabench.benchmarks.warehouse_sim.texts import (and_list, lot_kinds_text, quoted, ticks_text,  # noqa: F401
                                                         units_text)

NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four"}


def intro(spec: WarehouseSpec) -> str:
    return (f"# The warehouse {spec.title}\n\n"
            f"You are building the simulator of {spec.title}, a warehouse that receives lots of stock, takes orders, "
            "allocates its stock to the orders, has its pickers pick the allocated units and ships the orders. The "
            "simulator is a command-line program. It reads a workload file, simulates the warehouse tick by tick, "
            "and writes an event log followed by an end-of-run report to standard output. All times and amounts are "
            "integers. Every rule below is part of the specification and is tested.")


def notes_of(spec: WarehouseSpec, step: str) -> List[str]:
    """The notes of the features on a step, in registry order, but for a note that begins with "First," (a hook that
    runs before the step), which comes before the others."""
    notes = [n for d, p in active(spec) for n in d.step_notes(spec, p).get(step, [])]
    return sorted(notes, key=lambda n: not n.startswith("First,"))


def joined(text: str, notes: List[str]) -> str:
    return " ".join([text] + notes)


def numbered(items: List[str]) -> str:
    return "\n".join(f"{n}. {item}" for n, item in enumerate(items, 1))


def collect(spec: WarehouseSpec, hook: str) -> List[str]:
    return [s for d, p in active(spec) for s in getattr(d, hook)(spec, p)]


def restricts(spec: WarehouseSpec, flag: str) -> bool:
    return any(getattr(d, flag) for d, _ in active(spec))


# ----------------------------------------------------------------------
# Core sections
# ----------------------------------------------------------------------

def warehouse(spec: WarehouseSpec) -> str:
    names = list(spec.picker_names())
    pickers = (f"one picker, {names[0]}" if len(names) == 1 else
               f"{NUMBER_WORDS[len(names)]} pickers, {and_list(names)}, and the picker order is {', '.join(names)}")
    return (f"The warehouse stocks items, each named by a word of lowercase letters. It has {pickers}. At tick 0 "
            "the warehouse holds no stock and no order, and every picker is idle.\n\n"
            "Time is counted in ticks, numbered from 0. Tick t is the time from t to t+1. Amounts of stock are "
            "counted in units. A name comes before another in alphabetical order when, at the first position where "
            "they differ, its letter comes earlier in the alphabet, or when it is the shorter one and the other "
            "name starts with it.")


def workload(spec: WarehouseSpec) -> str:
    rkeys = collect(spec, "receive_keys")
    okeys = collect(spec, "order_keys")
    receive = ("`RECEIVE at=<tick> item=<item> qty=<units>" + "".join(f" [{s}]" for s, _ in rkeys)
               + "`: a lot of `qty` units of the item arrives (see Stock).")
    order = ("`ORDER at=<tick> name=<order> prio=<prio> lines=<lines>" + "".join(f" [{s}]" for s, _ in okeys)
             + "`: an order is placed (see Orders). `lines` is a list of lines separated by commas, without spaces, "
               "each `<item>:<units>`, the item and the number of units ordered, for example `lines=bolt:4,gear:2`.")
    end = "`END at=<tick>`: the simulation ends at that tick (see Ticks)."
    bullets = [receive, order] + collect(spec, "commands") + [end]
    return "\n".join([
        "Each line of the workload file is one command, and the file has no blank lines. A line consists of tokens "
        "separated by single spaces. The first token is the command name, and every other token is a `key=value` "
        "pair. The pairs can come in any order. Numeric values are non-negative integers written in decimal, "
        "without leading zeros. Every command has the key `at`, the tick at which it takes effect. The lines are "
        "sorted by `at`, and lines with the same `at` take effect in file order (see Ticks).",
        "",
        *[f"- {b}" for b in bullets],
        "",
        " ".join([
            "Workload files are well formed. Every command has the keys shown without brackets. Item names and order "
            "names are words of lowercase letters, and no two ORDER commands have the same name. The `qty` of a "
            "RECEIVE command is 1 or more. The `prio` of an ORDER command is 1, 2 or 3. An order has 1 to 3 lines, "
            "their items differ, and each line orders 1 unit or more. The last line of the file is the END command, "
            "and its `at` is larger than the `at` of every other command."]
            + [s for _, s in rkeys] + [s for _, s in okeys] + collect(spec, "workload_notes")),
    ])


def output(spec: WarehouseSpec) -> str:
    rows = [
        ("RECEIVE", "lot, item, units", "The lot arrived with the units of the item."),
        ("PLACED", "order, units", "The order was placed. The units are the units of all its lines."),
        ("ALLOC", "task, order, item, units, lot", "A line of the order took the units of the item from the lot. The "
                                                   "task is the pick task of those units."),
        ("PICK", "picker, task", "The picker began to pick the task."),
        ("PICKED", "picker, task", "The picker finished picking the task."),
        ("SHIP", "order, units, rest", "The order shipped the units. The rest is the number of its units that it has "
                                       "not shipped yet."),
    ]
    for e in collect(spec, "events"):
        if all(r[0] != e[0] for r in rows):  # several features can write one event
            rows.append(tuple(e))
    table = "\n".join(f"| `{name}` | {fields} | {meaning} |" for name, fields, meaning in rows)
    return "\n".join([
        "The simulator writes one line per event to standard output, in the order in which the events happen. An "
        "event line starts with the tick at which the event happened, followed by the event name and its fields, "
        "all separated by single spaces. An order and an item are written as their names, a lot as `L` followed by "
        "its number, such as `L3`, a task as `T` followed by its number, such as `T12`, and a picker as its name, "
        "such as `P2`. After the events, the simulator writes the end-of-run report (see Report). Nothing else is "
        "written.",
        "",
        "| Event | Fields | Meaning |",
        "|---|---|---|",
        table,
        "",
        "For example, `7 PICK P2 T4` says that picker P2 began to pick task T4 at tick 7.",
    ])


def terminal_states(spec: WarehouseSpec) -> List[str]:
    states = [s for s, _ in collect(spec, "states")]
    return ["`SHIPPED`"] + [f"`{s}`" for s in FEATURE_TERMINALS if s in states]


def orders(spec: WarehouseSpec) -> str:
    states = [("OPEN", "it has units that it has not shipped"), ("SHIPPED", "it shipped all its units")]
    for name, meaning in collect(spec, "states"):
        names = [n for n, _ in states]
        if name not in names:
            states.append((name, meaning))
        elif meaning not in states[names.index(name)][1]:  # two features end orders in one state
            states[names.index(name)] = (name, states[names.index(name)][1] + ", or " + meaning)
    cleanups = collect(spec, "termination")
    text = [
        "An order has a name, a priority and lines, which it gets from its ORDER command. Its priority is the value "
        "of `prio`: 1 is the most urgent, then 2, then 3. Orders are numbered in the order in which they are "
        "created: the first order of the run is order 1, the next one order 2, and so on. A line of an order has an "
        "item and a number of units, the units ordered. The lines of an order keep the order of the key `lines`, "
        "which is their line order. The units of an order are the sum of the units of its lines.",
        "",
        "At every moment after it is created, an order is in one of these states:",
        "",
        *[f"- `{s}`: {meaning}." for s, meaning in states],
        "",
        f"An order terminates when it enters the state {and_list(terminal_states(spec), 'or')}. A terminated order "
        "never takes part in an allocation step or a shipping step again. The tick of the step in which an order "
        "terminates is its finish tick.",
        "",
        " ".join([
            "When an ORDER command takes effect, its order is created in the state `OPEN` and the simulator writes "
            "`PLACED <order> <units>`. Each unit of a line of an order that has not terminated is at every moment "
            "needed, allocated, picked or shipped. "
            "When the order is created, every unit of every line is needed. An allocation turns needed units into "
            "allocated units (see Allocation), a picker that finishes a task turns the task's allocated units into "
            "picked units (see Picking), and the shipping step turns picked units into shipped units (see "
            "Shipping). The need of a line is the number of its needed units, and the need of an order is the sum of "
            "the needs of its lines. The allocated, picked and shipped units of an order are those of all its "
            "lines."] + collect(spec, "order_rules")),
    ]
    if cleanups:
        text += ["", "When an order terminates in a state other than `SHIPPED`, these things happen after its "
                     "termination event, in this order:", "", numbered(cleanups)]
    return "\n".join(text)


def stock(spec: WarehouseSpec) -> str:
    return " ".join([
        "The stock of the warehouse is held in lots. When a RECEIVE command takes effect, a new lot of its item is "
        "created with `qty` units on hand, and the simulator writes `RECEIVE <lot> <item> <units>`. Lots are "
        "numbered in the order in which they are created, from 1, whatever their items: the first lot of the run "
        "is L1. A lot keeps its number and its item for the whole run. The lots of an item are the lots of that "
        "item.",
        "A lot has units on hand and reserved units. Its reserved units are the units of its tasks that are waiting "
        "or being picked (see Picking), and its free units are its units on hand minus its reserved units. An "
        "allocation reserves free units of a lot; when a picker finishes a task, the task's units leave the lot: "
        "they are taken off both its units on hand and its reserved units. A lot whose units on hand reach 0 stays a "
        "lot of its item, with no units."] + collect(spec, "stock_rules"))


def core_policy_text(spec: WarehouseSpec) -> str:
    if spec.policy == "FIFO":
        return "The allocation policy is `FIFO`: the orders are ranked by their numbers, the smallest first."
    if spec.policy == "PRIORITY":
        return ("The allocation policy is `PRIORITY`: the orders are ranked by priority, the orders of priority 1 "
                "first, then those of priority 2, then those of priority 3, and orders of equal priority by their "
                "numbers, the smallest first.")
    return ("The allocation policy is `SMALLEST`: the orders are ranked by their need at the start of the step, the "
            "smallest first, and orders of equal need by their numbers, the smallest first.")


def core_lot_policy_text(spec: WarehouseSpec) -> str:
    if spec.lots == "FIFO":
        return ("The lot policy is `FIFO`: a line takes units from the lots of its item in the order of their "
                "numbers, the smallest first.")
    return ("The lot policy is `LIFO`: a line takes units from the lots of its item in the order of their numbers, "
            "the largest first.")


def fill_text(spec: WarehouseSpec) -> str:
    if spec.fill == "PARTIAL":
        return ("The fill rule is `PARTIAL`: each of these lines in turn takes as many units as it can, up to its "
                "need. A line that can take fewer units than its need takes those it can, and its other units stay "
                "needed.")
    if spec.fill == "LINE":
        return ("The fill rule is `LINE`: each of these lines in turn takes units only when it can take its whole "
                "need. Then it takes its whole need; otherwise it takes nothing in this step, and the next line is "
                "allocated.")
    return ("The fill rule is `ORDER`: the order takes units only when every one of these lines can take its whole "
            "need. Then each of these lines in turn takes its whole need; otherwise no line of the order takes "
            "anything in this step.")


def allocation(spec: WarehouseSpec) -> str:
    if spec.policy in CORE_POLICIES:
        policy = core_policy_text(spec)
    else:
        d = policy_owner(spec)
        policy = d.policy_text(spec, spec.params(d.NAME))
    if spec.lots in CORE_LOT_POLICIES:
        lots = core_lot_policy_text(spec)
    else:
        d = lot_policy_owner(spec)
        lots = d.lot_policy_text(spec, spec.params(d.NAME))
    kept = (", and that no rule of another section keeps out of the step" if restricts(spec, "RESTRICTS_ORDERS")
            else "")
    head = " ".join([
        "In the allocation step, the simulator allocates stock to the orders. The orders that take part are the "
        f"orders in the state `OPEN` whose need is 1 or more{kept}. The simulator ranks them by the allocation "
        "policy at the start of the step and allocates them one by one in that order. The allocation of an order "
        "counts for the orders after it in the same step: they find the lots as that allocation left them."]
        + collect(spec, "alloc_rules"))
    can = ("the lots of its item that have free units and that it may use" if restricts(spec, "RESTRICTS_LOTS")
           else "the lots of its item that have free units")
    offer = (" Each such lot offers the line its free units, unless a rule below says that it offers fewer."
             + lot_kinds_text(spec) if restricts(spec, "RESTRICTS_LOTS")
             else " Each such lot offers the line its free units.")
    taking = " ".join([
        f"The lots that a line can take units from are {can}.{offer} The units that a line can take are the sum of "
        "the units that these lots offer it. When a line takes a number of units, it takes them lot by lot in the "
        "order of the lot policy: from each lot, as many as the lot offers, until it has taken them all. Each time "
        "a line takes units from a lot, a new task is created for those units: tasks are numbered in the order in "
        "which they are created, from 1, and the simulator writes `ALLOC <task> <order> <item> <units> <lot>`; the "
        "units become reserved units of the lot and allocated units of the line, and the task waits in the task "
        "queue (see Picking).", lots] + collect(spec, "lot_rules"))
    order = "in the order given above" if restricts(spec, "ORDERS_LINES") else "in line order"
    fill = (f"To allocate an order, the simulator takes its lines whose need is 1 or more, {order}. "
            + fill_text(spec))
    return "\n\n".join([head, policy, fill, taking])


def picker_states(spec: WarehouseSpec) -> List[Tuple[str, str]]:
    states = [("IDLE", "it has no task"), ("BUSY", "it picks a task")]
    for state in collect(spec, "picker_states"):
        if state not in states:
            states.append(state)
    return states


def task_order_text(spec: WarehouseSpec) -> str:
    if spec.tasks == "FIFO":
        return "The task order is `FIFO`: tasks are taken in the order of their numbers, the smallest first."
    return ("The task order is `ORDER`: tasks are taken in the order of the numbers of their orders, the smallest "
            "first, and the tasks of one order in the order of their numbers, the smallest first.")


def picking(spec: WarehouseSpec) -> str:
    states = picker_states(spec)
    let = (", that the rules of other sections let take a task" if restricts(spec, "RESTRICTS_PICKERS") else "")
    can = " that it can take" if restricts(spec, "RESTRICTS_PICKERS") else ""
    begin = " ".join([
        "A task holds units of one line of an order, all taken from one lot. A task is waiting from its creation "
        "until a picker begins it, and again whenever a rule of another section makes it wait again; the waiting "
        "tasks form the task queue. In the picking step, for each picker "
        f"in picker order that is `IDLE`{let}, when the task queue holds a task{can}, the picker takes the first "
        "such task in the task order: the simulator writes `PICK <picker> <task>`, the task leaves the task queue "
        f"and is being picked by the picker, and the picker becomes `BUSY` with {ticks_text(spec.pick_ticks)} "
        "remaining.", task_order_text(spec)] + collect(spec, "task_rules"))
    finish = " ".join([
        "In the completion step, the remaining ticks of every `BUSY` picker go down by 1, one picker after another "
        "in picker order, and a picker whose remaining ticks reach 0 finishes its task: the simulator writes "
        "`PICKED <picker> <task>`, the task's units leave its lot (see Stock) and become picked units of its "
        "line, and the picker becomes `IDLE`. A task that a picker begins at tick t with k remaining ticks is "
        "finished in the completion step of tick t + k."] + collect(spec, "pick_rules"))
    return "\n".join([
        "At every moment, a picker is in one of these states:",
        "",
        *[f"- `{s}`: {meaning}." for s, meaning in states],
        "",
        begin,
        "",
        finish,
    ])


def shipping(spec: WarehouseSpec) -> str:
    if spec.ship == "COMPLETE":
        when = ("The shipping rule is `COMPLETE`: an order ships when all its units that it has not shipped are "
                "picked, that is, when its need is 0, it has no allocated unit and it has picked units. It then "
                "ships all its picked units.")
    else:
        when = ("The shipping rule is `PARTIAL`: an order ships whenever it has picked units, and it ships all its "
                "picked units, even when other units of the order are still needed or allocated.")
    kept = (" that no rule of another section keeps from shipping" if restricts(spec, "RESTRICTS_SHIPPING") else "")
    taken = next((s for s in (d.ship_order_text(spec, p) for d, p in active(spec)) if s),
                 "in the order of their numbers, the smallest first")
    return " ".join([
        f"In the shipping step, the simulator takes the orders in the state `OPEN` {taken}, and ships each order "
        f"that the shipping rule lets ship{kept}.", when,
        "When an order ships, its units that it ships become shipped units, and the simulator writes `SHIP <order> "
        "<units> <rest>`, with the number of units it shipped and the number of its units that it has not shipped "
        "yet. When the rest is 0, the order enters the state `SHIPPED`."] + collect(spec, "ship_rules"))


def ticks(spec: WarehouseSpec) -> str:
    end = joined(
        "End check. When t is the `at` of the END command, the simulation ends: the simulator writes the report "
        "(see Report), and the steps below do not happen.", notes_of(spec, "END"))
    completion = joined("Completion. The remaining ticks of the busy pickers go down, and pickers finish their "
                        "tasks (see Picking).", notes_of(spec, "COMPLETION"))
    commands = joined("Commands. The commands with `at=t` take effect, in file order.", notes_of(spec, "COMMANDS"))
    alloc = joined("Allocation. Stock is allocated to the orders (see Allocation).", notes_of(spec, "ALLOCATION"))
    pick = joined("Picking. Idle pickers begin tasks (see Picking).", notes_of(spec, "PICKING"))
    ship = joined("Shipping. Orders ship (see Shipping).", notes_of(spec, "SHIPPING"))
    tally = joined("Tally. The wait of every order in the state `OPEN` whose need is 1 or more grows by 1, and the "
                   "busy ticks of every `BUSY` picker grow by 1.", notes_of(spec, "TALLY"))
    middle = [pick, alloc] if spec.pick_first else [alloc, pick]
    steps = [end, completion, commands] + middle + [ship, tally]
    start = notes_of(spec, "START")
    head = ("The simulation runs tick by tick, from tick 0. At the start of tick t, the simulator takes these steps "
            "in order. Every event of a step is written with tick t.")
    if start:
        head += " " + " ".join(start)
    if len(start) > 1:
        head += (" When several of the things that these sentences describe happen at tick t, they happen one after "
                 "another, in the order of the sentences.")
    return "\n".join([head, ""] + [f"{n}. {s}" for n, s in enumerate(steps, 1)])


def field_names(fields: List[str]) -> str:
    return "".join(f" <{f.split(' ', 1)[0].strip('`<>')}>" for f in fields)


def field_text(fields: List[str]) -> str:
    return (" " + " ".join(f"The field {f}." for f in fields)) if fields else ""


def report(spec: WarehouseSpec) -> str:
    ofields = collect(spec, "order_report_fields")
    ifields = collect(spec, "item_report_fields")
    pfields = collect(spec, "picker_report_fields")
    lines = [
        "`END <t>`, where t is the tick at which the simulation ended.",
        f"A line per order, in the order of their numbers: `ORDER <name> <state> <shipped> <units> <finish> "
        f"<wait>{field_names(ofields)}`. The state is the state of the order at the end, shipped is the number of "
        "its shipped units and units the number of its units. The finish is its finish tick, or `-` when it has "
        "not terminated. The wait is the number of tally steps in which it was `OPEN` with a need of 1 or more."
        + field_text(ofields),
        "A line per item that a RECEIVE or ORDER command named, in alphabetical order: `ITEM <item> <onhand> "
        f"<reserved> <need>{field_names(ifields)}`, where onhand and reserved are the units on hand and the reserved "
        "units of all the lots of the item, and need is the sum of the needs of the lines of that item in the "
        "orders in the state `OPEN`." + field_text(ifields),
        f"A line per picker, in picker order: `PICKER <name> <tasks> <busy>{field_names(pfields)}`, where tasks is "
        "the number of tasks it finished and busy is its busy ticks." + field_text(pfields),
    ] + collect(spec, "report_lines")
    return "\n".join(["After the last event, the simulator writes the report, with these lines in this order:", ""]
                     + [f"{n}. {line}" for n, line in enumerate(lines, 1)])


CORE_SECTIONS = (
    ("Warehouse", warehouse),
    ("Workload file", workload),
    ("Output", output),
    ("Orders", orders),
    ("Stock", stock),
    ("Allocation", allocation),
    ("Picking", picking),
    ("Shipping", shipping),
    ("Ticks", ticks),
    ("Report", report),
)


def spec_sections(spec: WarehouseSpec) -> List[Tuple[str, str]]:
    """(title, body) of every section, in order."""
    sections = [(title, fn(spec)) for title, fn in CORE_SECTIONS]
    sections += [(d.TITLE, d.section(spec, p)) for d, p in active(spec)]
    return sections


def render_section(title: str, body: str) -> str:
    return f"## {title}\n\n{body}"


def describe_spec(spec: WarehouseSpec) -> str:
    return "\n\n".join([intro(spec)] + [render_section(t, b) for t, b in spec_sections(spec)]) + "\n"
