"""Spec -> the natural-language specification, as an ordered list of sections.

The core sections come first, in a fixed order, then one section per feature in registry order. Features extend the
core sections through the hooks of FeatureDef. A turn message gives the full new text of every section whose text
changed (changes.describe_turn), so every rule lives in exactly one section and no section quotes another.
"""

from typing import List, Optional, Tuple

from staminabench.benchmarks.factory_sim.engine.core_names import FEATURE_TERMINALS
from staminabench.benchmarks.factory_sim.features import active, rule_owner
from staminabench.benchmarks.factory_sim.spec import CORE_RULES, FactorySpec
from staminabench.benchmarks.factory_sim.texts import and_list, quoted, ticks_text  # noqa: F401


NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four"}


def intro(spec: FactorySpec) -> str:
    return (f"# The {spec.title} factory\n\n"
            f"You are building the production simulator of the {spec.title} factory. The simulator is a "
            "command-line program. It reads a workload file, simulates the factory tick by tick, and writes an "
            "event log followed by an end-of-run report to standard output. All times and amounts are integers. "
            "Every rule below is part of the specification and is tested.")


# ----------------------------------------------------------------------
# Core sections
# ----------------------------------------------------------------------

def station_text(letter: str, count: int) -> str:
    if count == 1:
        return f"station {letter} has one machine, {letter}1"
    names = [f"{letter}{k}" for k in range(1, count + 1)]
    return f"station {letter} has {NUMBER_WORDS[count]} machines, {and_list(names)}"


def factory(spec: FactorySpec) -> str:
    letters = spec.station_names()
    stations = "; ".join(station_text(s, n) for s, n in zip(letters, spec.stations))
    return (f"The factory has {NUMBER_WORDS[len(letters)]} stations, {and_list(list(letters))}. "
            f"{stations[0].upper()}{stations[1:]}. Each station has a queue of jobs (see Queues). The machine order "
            "lists the machines station by station, in the order of the station letters, and by number within a "
            f"station: {', '.join(spec.machine_names())}.\n\n"
            "Time is counted in ticks, numbered from 0. Tick t is the time from t to t+1. During a tick, each "
            "machine processes at most one job, and a job is processed by at most one machine. A machine that holds "
            "no job is idle.")


def workload(spec: FactorySpec) -> str:
    feats = active(spec)
    keys = [k for d, p in feats for k in d.release_keys(spec, p)]
    release = "`RELEASE at=<tick> name=<job> prio=<priority> route=<route>" + "".join(
        f" [{syntax}]" for syntax, _ in keys) + "` creates a job."
    bullets = [release] + [c for d, p in feats for c in d.commands(spec, p)]
    key_notes = [sentence for _, sentence in keys]
    notes = [n for d, p in feats for n in d.workload_notes(spec, p)]
    letters = spec.station_names()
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
            "Workload files are well formed. Every command has the keys shown without brackets. Job names are words "
            "of lowercase letters, and no two RELEASE commands have the same name. A priority is a number from 1 "
            "to 9."] + key_notes + notes),
        "",
        "A route is a list of steps separated by commas, without spaces. A step is a letter, followed by a number "
        "for most steps (see Routes). An operation is a step whose letter is the letter of a station, "
        f"{and_list(quoted(letters), 'or')}, followed by its number of ticks. A route starts and ends with an "
        "operation, and every step that is not an operation comes between two operations, so that no two steps "
        "that are not operations follow each other. Operations can follow each other. For example, "
        f"`A3,{letters[1]}2,W4,A1` is processed for 3 ticks at station A and for 2 ticks at station {letters[1]}, "
        "cures for 4 ticks, then is processed for 1 tick at station A.",
    ])


def wait_reasons(spec: FactorySpec) -> List[Tuple[str, str]]:
    reasons = [("CURE", "a W step")]
    if moves_take_time(spec):
        reasons.append(("MOVE", "a move to another station (see Routes)"))
    return reasons + [r for d, p in active(spec) for r in d.wait_reasons(spec, p)]


