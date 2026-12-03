"""Spec -> the natural-language specification, as an ordered list of sections.

The core sections come first, in a fixed order, then one section per feature in registry order. Features extend the
core sections through the hooks of FeatureDef. A turn message gives the full new text of every section whose text
changed (changes.describe_turn), so every rule lives in exactly one section and no section quotes another.
"""

from typing import List, Tuple

from staminabench.benchmarks.kernel_sim.features import active, policy_owner
from staminabench.benchmarks.kernel_sim.spec import CORE_POLICIES, SimSpec


def and_list(items: List[str], word: str = "and") -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + f" {word} " + items[-1]


def quoted(items) -> List[str]:
    return [f"`{i}`" for i in items]


def intro(spec: SimSpec) -> str:
    return (f"# The {spec.title} scheduler\n\n"
            f"You are building the scheduler simulator of the {spec.title} operating system. The simulator is a "
            "command-line program. It reads a workload file, simulates the machine tick by tick, and writes an "
            "event log followed by an end-of-run report to standard output. All times and amounts are integers. "
            "Every rule below is part of the specification and is tested.")


# ----------------------------------------------------------------------
# Core sections
# ----------------------------------------------------------------------

def machine(spec: SimSpec) -> str:
    cpus = ("The machine has one CPU, CPU 0." if spec.cpus == 1 else
            f"The machine has {spec.cpus} CPUs, numbered from 0 to {spec.cpus - 1}.")
    return (f"{cpus}\n\n"
            "Time is counted in ticks, numbered from 0. Tick t is the time from t to t+1. During a tick, each CPU "
            "runs at most one process, and a process runs on at most one CPU. A CPU that runs no process is idle.")


def workload(spec: SimSpec) -> str:
    feats = active(spec)
    keys = [k for d, p in feats for k in d.spawn_keys(spec, p)]
    spawn = "`SPAWN at=<tick> name=<name> prio=<priority> prog=<program>" + "".join(
        f" [{syntax}]" for syntax, _ in keys) + "` creates a process."
    bullets = [spawn] + [c for d, p in feats for c in d.commands(spec, p)]
    key_notes = [sentence for _, sentence in keys]
    notes = [n for d, p in feats for n in d.workload_notes(spec, p)]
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
            "Workload files are well formed. Every command has the keys shown without brackets. Process names are "
            "words of lowercase letters, and no two SPAWN commands have the same name. A priority is a number from "
            "1 to 9."] + key_notes + notes),
        "",
        "A program is a list of instructions separated by commas, without spaces. An instruction is a letter, "
        "followed by a number for most instructions (see Instructions). A program starts and ends with a C "
        "instruction, and every other instruction comes between two C instructions, so that no two C instructions "
        "follow each other and no two other instructions follow each other. For example, `C3,I2,C1` computes for 3 "
        "ticks, waits 2 ticks for I/O, then computes for 1 tick.",
    ])


def block_reasons(spec: SimSpec) -> List[Tuple[str, str]]:
    return [("IO", "an I instruction")] + [r for d, p in active(spec) for r in d.block_reasons(spec, p)]


def output(spec: SimSpec) -> str:
    reasons = block_reasons(spec)
    reason_text = "The reason is " + and_list([f"`{r}` for {cause}" for r, cause in reasons], "or") + "."
    rows = [
        ("ARRIVE", "process", "A SPAWN command created the process."),
        ("DISPATCH", "process, CPU", "The process was dispatched on the CPU."),
        ("EXPIRE", "process", "The process used up its time slice."),
        ("PREEMPT", "process", "The process was preempted."),
        ("BLOCK", "process, reason", f"The process blocked. {reason_text}"),
        ("WAKE", "process", "A blocked process woke."),
        ("EXIT", "process", "The process finished its program."),
    ]
    if not spec.sliced():
        rows = [r for r in rows if r[0] != "EXPIRE"]
    if not spec.preempts():
        rows = [r for r in rows if r[0] != "PREEMPT"]
    for e in [e for d, p in active(spec) for e in d.events(spec, p)]:
        if all(r[0] != e[0] for r in rows):  # several features can write one event, such as `KILLED`
            rows.append(tuple(e))
    table = "\n".join(f"| `{name}` | {fields} | {meaning} |" for name, fields, meaning in rows)
    return "\n".join([
        "The simulator writes one line per event to standard output, in the order in which the events happen. An "
        "event line starts with the tick at which the event happened, followed by the event name and its fields, "
        "all separated by single spaces. After the events, the simulator writes the end-of-run report (see "
        "Report). Nothing else is written.",
        "",
        "| Event | Fields | Meaning |",
        "|---|---|---|",
        table,
        "",
        "For example, `12 DISPATCH kor 1` says that process kor was dispatched on CPU 1 at tick 12.",
    ])


