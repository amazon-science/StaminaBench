"""Snapshots (see engine/features/snapshot.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange

WHENS = ("COMMAND", "SHIPPING")
SHOWS = ("TASKS", "ORDERS")
LOTS = ("ONHAND", "FREE")
LOT_UNITS = {"ONHAND": "units on hand", "FREE": "free units"}


def when_text(p) -> str:
    if p["when"] == "COMMAND":
        return ("A snapshot is written when its command takes effect, in the commands step at the command's place in "
                "file order, and it shows the warehouse as it is at that moment: after the completion step of the "
                "tick and after the commands before it in file order, and before the allocation and picking steps of "
                "the tick. So the remaining ticks of the busy pickers have already gone down in the completion step "
                "of the tick, and the commands after it in file order have not taken effect yet.")
    return ("A snapshot is not written when its command takes effect but at the end of the shipping step of the tick "
            "of the command, after every order that ships at that tick has shipped and before the tally step, and "
            "it shows the warehouse as it is at that moment, after every command, the allocation step and the "
            "picking step of the tick. When several SNAPSHOT commands have the same tick, their snapshots are "
            "written one after another, all at that moment, and they show the same warehouse.")


def task_order_text(spec) -> str:
    if spec.tasks == "FIFO":
        return "in the order of their numbers, the smallest first"
    return ("in the order of the numbers of their orders, the smallest first, and the tasks of one order in the order "
            "of their numbers, the smallest first")


def middle_text(spec, p) -> str:
    if p["show"] == "TASKS":
        return (f"Then, for each waiting task, {task_order_text(spec)}, `QUEUE <task> <order> <item> <units> <lot>`: "
                "its order, the item of its line, its units and the lot that it takes them from. A task that is being "
                "picked, finished or dropped gets no line.")
    return ("Then, for each order in the state `OPEN`, in the order of their numbers, the smallest first, `NEEDS "
            "<order> <need> <allocated> <picked> <shipped>`: its need and its allocated, picked and shipped units, "
            "also when its need is 0. An order in any other state gets no line.")


def meetings_text(spec, p) -> str:
    notes = []
    if spec.has("expiry"):
        notes.append(f"An expired lot gets a `STOCK` line like any other lot when it has {LOT_UNITS[p['lots']]}, "
                     "although it offers no unit to any line (see Expiry).")
    if spec.has("cancel") and spec.param("cancel", "picking") == "FINISH":
        notes.append("A task of a cancelled order that is still being picked is the task of its `BUSY` picker in "
                     "its `WORKER` line (see Cancellations).")
    if spec.has("batching"):
        notes.append("A `BUSY` picker that picks a batch has one `WORKER` line, whose task is the first task of its "
                     "batch, and whose remaining ticks are those of the whole batch (see Batching).")
    if spec.has("putaway"):
        queue = ("A putaway task gets no `QUEUE` line, as it is not in the task queue, and a"
                 if p["show"] == "TASKS" else "A")
        notes.append(f"{queue} `STORING` picker has the task `-` and 0 remaining ticks, whatever its putaway "
                     "(see Putaway).")
    if spec.has("breaks"):
        notes.append("A picker that is `AWAY` has the task `-` and 0 remaining ticks"
                     + (", and a picker whose break is pending is `BUSY` until it finishes its task (see Breaks)."
                        if spec.param("breaks", "mode") == "AFTER" else " (see Breaks)."))
    return " ".join(notes)


class SnapshotDef(FeatureDef):
    NAME = "snapshot"
    TITLE = "Snapshots"
    ADDED = "The new command SNAPSHOT writes a snapshot of the lots, the tasks or orders and the pickers"

    def sample_params(self, spec, rnd):
        return {"when": rnd.choice(WHENS), "show": rnd.choice(SHOWS), "lots": rnd.choice(LOTS)}

    def param_changes(self, spec, p, rnd):
        when = "SHIPPING" if p["when"] == "COMMAND" else "COMMAND"
        show = "ORDERS" if p["show"] == "TASKS" else "TASKS"
        lots = "FREE" if p["lots"] == "ONHAND" else "ONHAND"
        return [
            ParamChange("when", when,
                        "Snapshots are now written at the end of the shipping step of their tick, instead of when "
                        "their SNAPSHOT command takes effect" if when == "SHIPPING" else
                        "Snapshots are now written when their SNAPSHOT command takes effect, instead of at the end of "
                        "the shipping step of their tick"),
            ParamChange("show", show,
                        "The middle part of a snapshot now lists the open orders with their units, instead of the "
                        "waiting tasks" if show == "ORDERS" else
                        "The middle part of a snapshot now lists the waiting tasks, instead of the open orders"),
            ParamChange("lots", lots,
                        f"The `STOCK` lines of a snapshot now list the lots that have {LOT_UNITS[lots]}, instead of "
                        f"those that have {LOT_UNITS[p['lots']]}"),
        ]

    def section(self, spec, p):
        lines = ("A snapshot consists of these lines, which are events of the tick and are written one after "
                 "another, in this order. First `SNAPSHOT <n>`, where n is the number of the snapshot. Then, for each "
                 f"lot that has {LOT_UNITS[p['lots']]} at that moment, in the order of the lot numbers, the smallest "
                 "first, `STOCK <lot> <item> <onhand> <reserved>`: its item, its units on hand and its reserved units. "
                 f"A lot without {LOT_UNITS[p['lots']]} gets no line. " + middle_text(spec, p) + " Last, for each "
                 "picker in picker order, `WORKER <picker> <state> <task> <left>`: its state, such as `IDLE` or "
                 "`BUSY`; for a `BUSY` picker, task is the task that it picks and left is its remaining ticks at that "
                 "moment, and for a picker in any other state, task is `-` and left is 0.")
        meetings = meetings_text(spec, p)
        return "\n\n".join([
            "A `SNAPSHOT` command writes a snapshot of the warehouse and changes nothing else. Snapshots are numbered "
            "in the order in which they are written, from 1. " + when_text(p),
            lines,
        ] + ([meetings] if meetings else []))

    def commands(self, spec, p):
        return ["`SNAPSHOT at=<tick>`: the simulator writes a snapshot of the warehouse (see Snapshots)."]

    def events(self, spec, p):
        middle = (Event("QUEUE", "task, order, item, units, lot", "A waiting task in a snapshot (see Snapshots).")
                  if p["show"] == "TASKS" else
                  Event("NEEDS", "order, need, allocated, picked, shipped", "An open order in a snapshot (see "
                                                                            "Snapshots)."))
        return [Event("SNAPSHOT", "n", "The snapshot number n begins (see Snapshots)."),
                Event("STOCK", "lot, item, onhand, reserved", "A lot in a snapshot (see Snapshots)."),
                middle,
                Event("WORKER", "picker, state, task, left", "A picker in a snapshot (see Snapshots).")]

    def step_notes(self, spec, p):
        if p["when"] == "COMMAND":
            return {"COMMANDS": ["A SNAPSHOT command writes its snapshot when it takes effect (see Snapshots)."]}
        return {"SHIPPING": ["Then the snapshots of the SNAPSHOT commands of tick t are written (see Snapshots)."]}

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 0, 1))
        last = max([o.tick for o in gen.orders] + [r.tick for r in gen.receipts])
        top = min(gen.end - 1, last + 6)
        return [(t, f"SNAPSHOT at={t}") for t in sorted(gen.rnd.randint(0, top) for _ in range(n))]