def output(spec: FactorySpec) -> str:
    reasons = wait_reasons(spec)
    reason_text = "The reason is " + and_list([f"`{r}` for {cause}" for r, cause in reasons], "or") + "."
    rows = [
        ("RELEASE", "job", "A RELEASE command created the job."),
        ("QUEUE", "job, station", "The job entered the queue of the station."),
        ("START", "job, machine", "The job started its operation on the machine."),
        ("FINISH", "job, machine", "The job ended its operation and left the machine."),
        ("PREEMPT", "job, machine", "The job was preempted and left the machine."),
        ("WAIT", "job, reason", f"The job began to wait. {reason_text}"),
        ("WAKE", "job", "The wait of the job ended."),
        ("DONE", "job", "The job finished its route."),
    ]
    if not spec.preempts():
        rows = [r for r in rows if r[0] != "PREEMPT"]
    for e in [e for d, p in active(spec) for e in d.events(spec, p)]:
        if all(r[0] != e[0] for r in rows):  # several features can write one event, such as `CANCELLED`
            rows.append(tuple(e))
    table = "\n".join(f"| `{name}` | {fields} | {meaning} |" for name, fields, meaning in rows)
    machine = spec.machine_names()[-1]
    return "\n".join([
        "The simulator writes one line per event to standard output, in the order in which the events happen. An "
        "event line starts with the tick at which the event happened, followed by the event name and its fields, "
        "all separated by single spaces. A job is written as its name, a machine as its name, such as `A1`, and a "
        "station as its letter. After the events, the simulator writes the end-of-run report (see Report). "
        "Nothing else is written.",
        "",
        "| Event | Fields | Meaning |",
        "|---|---|---|",
        table,
        "",
        f"For example, `12 START kor {machine}` says that job kor started its operation on machine {machine} at "
        "tick 12.",
    ])


def urgency_text(spec: FactorySpec) -> str:
    if spec.urgent == "HIGH":
        return ("In this specification, a larger number is more urgent: 9 is the most urgent priority and 1 the "
                "least urgent one.")
    return ("In this specification, a smaller number is more urgent: 1 is the most urgent priority and 9 the least "
            "urgent one.")


def raise_text(spec: FactorySpec) -> str:
    if spec.urgent == "HIGH":
        return ("To raise a priority x by k levels gives the priority min(9, x + k), and to lower it by k levels gives "
                "max(1, x − k).")
    return ("To raise a priority x by k levels gives the priority max(1, x − k), and to lower it by k levels gives "
            "min(9, x + k).")


def jobs(spec: FactorySpec) -> str:
    feats = active(spec)
    states = [("QUEUED", "it is in the queue of a station"),
              ("BUSY", "it is on a machine for its operation, whether the machine processes it in a run step or not"),
              ("WAITING", "it waits, for example for a W step"), ("DONE", "it finished its route")]
    for state in [s for d, p in feats for s in d.states(spec, p)]:
        if state not in states:
            states.append(state)
    terminal = ["`DONE`"] + [f"`{s}`" for s in FEATURE_TERMINALS if any(st == s for st, _ in states)]
    rules = [r for r in (d.priority_rule(spec, p) for d, p in feats) if r]
    wake_rules = [r for d, p in feats for r in d.wake_rules(spec, p)]
    moved = (", or, when it waited for a move, it enters the queue of the station it moved to (see Routes)"
             if moves_take_time(spec) else "")
    wake = ("When the wait of a job ends, the job wakes: the simulator writes `WAKE`, and the job goes on with its "
            f"route{moved}.")
    at_once = ("The wakeup happens at once and completely, with every event that it causes, before the step or the "
               "rule that ended the wait goes on.")
    if any(d.termination(spec, p) for d, p in feats):
        at_once += (" So when a step of the clean-up of a terminated job ends the wait (see Termination), the wakeup "
                    "happens before the clean-up goes on with the rest of that step and with the steps after it.")
    if wake_rules:
        head = (" These rules come first, in this order, and the first one that applies replaces the wakeup:"
                if len(wake_rules) > 1 else " This rule comes first, and when it applies it replaces the wakeup:")
        wake += head + "\n\n" + "\n".join(f"{n}. {r}" for n, r in enumerate(wake_rules, 1)) + "\n\n" + at_once
    else:
        wake += " " + at_once
    if rules:
        effective = ("The effective priority of a job starts from its priority and then changes by these rules, in "
                     "this order:\n\n" + "\n".join(f"{n}. {r}" for n, r in enumerate(rules, 1)) + "\n\n"
                     + raise_text(spec))
    else:
        effective = "The effective priority of a job is its priority."
    return "\n".join([
        "Every job has a name, a priority and a route, which it gets when it is created. At every moment after it "
        "is created, a job is in one of these states:",
        "",
        *[f"- `{s}`: {meaning}." for s, meaning in states],
        "",
        f"A job terminates when it enters the state {and_list(terminal, 'or')}. A terminated job is never processed "
        "again and never enters a queue.",
        "",
        wake,
        "",
        f"A priority is a number from 1 to 9. {urgency_text(spec)} One job is more urgent than another when its "
        "effective priority is more urgent.",
        "",
        effective,
    ])