def urgency_text(spec: SimSpec) -> str:
    if spec.urgent == "HIGH":
        return ("In this specification, a larger number is more urgent: 9 is the most urgent priority and 1 the "
                "least urgent one.")
    return ("In this specification, a smaller number is more urgent: 1 is the most urgent priority and 9 the least "
            "urgent one.")


def raise_text(spec: SimSpec) -> str:
    if spec.urgent == "HIGH":
        return ("To raise a priority x by k levels gives the priority min(9, x + k), and to lower it by k levels gives "
                "max(1, x − k).")
    return ("To raise a priority x by k levels gives the priority max(1, x − k), and to lower it by k levels gives "
            "min(9, x + k).")


def processes(spec: SimSpec) -> str:
    feats = active(spec)
    states = [("READY", "it is in the ready queue"), ("RUNNING", "it runs on a CPU"),
              ("BLOCKED", "it waits, for example for I/O"), ("EXITED", "it finished its program")]
    for state in [s for d, p in feats for s in d.states(spec, p)]:
        if state not in states:
            states.append(state)
    terminal = ["`EXITED`"] + (["`KILLED`"] if any(s == "KILLED" for s, _ in states) else [])
    rules = [r for r in (d.priority_rule(spec, p) for d, p in feats) if r]
    wake_rules = [r for d, p in feats for r in d.wake_rules(spec, p)]
    wake = ("When the wait of a blocked process ends, the process wakes: the simulator writes `WAKE`, and the "
            "process enters the ready queue.")
    if wake_rules:
        head = (" These rules come first, in this order, and the first one that applies replaces the wakeup:"
                if len(wake_rules) > 1 else " This rule comes first, and when it applies it replaces the wakeup:")
        wake += head + "\n\n" + "\n".join(f"{n}. {r}" for n, r in enumerate(wake_rules, 1))
    if rules:
        effective = ("The effective priority of a process starts from its priority and then changes by these rules, "
                     "in this order:\n\n" + "\n".join(f"{n}. {r}" for n, r in enumerate(rules, 1)) + "\n\n"
                     + raise_text(spec))
    else:
        effective = "The effective priority of a process is its priority."
    return "\n".join([
        "Every process has a name, a priority and a program, which it gets when it is created. At every moment a "
        "process is in one of these states:",
        "",
        *[f"- `{s}`: {meaning}." for s, meaning in states],
        "",
        f"A process terminates when it enters the state {and_list(terminal, 'or')}. A terminated process never "
        "runs again and never enters the ready queue.",
        "",
        wake,
        "",
        f"A priority is a number from 1 to 9. {urgency_text(spec)} One process is more urgent than another when its "
        "effective priority is more urgent.",
        "",
        effective,
    ])


def ready_queue(spec: SimSpec) -> str:
    feats = active(spec)
    entries = ["when it arrives", "when it wakes"] + (["when its time slice expires"] if spec.sliced() else []) + (
        ["when it is preempted"] if spec.preempts() else []) + [e for d, p in feats for e in d.ready_entries(spec, p)]
    heads = (["a preempted process"] if spec.preempts() and spec.preempted_to == "HEAD" else []) + [
        h for d, p in feats for h in d.head_entries(spec, p)]
    head = f", except {and_list(heads, 'and')}, which {'goes' if len(heads) == 1 else 'go'} to its head" if heads else ""
    return (f"The ready queue holds the processes in the state `READY`, in queue order. A process enters the ready "
            f"queue {and_list(entries)}. A process that enters the ready queue goes to its tail{head}. When several "
            "processes enter the ready queue in one step, they enter one after another, in the order in which the "
            "step handles them. A process leaves the ready queue " + and_list(
                ["when it is dispatched"] + [e for d, p in feats for e in d.ready_exits(spec, p)]
                + ["when it terminates"], "or") + ".")


