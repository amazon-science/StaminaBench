"""Inbound (see engine/features/inbound.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def use_text(spec, p) -> str:
    if p["use"] == "ORDER":
        return ("A line takes units from expected lots like from any other lots, in the order that Allocation gives."
                + unused_split_text(spec, p))
    text = ("A line takes units from expected lots only after the other lots: when it takes units, it takes them "
            "first from the lots that are not expected, in the order that the other rules give them, and then from "
            "the expected lots, in that order. The units that a line can take, which the fill rule compares with its "
            "need, still count the units that the expected lots offer it.")
    if spec.has("subs"):
        text += (" This holds for the lots of the substitutes of its item too: all the lots that are not expected, of "
                 "the line's item and of its substitutes, come before all the expected lots (see Substitutes).")
    if spec.has("nomix"):
        text += (" This rule does not change the lot that a line chooses under Single lot: the line chooses among "
                 "the lots in the order that Single lot gives, expected or not.")
    if spec.has("fitlot"):
        text += (" Under the lot policy `FIT`, this rule does not change the lot that fits a line and from which the "
                 "line takes its units alone (see Fitting lots): that lot is chosen among all the lots, expected or "
                 "not; only when the line takes units from several lots do the expected lots come last.")
    if spec.has("safety"):
        text += (" Safety stock still splits its reserve over the lots by the order of the lot policy, without this "
                 "rule (see Safety stock).")
    return text + unused_split_text(spec, p)


def unused_split_text(spec, p) -> str:
    """With safety stock and only urgent orders on expected lots: an expected lot is in no split of the reserve."""
    if not spec.has("safety") or p["who"] == "ALL":
        return ""
    return (" A protected line of Safety stock may never use an expected lot, as only the lines of orders of "
            "priority 1 may: so an expected lot is not one of the lots over which the reserve is split for such a "
            "line, and it holds no unit of the reserve (see Safety stock).")


def who_text(p) -> str:
    if p["who"] == "ALL":
        return "A line of any order may take units from an expected lot."
    return ("Only a line of an order of priority 1 may take units from an expected lot: an expected lot offers no unit "
            "to a line of an order of priority 2 or 3. The priority that counts is the priority of the order at the "
            "moment the lot offers units. Once the lot has arrived, it offers units to every line as usual.")


def meetings(spec, p) -> str:
    made = []
    if spec.has("expiry"):
        made.append("it never expires (see Expiry)")
    if spec.has("quarantine"):
        made.append("it is never in quarantine (see Quarantine)")
    if spec.has("putaway"):
        made.append("it needs no putaway, before or after it arrives (see Putaway)")
    if spec.has("capacity"):
        made.append("and the EXPECT command is not limited by the room of Capacity, although the units of an "
                    "expected lot count in the room for later RECEIVE commands like those of any lot (see Capacity)")
    texts = []
    if made:
        if len(made) > 1 and not made[-1].startswith("and "):
            made[-1] = "and " + made[-1]
        texts.append("An expected lot is created by no RECEIVE command: " + ", ".join(made) + ".")
    if spec.has("fefo"):
        texts.append("Under the lot policy `FEFO`, an expected lot is a lot without an expiry tick (see Short-dated "
                     "lots).")
    if spec.has("reorder"):
        texts.append("The free units of an expected lot count in the position of its item like those of any lot that "
                     "has not expired (see Reorder).")
    if spec.has("damage"):
        texts.append("A DAMAGE command acts on an expected lot as on any lot (see Damage).")
    if spec.has("batching"):
        texts.append("A task of an expected lot does not join a batch, as no picker may take it (see Batching).")
    if spec.has("preempt"):
        texts.append("A task of an expected lot preempts no picker, as no picker may take it (see Preemption).")
    return " ".join(texts)


class InboundDef(FeatureDef):
    NAME = "inbound"
    TITLE = "Inbound"
    ADDED = "Lots can now be expected before they arrive, with an EXPECT command, and lines can take their units"
    RESTRICTS_LOTS = True
    RESTRICTS_PICKERS = True

    def sample_params(self, spec, rnd):
        return {"use": rnd.choice(("ORDER", "LAST")), "who": rnd.choice(("ALL", "URGENT"))}

    def param_changes(self, spec, p, rnd):
        use = "LAST" if p["use"] == "ORDER" else "ORDER"
        who = "URGENT" if p["who"] == "ALL" else "ALL"
        return [
            ParamChange("use", use, "Lines now take units from expected lots only after the other lots"
                        if use == "LAST" else "Lines now take units from expected lots in the order of the lot policy"),
            ParamChange("who", who, "Only lines of orders of priority 1 can now take units from expected lots"
                        if who == "URGENT" else "Lines of every order can now take units from expected lots"),
        ]

    def section(self, spec, p):
        reorder = " For Reorder and for" if spec.has("reorder") else " For"
        first = ("An `EXPECT` command announces a lot that is on its way. When it takes effect, a new lot of its item "
                 "is created at once, with the next lot number and `qty` units on hand, and the simulator writes "
                 "`EXPECT <lot> <item> <units> <eta>`, with the `qty` and the `eta` of the command. The lot is "
                 "expected from its creation until it arrives. While a lot is expected, its units count as units on "
                 "hand for every rule, like those of any lot, and lines can take its free units, which their tasks "
                 "reserve as usual. But no picker takes a waiting task of an expected lot: such tasks stay in the task "
                 "queue until the lot arrives, and pickers pass over them." + reorder + " the ITEM lines of the "
                 "report, an EXPECT command names its item as a RECEIVE command does.")
        second = use_text(spec, p) + " " + who_text(p)
        supplier = (", after the units ordered from the supplier that arrive at that tick (see Reorder)"
                    if spec.has("reorder") else "")
        third = ("An expected lot arrives at the tick `eta` of its command, in the commands step, before the commands "
                 f"of that tick take effect{supplier}: the simulator writes `ARRIVE <lot>`, and the lot is no longer "
                 "expected, so that pickers can take its waiting tasks from the picking step of that tick on. When "
                 "several expected lots arrive at the same tick, they arrive in the order of their numbers. A lot "
                 "whose `eta` is at or after the `at` of the END command never arrives, and it is expected until the "
                 "end.")
        sections = [first, second, third]
        if meetings(spec, p):
            sections.append(meetings(spec, p))
        return "\n\n".join(sections)

    def commands(self, spec, p):
        return ["`EXPECT at=<tick> item=<item> qty=<units> eta=<tick>`: a lot of the item is expected (see Inbound)."]

    def workload_notes(self, spec, p):
        kit = ", which is not a kit (see Kits)," if spec.has("kits") else ""
        return [f"The `item` of an EXPECT command is a word of lowercase letters{kit} its `qty` is 1 or more, and its "
                "`eta` is a tick larger than its `at`, which may be at or after the `at` of the END command."
                if kit else
                "The `item` of an EXPECT command is a word of lowercase letters, its `qty` is 1 or more, and its "
                "`eta` is a tick larger than its `at`, which may be at or after the `at` of the END command."]

    def events(self, spec, p):
        return [Event("EXPECT", "lot, item, units, eta", "The lot of the units of the item is expected to arrive at "
                                                         "the tick eta."),
                Event("ARRIVE", "lot", "The expected lot arrived.")]

    def stock_rules(self, spec, p):
        return ["A lot is also created by an EXPECT command, and it is expected until it arrives (see Inbound)."]

    def lot_rules(self, spec, p):
        rules = ["A line takes units from expected lots only after the other lots (see Inbound)." if p["use"] == "LAST"
                 else "A line takes units from expected lots like from any other lots (see Inbound)."]
        if p["who"] == "URGENT":
            rules.append("A line of an order of priority 2 or 3 may not take units from an expected lot (see Inbound).")
        return rules

    def task_rules(self, spec, p):
        return ["No picker takes a waiting task of an expected lot (see Inbound)."]

    def step_notes(self, spec, p):
        supplier = " and after the units ordered from the supplier" if spec.has("reorder") else ""
        return {"COMMANDS": [f"Before the commands{supplier}, the expected lots whose `eta` is t arrive (see "
                             "Inbound)."]}

    def item_report_fields(self, spec, p):
        return ["`<expected>` is the number of units on hand of the lots of the item that are still expected at the "
                "end"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 1, 1))
        commands = []
        for _ in range(n):
            tick = gen.rnd.randint(0, min(gen.end - 1, 16))
            eta = tick + gen.rnd.randint(1, 8)
            commands.append((tick, f"EXPECT at={tick} item={gen.item()} qty={gen.rnd.randint(2, 8)} eta={eta}"))
        return commands