def queues(spec: FactorySpec) -> str:
    feats = active(spec)
    entries = (["when it moves to the station for an operation (see Routes)"]
               + (["when it is preempted"] if spec.preempts() else [])
               + [e for d, p in feats for e in d.queue_entries(spec, p)])
    heads = (["a preempted job"] if spec.preempts() and spec.preempted_to == "HEAD" else []) + [
        h for d, p in feats for h in d.head_entries(spec, p)]
    head = f", except {and_list(heads, 'and')}, which {'goes' if len(heads) == 1 else 'go'} to its head" if heads else ""
    exits = and_list(["when it starts its operation on a machine"]
                     + [e for d, p in feats for e in d.queue_exits(spec, p)] + ["when it terminates"], "or")
    return (f"The queue of a station holds the jobs in the state `QUEUED` at that station, in queue order. A job "
            f"enters the queue of a station {and_list(entries)}. A job that enters a queue goes to its tail{head}. "
            "Whenever a job enters a queue, the simulator writes `QUEUE <job> <station>`. When several jobs enter "
            "queues in one step, they enter one after another, in the order in which the step handles them. A job "
            f"leaves its queue {exits}.")


def ties_text(spec: FactorySpec) -> str:
    if spec.ties == "QUEUE":
        return "Jobs that the rule ranks equal keep their queue order among themselves."
    return ("Jobs that the rule ranks equal go in the order in which they were created, the earliest first, whatever "
            "their queue order.")


def preemption_text(spec: FactorySpec) -> str:
    place = "head" if spec.preempted_to == "HEAD" else "tail"
    keep = ("It keeps the progress of its operation: when it starts again, it goes on with the ticks it had left."
            if spec.resume else
            "It loses the progress of its operation: it has all the ticks of the operation left again.")
    return f"The preempted job enters the queue of its station at its {place}. {keep}"


def core_rule_text(spec: FactorySpec) -> str:
    if spec.rule == "FIFO":
        return ("The dispatching rule is `FIFO`, first in, first out. The rule order of a queue is its queue order. "
                "The rule never preempts a job.")
    if spec.rule == "SPT":
        return ("The dispatching rule is `SPT`, shortest processing time. The rule order of a queue puts first the "
                "jobs with the fewest ticks left of their operation (see Routes). " + ties_text(spec)
                + " The rule never preempts a job.")
    preempt = ("The rule preempts. In the dispatch step, when no job of the queue of a station can start, the "
               "first job of the queue in rule order preempts the least urgent job on a machine of that station if "
               "it is more urgent than that job (see Ticks). Among equally urgent jobs on machines, it preempts the "
               "one on the machine that comes last in machine order. " + preemption_text(spec)) if spec.preempt else (
        "The rule never preempts a job.")
    return ("The dispatching rule is `PRIORITY`. The rule order of a queue puts the more urgent jobs first (see "
            "Jobs). " + ties_text(spec) + "\n\n" + preempt)