def slice_keepers(spec: SimSpec) -> List[str]:
    """Noun phrases of the processes that keep their time slice until they are next dispatched."""
    keepers = ["a preempted process (see below)"] if spec.preempts() and spec.keep_slice else []
    return keepers + [k for d, p in active(spec) for k in d.slice_keepers(spec, p)]


def slice_text(spec: SimSpec, slice_: str) -> str:
    keepers = slice_keepers(spec)
    keep = ""
    if keepers:
        losers = [k for d, p in active(spec) for k in d.slice_losers(spec, p)]
        unless = f", unless {and_list(losers, 'or')}" if losers else ""
        keep = (f", except {and_list(keepers, 'and')}: such a process keeps its time slice until it is next "
                f"dispatched, whatever happens to it in between{unless}, and then goes on with that time slice, with "
                "the ticks it had already run in it")
    return (f"The time slice is {slice_}. A process starts a new time slice when it is dispatched{keep}. The run "
            "step counts the ticks that the process runs in its time slice. In the completion step, a process that "
            "is still on its CPU after its instruction and has run a whole time slice expires (see Ticks).")


def preemption_text(spec: SimSpec) -> str:
    place = "head" if spec.preempted_to == "HEAD" else "tail"
    keep = ("It keeps its time slice: when it is next dispatched, it goes on with the time slice in which it was "
            "preempted, with the ticks it had already run in it." if spec.keep_slice else
            "It starts a new time slice when it is next dispatched.") if spec.sliced() else ""
    return f"The preempted process enters the ready queue at its {place}. {keep}".rstrip()


def core_policy_text(spec: SimSpec) -> str:
    if spec.policy == "FCFS":
        return ("The scheduling policy is `FCFS`, first come, first served. The policy order is the queue order. "
                "There are no time slices: a process keeps its CPU until it blocks or terminates. The policy never "
                "preempts a running process.")
    if spec.policy == "RR":
        return ("The scheduling policy is `RR`, round robin. The policy order is the queue order. "
                + slice_text(spec, f"{spec.slice} ticks") + " The policy never preempts a running process.")
    preempt = ("The policy preempts. In the dispatch step, when no process of the ready queue can be dispatched, "
               "the first process in policy order preempts the least urgent running process if it is "
               "more urgent than that process (see Ticks). Among equally urgent running processes, it preempts the "
               "one on the highest-numbered CPU. " + preemption_text(spec)) if spec.preempt else (
        "The policy never preempts a running process.")
    return ("The scheduling policy is `PRIORITY`. The policy order puts the more urgent processes first (see "
            "Processes), and processes of equal effective priority in queue order. "
            + slice_text(spec, f"{spec.slice} ticks") + "\n\n" + preempt)


def policy(spec: SimSpec) -> str:
    if spec.policy in CORE_POLICIES:
        text = core_policy_text(spec)
    else:
        d = policy_owner(spec)
        text = d.policy_text(spec, spec.params(d.NAME))
    rules = [r for d, p in active(spec) for r in d.order_rules(spec, p)]
    if spec.preempts() and not spec.policy_preempts():  # a feature's rule preempts under a policy that does not
        rules.append(preemption_text(spec))
    return "\n\n".join([text] + rules)


def notes_of(spec: SimSpec, step: str) -> List[str]:
    return [n for d, p in active(spec) for n in d.step_notes(spec, p).get(step, [])]


def joined(text: str, notes: List[str]) -> str:
    return " ".join([text] + notes)


