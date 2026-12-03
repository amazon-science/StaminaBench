"""Recall (see engine/features/recall.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, requeued_tasks


def waiting_text(p) -> str:
    if p["waiting"] == "DROP":
        return ("When a lot is recalled, first its waiting tasks are dropped, in the order of their numbers: each one "
                "leaves the task queue, its units are no longer reserved units of the lot, and its line needs them "
                "again. No event is written for a dropped task, and a dropped task never comes back.")
    return ("When a lot is recalled, its waiting tasks stay in the task queue, and their units stay reserved units of "
            "the lot.")


def finished_text(spec, p) -> str:
    if p["finished"] == "KEEP":
        return ("A task of a recalled lot that a picker finishes after the recall is finished as usual: its units "
                "become picked units of its line, and they ship as usual.")
    stayed = ", stayed in the task queue at the recall," if p["waiting"] == "KEEP" else ""
    later = " or went back to the task queue later" if requeued_tasks(spec) else ""
    text = ("The units of every task of a recalled lot that a picker finishes after the recall are scrapped, "
            f"whether the task was being picked at the recall{stayed}{later}. When the "
            "picker finishes the task, the simulator writes `PICKED <picker> <task>`, the task's units leave the lot "
            "as usual and become picked units of its line, and right after the `PICKED` event they are scrapped: the "
            "simulator writes `RECALLED <task> <units>`, with the units of the task, and these units are no longer "
            "picked units of the line, which needs them again, so that it can take them from other lots in the "
            "allocation steps that follow, from the allocation step of that tick on. The task counts as a task that "
            "the picker finished.")
    if spec.has("cancel") and spec.param("cancel", "picking") == "FINISH":
        text += (" When the order of the task is cancelled, its line gives the units back right after the `PICKED` "
                 "event, as Cancellations says, and the recall scraps nothing and writes no `RECALLED` event.")
    if spec.has("batching"):
        text += " Each such task of a batch is scrapped right after its own `PICKED` event (see Batching)."
    return text


def meetings(spec, p) -> str:
    texts = []
    if spec.has("expiry"):
        texts.append("A recalled lot that has an expiry tick expires at that tick as Expiry says.")
    if spec.has("quarantine"):
        texts.append("A lot in quarantine is recalled like any other lot, and its quarantine goes on: it passes or "
                     "fails at its end as Quarantine says, and a recalled lot that passes still offers no unit.")
    if spec.has("putaway"):
        texts.append("A lot that is not yet stored is recalled like any other lot, and it keeps its putaway task, "
                     "which is taken and finished as usual; once stored, the lot still offers no unit (see Putaway).")
    if spec.has("reserve"):
        texts.append("The units that a recalled lot holds for reservations are scrapped with its other free units: "
                     "the reservations no longer hold any unit in that lot, and a reservation that then holds no unit "
                     "ends at once, without an event (see Reservations).")
    if spec.has("reorder"):
        texts.append("In the position of an item (see Reorder), the free units of its recalled lots count like those "
                     "of its lots that have not expired.")
    if spec.has("idlework") and spec.param("idlework", "find") != "NONE":
        texts.append("A sweep can add a unit to a recalled lot (see Sweeps): the unit stays on hand in it and is "
                     "never allocated.")
    return " ".join(texts)


class RecallDef(FeatureDef):
    NAME = "recall"
    TITLE = "Recall"
    ADDED = "Items can now be recalled with a RECALL command, which scraps the units of their lots"
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"waiting": rnd.choice(("DROP", "KEEP")), "finished": rnd.choice(("SCRAP", "KEEP"))}

    def param_changes(self, spec, p, rnd):
        waiting = "KEEP" if p["waiting"] == "DROP" else "DROP"
        finished = "KEEP" if p["finished"] == "SCRAP" else "SCRAP"
        return [
            ParamChange("waiting", waiting, "The waiting tasks of a recalled lot are now dropped at the recall"
                        if waiting == "DROP" else "The waiting tasks of a recalled lot are now picked as usual"),
            ParamChange("finished", finished, "The units of a task of a recalled lot are now scrapped when a picker "
                                              "finishes it" if finished == "SCRAP" else
                        "The units of a task of a recalled lot are now picked and shipped as usual"),
        ]

    def section(self, spec, p):
        expected = ", except the lots that are expected (see Inbound)" if spec.has("inbound") else ""
        first = ("A `RECALL` command recalls the lots of its item: every lot of the item that exists when the command "
                 f"takes effect and is not recalled yet, whatever its units{expected}. When the item has no such lot, "
                 "the command does nothing but write `RECALL_FAILED <item>`, with the item of the command. Otherwise "
                 "these lots are recalled one after another in the order of their numbers. " + waiting_text(p)
                 + " Then all the free units of the lot are scrapped: they are taken off its units on hand. The tasks "
                 "of the lot that are being picked are picked to the end. After the last of these lots, the simulator "
                 "writes "
                 "`RECALL <item> <lots> <units>`, with the number of lots recalled and the number of units scrapped, "
                 "which can be 0.")
        second = ("A recalled lot stays recalled for the rest of the run, and it offers no unit to any line, whatever "
                  "its free units: units that become free in it later, such as the units of a task that is dropped, "
                  "stay on hand in it and are never allocated. A lot that is created after the command, also at the "
                  "same tick, is not recalled. A recall does not touch the units that left the lot before, picked or "
                  "shipped.")
        requeued = requeued_tasks(spec)
        if p["waiting"] == "DROP" and requeued:
            second += (" Only the waiting tasks of the lot at the recall are dropped: a task of a recalled lot that "
                       f"waits in the task queue again later, such as {and_list(requeued, 'or')}, is not dropped, "
                       "and it is taken and picked like any other waiting task.")
        if spec.has("inbound"):
            second += (" A lot that is expected when the command takes effect is not recalled, and it is not recalled "
                       "when it arrives later either.")
        if spec.has("subs"):
            second += (" The tasks of a recalled lot that hold units for lines of another item (see Substitutes) are "
                       "treated like its other tasks.")
        sections = [first, second, finished_text(spec, p)]
        if meetings(spec, p):
            sections.append(meetings(spec, p))
        return "\n\n".join(sections)

    def commands(self, spec, p):
        return ["`RECALL at=<tick> item=<item>`: the lots of the item are recalled (see Recall)."]

    def workload_notes(self, spec, p):
        return ["The `item` of a RECALL command is a word of lowercase letters, which need not be an item that has a "
                "lot."]

    def events(self, spec, p):
        events = [Event("RECALL", "item, lots, units", "Lots of the item were recalled, and the units of them were "
                                                        "scrapped."),
                  Event("RECALL_FAILED", "item", "A RECALL command found no lot of the item to recall.")]
        if p["finished"] == "SCRAP":
            events.append(Event("RECALLED", "task, units", "The picked units of the task of a recalled lot were "
                                                           "scrapped."))
        return events

    def order_rules(self, spec, p):
        if p["finished"] == "SCRAP":
            return ["Picked units of a line become needed units again when a recall scraps them (see Recall)."]
        return []

    def stock_rules(self, spec, p):
        return ["The lots of an item can be recalled, and their free units are then scrapped (see Recall)."]

    def lot_rules(self, spec, p):
        return ["A line may not take units from a recalled lot (see Recall)."]

    def pick_rules(self, spec, p):
        if p["finished"] == "SCRAP":
            return ["When a picker finishes a task of a recalled lot, the units of the task can be scrapped right "
                    "after its `PICKED` event (see Recall)."]
        return []

    def report_lines(self, spec, p):
        events = "at the `RECALL` events and at the `RECALLED` events" if p["finished"] == "SCRAP" else \
            "at the `RECALL` events"
        return [f"`RECALLS <recalls> <lots> <scrapped>`, where recalls is the number of `RECALL` events, lots the "
                f"number of lots that they recalled and scrapped the number of units that recalls scrapped, {events}."]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(1, 2) if focus else gen.rnd.choice((0, 0, 0, 1))
        commands = []
        for _ in range(n):
            item = gen.item() if gen.chance(0.9) else gen.new_name()
            tick = gen.rnd.randint(1, min(gen.end - 1, 20))
            commands.append((tick, f"RECALL at={tick} item={item}"))
        return commands