def dispatching(spec: FactorySpec) -> str:
    if spec.rule in CORE_RULES:
        text = core_rule_text(spec)
    else:
        d = rule_owner(spec)
        text = d.rule_text(spec, spec.params(d.NAME))
    rules = [r for d, p in active(spec) for r in d.order_rules(spec, p)]
    if spec.preempts() and not spec.rule_preempts():  # a feature's rule preempts under a rule that does not
        rules.append(preemption_text(spec))
    return "\n\n".join([text] + rules)


def notes_of(spec: FactorySpec, step: str) -> List[str]:
    return [n for d, p in active(spec) for n in d.step_notes(spec, p).get(step, [])]


def joined(text: str, notes: List[str]) -> str:
    return " ".join([text] + notes)


def with_paragraph(text: str, notes: List[str]) -> str:
    """A step with sub-items, and its notes as a paragraph after them, inside the step."""
    return text + ("\n\n   " + " ".join(notes) if notes else "")


def machine_choice(spec: FactorySpec) -> str:
    feats = active(spec)
    restricted = any(d.RESTRICTS_MACHINES for d, _ in feats)
    can = " that it can start on" if restricted else ""
    rules = [r for d, p in feats for r in d.machine_rules(spec, p)]
    if spec.machine_pick == "IDLE":
        core = (f"it starts on the idle machine of the station{can} that has been idle the longest: the one whose "
                "last job left it at the earliest tick, a machine that never held a job counting as left at tick 0, "
                "and among machines idle since the same tick, the one that comes first in machine order.")
    else:
        core = f"it starts on the idle machine of the station{can} that comes first in machine order."
    if not rules:
        return " It" + core[2:]
    return " " + " ".join(rules) + " Otherwise, " + core


def preempting_job_can_fail(spec: FactorySpec) -> bool:
    """Whether, as the job that a job preempts leaves its machine, a rule of another section can make the preempting
    job terminate or leave its queue: only a job that is cancelled as it leaves its machine (cancel or maxflow with
    mode AFTER) has a clean-up there, and only a clean-up that cancels the children of a job (orphans with mode CANCEL)
    or makes a job arrive at a station that outsources a queued job (outsourcing with pick LEAST) reaches a queued
    job."""
    def has(name: str, key: str, value: str) -> bool:
        return spec.has(name) and spec.params(name)[key] == value
    cancelled = has("cancel", "mode", "AFTER") or has("maxflow", "mode", "AFTER")
    return cancelled and (has("orphans", "mode", "CANCEL") or has("outsourcing", "pick", "LEAST"))