def with_paragraph(text: str, notes: List[str]) -> str:
    """A step with sub-items, and its notes as a paragraph after them, inside the step."""
    return text + ("\n\n   " + " ".join(notes) if notes else "")


def ticks(spec: SimSpec) -> str:
    sliced = spec.sliced()
    expiry = ("\n   2. Then, if the process is still on the CPU and has run a whole time slice, it expires: the "
              "simulator writes `EXPIRE`, and the process leaves the CPU and enters the ready queue." if sliced else "")
    completion = with_paragraph(
        "Completion, from tick 1 on. For each CPU in ascending order that ran a process during tick t−1:\n"
        "   1. If that tick ended the current C instruction of the process, the process takes its next instruction "
        "(see Instructions). When it has none, it exits (see Termination)." + expiry, notes_of(spec, "COMPLETION"))
    end = joined(
        "End check. The simulation ends at tick t when every process that has been created has terminated and "
        "every command of the workload file has taken effect. It also ends at this point at tick "
        f"{spec.horizon}, whatever is left. The simulator then writes the report (see Report), and the steps "
        "below do not happen.", notes_of(spec, "END"))
    wakeups = joined(
        "Wakeups. The waits that end at tick t end, in the order in which the processes blocked, and each of "
        "these processes wakes (see Processes).", notes_of(spec, "WAKE"))
    commands = joined(
        "Commands. The commands with `at=t` take effect, in file order. A SPAWN command creates its process: the "
        "simulator writes `ARRIVE`, and the process enters the ready queue.", notes_of(spec, "COMMANDS"))
    restricted = any(d.RESTRICTS_CPUS for d, _ in active(spec))
    can = " it can run on" if restricted else ""
    pick = (f" It runs on the CPU it last ran on if that CPU is idle{' and it can run there' if restricted else ''}, "
            f"and else on the lowest-numbered idle CPU{can}. The CPU that a process last ran on is the CPU that it "
            "left last, also when it left it before it ran a tick there, as a process does that is preempted in the "
            "dispatch step in which it was dispatched." if spec.cpu_pick == "LAST" and spec.cpus > 1 else
            f" It runs on the lowest-numbered idle CPU{can}.")
    candidates = ("the ready queue holds a process that can run on an idle CPU, the first such process in policy "
                  "order" if restricted else "the ready queue is not empty, the first process in policy order")
    preempt = ("\n   - Otherwise, the first process of the ready queue in policy order can preempt a running "
               "process when a rule of the Scheduling policy section allows it. Then the simulator writes `PREEMPT` for the "
               "running process, which leaves its CPU and enters the ready queue, and dispatches the preempting "
               "process on that CPU, writing `DISPATCH`; the policy order is not computed again in between." if spec.preempts() else "")
    repeat = "until neither case applies" if spec.preempts() else "as long as it applies"
    dispatch = with_paragraph(
        f"Dispatch. The simulator repeats the following {repeat}:\n"
        f"   - When a CPU is idle and {candidates} is dispatched: the simulator writes `DISPATCH`, and the "
        "process leaves the ready queue." + pick + preempt, notes_of(spec, "DISPATCH"))
    run = joined(
        "Run. Every process on a CPU runs for tick t: it runs one tick of its current C instruction"
        + (" and one tick of its time slice" if sliced else "") + ", and its CPU time grows by 1. Every process in "
        "the ready queue waits for tick t: its ready time grows by 1.", notes_of(spec, "RUN"))
    middle = [wakeups, commands] if spec.wake_first else [commands, wakeups]
    steps = [completion, end] + middle + [dispatch, run]
    start = notes_of(spec, "START")
    head = ("The simulation runs tick by tick, from tick 0. At the start of tick t, the simulator takes these steps "
            "in order. Every event of a step is written with tick t.")
    if start:
        head += " " + " ".join(start)
    return "\n".join([head, ""] + [f"{n}. {s}" for n, s in enumerate(steps, 1)])