def ticks(spec: FactorySpec) -> str:
    completion = joined(
        "Completion, from tick 1 on. For each machine in machine order that holds a job: when the job has no "
        "ticks left of its operation, it ends the operation: the simulator writes `FINISH <job> <machine>`, the job "
        "leaves the machine, and it goes on with its route (see Routes).",
        notes_of(spec, "FINISH") + notes_of(spec, "COMPLETION"))
    end = joined(
        "End check. The simulation ends at tick t when every job that has been created has terminated and every "
        "command of the workload file has taken effect. It also ends at this point at tick "
        f"{spec.horizon}, whatever is left. The simulator then writes the report (see Report), and the steps "
        "below do not happen.", notes_of(spec, "END"))
    wakeups = joined(
        "Wakeups. The waits that end at tick t end, in the order in which the jobs began them, and each of these "
        "jobs wakes (see Jobs).", notes_of(spec, "WAKE"))
    commands = joined(
        "Commands. The commands with `at=t` take effect, in file order. A RELEASE command creates its job: the "
        "simulator writes `RELEASE`, and the job moves to the station of its first operation (see Routes).",
        notes_of(spec, "COMMANDS"))
    restricted = any(d.RESTRICTS_MACHINES for d, _ in active(spec))
    candidates = ("the queue of the station holds a job that can start on an idle machine of the station, the "
                  "first such job in rule order" if restricted else
                  "the queue of the station is not empty, the first job of the queue in rule order")
    preempt = ("\n   - Otherwise, the first job of the queue in rule order can preempt a job on a machine of the "
               "station when a rule of the Dispatching rule section allows it. Then the simulator writes `PREEMPT "
               "<job> <machine>` for the job on the machine, which leaves the machine and enters the queue, and "
               "the preempting job starts its operation on that machine, with its `START` event; the rule order is "
               "not computed again in between." + (
                   " As the job on the machine leaves it, the rules of other sections can make the preempting job "
                   "terminate or leave the queue before it starts: then it does not start, the machine is idle, and "
                   "the simulator goes on with the dispatch of the station." if preempting_job_can_fail(spec) else "")
               if spec.preempts() else "")
    repeat = "until neither case applies" if spec.preempts() else "as long as it applies"
    dispatch = with_paragraph(
        "Dispatch. For each station in turn, in the order of the station letters, the simulator repeats the "
        f"following {repeat}:\n"
        f"   - When a machine of the station is idle and {candidates} starts its operation: the simulator writes "
        "`START <job> <machine>`, and the job leaves the queue." + machine_choice(spec) + preempt,
        notes_of(spec, "DISPATCH"))
    run = joined(
        "Run. Every job on a machine is processed for tick t: its ticks left of its operation go down by 1, its "
        "work time grows by 1, and the busy time of the machine grows by 1. Every job in a queue waits for tick t: "
        "its queue time grows by 1.", notes_of(spec, "RUN"))
    middle = [wakeups, commands] if spec.wake_first else [commands, wakeups]
    steps = [completion, end] + middle + [dispatch, run]
    start = notes_of(spec, "START")
    head = ("The simulation runs tick by tick, from tick 0. At the start of tick t, the simulator takes these steps "
            "in order. Every event of a step is written with tick t.")
    if start:
        head += " " + " ".join(start)
    if len(start) > 1:  # the features' START hooks run in registry order, the order of their notes
        head += (" When several of the things that these sentences describe happen at tick t, they happen one after "
                 "another, in the order of the sentences.")
    return "\n".join([head, ""] + [f"{n}. {s}" for n, s in enumerate(steps, 1)])


def transfer_rule(spec: FactorySpec) -> Optional[str]:
    """The sentence of a feature that replaces the core's transfer for moves to another station, or None."""
    return next((r for r in (d.transfer_rule(spec, p) for d, p in active(spec)) if r), None)


def moves_take_time(spec: FactorySpec) -> bool:
    """Whether a move to another station can be a wait for a move (`WAIT <job> MOVE`)."""
    return bool(spec.transfer) or transfer_rule(spec) is not None


def move_text(spec: FactorySpec) -> str:
    base = ("To move to the station of an operation, the job gets as many ticks left of its operation as the step "
            "gives")
    rules = [r for d, p in active(spec) for r in d.move_rules(spec, p)]
    if not moves_take_time(spec):
        return " ".join([base + ", and it enters the queue of that station at once."] + rules)
    other = transfer_rule(spec) or (
        f"Otherwise the move takes {ticks_text(spec.transfer)}: the job waits, the simulator writes `WAIT <job> MOVE`, "
        f"and its wait ends at tick t + {spec.transfer}, where t is the tick of the step in which it began to move. "
        "When it wakes, it enters the queue of the station it moved to.")
    return " ".join([base + ". When that station is the station of the operation that the job started last, the most "
                     "recent one, or when the job has not started an operation yet, it enters the queue of that "
                     "station at once. " + other] + rules)