def instructions(spec: SimSpec) -> str:
    bullets = [
        "`C<n>`: compute for n ticks, n ≥ 1. The process ends the instruction when it has run on a CPU for n ticks "
        "since it took the instruction; these ticks need not follow each other.",
        "`I<n>`: wait n ticks for I/O, n ≥ 1. The process blocks: the simulator writes `BLOCK <process> IO`, and "
        "the process leaves its CPU. Its wait ends at tick t + n, where t is the tick of the completion step in "
        "which it took the instruction.",
    ] + [b for d, p in active(spec) for b in d.instructions(spec, p)]
    return "\n".join([
        "A process runs the instructions of its program in order, starting with the first one.",
        "",
        *[f"- {b}" for b in bullets],
        "",
        "A process takes the instruction after a C instruction in the completion step that follows the tick in "
        "which it ended the C instruction (see Ticks). Every instruction other than C takes no time. When it does "
        "not make the process block, leave its CPU or terminate, and its own rule does not say otherwise, the "
        "process goes on at once with the C instruction after it, on the same CPU" + (" and in the same time slice" if spec.sliced() else "") + ". A process that blocked goes "
        "on with the C instruction after the instruction on which it blocked.",
    ])


def termination(spec: SimSpec) -> str:
    cleanups = [s for d, p in active(spec) for s in d.termination(spec, p)]
    text = ("A process exits when it ends the last C instruction of its program: in the completion step, the "
            "simulator writes `EXIT`, and the process leaves its CPU and enters the state `EXITED`. The tick of the "
            "step in which a process terminates is its finish tick.")
    if cleanups:
        text += ("\n\nWhen a process terminates, these things happen after its termination event, in this order:\n\n"
                 + "\n".join(f"{n}. {s}" for n, s in enumerate(cleanups, 1)))
        if any(state == "KILLED" for d, p in active(spec) for state, _ in d.states(spec, p)):
            text += ("\n\nWhen a process terminates during the clean-up of another process, its termination event and "
                     "its whole clean-up happen at once, before the clean-up of the other process goes on.")
    return text


def report(spec: SimSpec) -> str:
    feats = active(spec)
    fields = [f for d, p in feats for f in d.proc_fields(spec, p)]
    names = "".join(f" <{f.split(' ', 1)[0]}>" for f in fields)
    field_text = (" " + " ".join(f"The field {f}." for f in fields)) if fields else ""
    lines = [
        "`END <t>`, where t is the tick at which the simulation ended.",
        f"A line per process, in the order in which the processes were created: `PROC <name> <state> <finish> "
        f"<cpu> <ready>{names}`. The state is the state of the process at the end. The finish is its finish tick, or "
        "`-` when it has not terminated. The cpu is its CPU time, the number of ticks it ran, and the ready is its "
        f"ready time, the number of ticks it waited in the ready queue.{field_text}",
        "A line per CPU, in ascending order: `CPU <cpu> <busy> <dispatches>`, where busy is the number of ticks in "
        "which the CPU ran a process and dispatches is the number of `DISPATCH` events on it.",
    ] + [line for d, p in feats for line in d.report_lines(spec, p)]
    return "\n".join(["After the last event, the simulator writes the report, with these lines in this order:", ""]
                     + [f"{n}. {line}" for n, line in enumerate(lines, 1)])


CORE_SECTIONS = (
    ("Machine", machine),
    ("Workload file", workload),
    ("Output", output),
    ("Processes", processes),
    ("Ready queue", ready_queue),
    ("Scheduling policy", policy),
    ("Ticks", ticks),
    ("Instructions", instructions),
    ("Termination", termination),
    ("Report", report),
)


def spec_sections(spec: SimSpec) -> List[Tuple[str, str]]:
    """(title, body) of every section, in order."""
    sections = [(title, fn(spec)) for title, fn in CORE_SECTIONS]
    sections += [(d.TITLE, d.section(spec, p)) for d, p in active(spec)]
    return sections


def render_section(title: str, body: str) -> str:
    return f"## {title}\n\n{body}"


def describe_spec(spec: SimSpec) -> str:
    return "\n\n".join([intro(spec)] + [render_section(t, b) for t, b in spec_sections(spec)]) + "\n"