def routes(spec: FactorySpec) -> str:
    letters = spec.station_names()
    bullets = [
        f"`<station><n>`, where the station is {and_list(quoted(letters), 'or')}: an operation, to be processed for "
        "n ticks on a machine of that station, n ≥ 1. The job moves to the station (see below), and the operation "
        "ends when the job has no ticks left of it, in the completion step (see Ticks).",
        " ".join(["`W<n>`: cure for n ticks, n ≥ 1. The job waits: the simulator writes `WAIT <job> CURE`. Its wait "
                  "ends at tick t + n, where t is the tick of the step in which it took the W step."]
                 + [n for d, p in active(spec) for n in d.cure_notes(spec, p)]),
    ] + [b for d, p in active(spec) for b in d.steps(spec, p)]
    return "\n".join([
        "A job takes the steps of its route in order, starting with the first one. A job goes on with its route "
        "when it is created, when it ends an operation and when its wait ends: it takes its next step. When that "
        "step is an operation, the job moves to the station of the operation. When it is another step, the job "
        "takes it at once, off any machine and queue, and then, unless the step made it wait or terminate, goes "
        "on with the step after it in the same way. A job that ends the last operation of its route finishes its "
        "route (see Termination).",
        "",
        *[f"- {b}" for b in bullets],
        "",
        move_text(spec) + " While a job is in a queue or on a machine for an operation, that operation is its "
        "operation.",
    ])


def termination(spec: FactorySpec) -> str:
    cleanups = [s for d, p in active(spec) for s in d.termination(spec, p)]
    exceptions = [s for d, p in active(spec) for s in d.finish_exceptions(spec, p)]
    text = ("A job finishes its route when it ends the last operation of its route: in the completion step, after "
            "its `FINISH` event, the simulator writes `DONE`, and the job enters the state `DONE`."
            + (f" Other sections change this rule for {and_list(exceptions)}." if exceptions else "")
            + " The tick of the step in which a job terminates is its finish tick.")
    if cleanups:
        text += ("\n\nWhen a job terminates, these things happen after its termination event, in this order:\n\n"
                 + "\n".join(f"{n}. {s}" for n, s in enumerate(cleanups, 1)))
        if any(state in FEATURE_TERMINALS for d, p in active(spec) for state, _ in d.states(spec, p)):
            text += ("\n\nWhen a job terminates during the clean-up of another job, its termination event and its "
                     "whole clean-up happen at once, before the clean-up of the other job goes on.")
    return text


def report(spec: FactorySpec) -> str:
    feats = active(spec)
    fields = [f for d, p in feats for f in d.job_fields(spec, p)]
    names = "".join(f" <{f.split(' ', 1)[0]}>" for f in fields)
    field_text = (" " + " ".join(f"The field {f}." for f in fields)) if fields else ""
    lines = [
        "`END <t>`, where t is the tick at which the simulation ended.",
        f"A line per job, in the order in which the jobs were created: `JOB <name> <state> <finish> <work> "
        f"<queue>{names}`. The state is the state of the job at the end. The finish is its finish tick, or `-` when "
        "it has not terminated. The work is its work time, the number of ticks in which a machine processed it, "
        f"and the queue is its queue time, the number of ticks it waited in queues.{field_text}",
        "A line per machine, in machine order: `MACHINE <machine> <busy> <starts>`, where busy is the number of "
        "ticks in which the machine processed a job and starts is the number of `START` events on it.",
    ] + [line for d, p in feats for line in d.report_lines(spec, p)]
    return "\n".join(["After the last event, the simulator writes the report, with these lines in this order:", ""]
                     + [f"{n}. {line}" for n, line in enumerate(lines, 1)])


CORE_SECTIONS = (
    ("Factory", factory),
    ("Workload file", workload),
    ("Output", output),
    ("Jobs", jobs),
    ("Queues", queues),
    ("Dispatching rule", dispatching),
    ("Ticks", ticks),
    ("Routes", routes),
    ("Termination", termination),
    ("Report", report),
)


def spec_sections(spec: FactorySpec) -> List[Tuple[str, str]]:
    """(title, body) of every section, in order."""
    sections = [(title, fn(spec)) for title, fn in CORE_SECTIONS]
    sections += [(d.TITLE, d.section(spec, p)) for d, p in active(spec)]
    return sections


def render_section(title: str, body: str) -> str:
    return f"## {title}\n\n{body}"


def describe_spec(spec: FactorySpec) -> str:
    return "\n\n".join([intro(spec)] + [render_section(t, b) for t, b in spec_sections(spec)]) + "\n"
