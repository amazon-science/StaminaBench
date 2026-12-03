"""The change catalog, the sampling of a turn and the turn message.

A change is a Step: a patch that maps a spec to the spec with the change, a one-sentence summary and the focus of
the workloads that test it. A turn applies its steps in order. Two steps of a turn never touch the same entity (a
core setting or a feature), and a step only changes features that were on before the turn, so every step can be
undone on its own: `without(n)` applies every other patch to the spec before the turn.

Every step of a turn has a witness: a workload whose output under the spec after the turn differs from its output
under the spec with that step undone. A step without one is dropped and another is sampled, so every change of a
turn is tested and no change is invisible.
"""

import hashlib
import random
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from staminabench.benchmarks.router_sim.describe import and_list, render_section, spec_sections
from staminabench.benchmarks.router_sim.engine import run_workload
from staminabench.benchmarks.router_sim.engine.core_names import PORT_NAMES
from staminabench.benchmarks.router_sim.features import BY_NAME, DEFS, active, all_drops, all_lookups, all_policies
from staminabench.benchmarks.router_sim.sampling import BUFFERS, FWDS, MAX_PORTS, MIN_PORTS, RATES
from staminabench.benchmarks.router_sim.sessions import generate_workload
from staminabench.benchmarks.router_sim.spec import CORE_DROPS, CORE_LOOKUPS, CORE_POLICIES, INGRESS, RouterSpec
from staminabench.benchmarks.router_sim.texts import packets_text

WITNESS_TRIES = 40
# 5 features per turn, so that the catalog is on by turn 18 and the code of turn 20 has it all (factory_sim version
# 2: with 69 features and 4 per turn its code had 1,923 lines at turn 20, with 84 and 5 per turn 2,410; warehouse_sim,
# 83 features, 2,041 to 2,472).
FEATURES_PER_TURN = 5
# Every turn from REMOVALS_FROM on removes up to this many features, and as a removed feature is addable again, the
# next turn adds it back with new parameters.
REMOVALS_PER_TURN = 3
REMOVALS_FROM = 21  # the first turn that can remove features, so that the code of turn 20 has every feature


@dataclass(frozen=True)
class Step:
    kind: str
    summary: str  # one sentence, without the sections and the final period
    patch: Callable[[RouterSpec], RouterSpec]
    focus: Tuple[str, ...]
    entities: Tuple[str, ...]  # what it touches: core settings and features


@dataclass
class TurnChange:
    before: RouterSpec
    steps: List[Step]
    after: RouterSpec
    witnesses: List[List[str]] = field(default_factory=list)  # one workload per step
    sections: List[List[str]] = field(default_factory=list)  # the titles of the sections each step changes

    def without(self, n: int) -> RouterSpec:
        spec = self.before
        for k, step in enumerate(self.steps):
            if k != n:
                spec = step.patch(spec)
        return spec

    def summaries(self) -> List[str]:
        return [s.summary for s in self.steps]


def apply_all(spec: RouterSpec, steps: List[Step]) -> RouterSpec:
    for step in steps:
        spec = step.patch(spec)
    return spec


# ----------------------------------------------------------------------
# Core changes
# ----------------------------------------------------------------------

def core_setter(key: str, value) -> Callable[[RouterSpec], RouterSpec]:
    return lambda spec: spec.set(**{key: value})


def rule_entity(setting: str, rule: str) -> str:
    """The entity of one policy or rule: a step that removes the feature of a rule cannot go with a switch to it."""
    return f"{setting}={rule}"


def set_policy(spec: RouterSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([r for r in all_policies(spec) if r != spec.policy])
    return Step("set_policy", f"The scheduling policy changes from `{spec.policy}` to `{new}`",
                core_setter("policy", new), ("congest",), ("policy", rule_entity("policy", new)))


def set_drop(spec: RouterSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([r for r in all_drops(spec) if r != spec.drop])
    return Step("set_drop", f"The drop rule of the queues changes from `{spec.drop}` to `{new}`",
                core_setter("drop", new), ("congest",), ("drop", rule_entity("drop", new)))


def set_lookup(spec: RouterSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([r for r in all_lookups(spec) if r != spec.lookup])
    return Step("set_lookup", f"The lookup rule of the routes changes from `{spec.lookup}` to `{new}`",
                core_setter("lookup", new), ("flap",), ("lookup", rule_entity("lookup", new)))


def set_ingress(spec: RouterSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([r for r in INGRESS if r != spec.ingress])
    return Step("set_ingress", f"The ingress order of the forwarding step changes from `{spec.ingress}` to `{new}`",
                core_setter("ingress", new), ("burst",), ("ingress",))


def toggle_send_first(spec: RouterSpec, rnd: random.Random) -> Optional[Step]:
    summary = ("The forwarding step now comes before the sending step" if spec.send_first else
               "The sending step now comes before the forwarding step")
    return Step("toggle_send_first", summary, core_setter("send_first", not spec.send_first), ("burst",),
                ("send_first",))


def set_ports(spec: RouterSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([v for v in (spec.ports - 1, spec.ports + 1) if MIN_PORTS <= v <= MAX_PORTS])
    if new > spec.ports:
        summary = (f"The router now has {new} ports instead of {spec.ports}: port {PORT_NAMES[new - 1]} is added, "
                   "and it is idle at tick 0")
    else:
        summary = f"The router now has {new} ports instead of {spec.ports}: port {PORT_NAMES[new]} is removed"
    return Step("set_ports", summary, core_setter("ports", new), ("burst",), ("ports",))


def set_rate(spec: RouterSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([v for v in RATES if v != spec.rate])
    return Step("set_rate", f"A port now sends {new} bytes per tick instead of {spec.rate}", core_setter("rate", new),
                ("big",), ("rate",))


def set_buffer(spec: RouterSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([v for v in BUFFERS if v != spec.buffer])
    return Step("set_buffer", f"The queue of a port now has room for {new} bytes instead of {spec.buffer}",
                core_setter("buffer", new), ("congest",), ("buffer",))


def set_fwd(spec: RouterSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([v for v in FWDS if v != spec.fwd])
    return Step("set_fwd", f"The forwarding step now takes up to {packets_text(new)} per tick instead of "
                f"{spec.fwd}", core_setter("fwd", new), ("burst",), ("fwd",))


# The weights follow the failure rates that earlier kernel_sim runs measured per kind of change: a new policy and the
# order of two steps of a tick failed most often.
CORE_CHANGES = {
    "set_policy": (set_policy, 10.0),
    "set_drop": (set_drop, 4.0),
    "set_lookup": (set_lookup, 3.0),
    "set_ingress": (set_ingress, 3.0),
    "toggle_send_first": (toggle_send_first, 3.0),
    "set_ports": (set_ports, 1.0),
    "set_rate": (set_rate, 1.0),
    "set_buffer": (set_buffer, 1.0),
    "set_fwd": (set_fwd, 1.0),
}
PARAM_WEIGHT = 1.5  # weight of a change of a rule of one feature
NUMBER_WEIGHT = 0.3  # weight of a change of a number of one feature, such as a timeout
# The core changes reach every feature (a new policy, the order of the steps), so they keep at least this share of
# the weight however many parameter changes the features offer.
CORE_SHARE = 0.6
# The settings whose rules features add: (setting, the FeatureDef attribute, the rules of the core, its name)
RULE_SETTINGS = (("policy", "POLICIES", CORE_POLICIES, "scheduling policy"),
                 ("drop", "DROPS", CORE_DROPS, "drop rule"),
                 ("lookup", "LOOKUPS", CORE_LOOKUPS, "lookup rule"))


# ----------------------------------------------------------------------
# Feature changes
# ----------------------------------------------------------------------

def add_feature_step(spec: RouterSpec, name: str, rnd: random.Random) -> Step:
    """The step that adds feature `name`. A feature with scheduling policies also puts its first policy in force
    (and one with drop rules or lookup rules its first rule), so that the step is observable and the rule is never
    added without being used."""
    d = BY_NAME[name]
    params = d.sample_params(spec, rnd)
    core = {}
    entities = (name,)
    for setting, attr, _, _ in RULE_SETTINGS:
        if getattr(d, attr):
            core[setting] = getattr(d, attr)[0]
            entities += (setting,)
    return Step("add_feature", d.ADDED, lambda s: s.with_feature(name, params).set(**core), (name,), entities)


def removable(spec: RouterSpec) -> List[str]:
    """The features that a turn can remove: no other feature that is on requires them."""
    required = {r for d, _ in active(spec) for r in d.REQUIRES}
    return [d.NAME for d, _ in active(spec) if d.NAME not in required]


def remove_feature_step(spec: RouterSpec, name: str) -> Step:
    """The step that removes feature `name`. A feature whose rule is in force (a scheduling policy, a drop rule or a
    lookup rule) is removed together with a switch to a rule of the core, so that the step touches the setting too.
    The removal of a feature whose rules are not in force can go with a switch to any other rule."""
    d = BY_NAME[name]
    summary = (f"The simulator no longer has the rules of the section {d.TITLE}: that section is removed from the "
               "specification, and so is everything that the other sections said about them")
    core = {}
    entities = (name,)
    for setting, attr, core_rules, title in RULE_SETTINGS:
        current = getattr(spec, setting)
        if current in getattr(d, attr):
            core[setting] = next(r for r in core_rules if r != current)
            summary += f", and the {title} changes from `{current}` to `{core[setting]}`"
            entities += (setting,)
        else:
            entities += tuple(rule_entity(setting, rule) for rule in getattr(d, attr))
    return Step("remove_feature", summary, lambda s: s.without_feature(name).set(**core), ("congest",), entities)


def param_steps(spec: RouterSpec, rnd: random.Random) -> List[Step]:
    return [step for step, _ in weighted_param_steps(spec, rnd)]


def weighted_param_steps(spec: RouterSpec, rnd: random.Random) -> List[Tuple[Step, float]]:
    """The parameter changes of the features of `spec`, each with its sampling weight."""
    steps = []
    for d, p in active(spec):
        for change in d.param_changes(spec, p, rnd):
            step = Step("change_param", change.summary,
                        lambda s, name=d.NAME, key=change.key, value=change.value: s.with_param(name, key, value),
                        (d.NAME,), (d.NAME,))
            steps.append((step, NUMBER_WEIGHT if numeric(change.value) else PARAM_WEIGHT))
    return steps


def numeric(value) -> bool:
    """Whether a parameter value is a number or a sequence of numbers, such as a timeout or the sizes of barriers."""
    if isinstance(value, (tuple, list)):
        return all(numeric(v) for v in value)
    return isinstance(value, int) and not isinstance(value, bool)


# ----------------------------------------------------------------------
# Witnesses and the turn
# ----------------------------------------------------------------------

def tries_rng(spec: RouterSpec, n: int, salt: str) -> random.Random:
    key = f"{hash_spec(spec)}|{n}|{salt}".encode()
    return random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8], "big"))


def hash_spec(spec: RouterSpec) -> str:
    """The hash of the rules of `spec`, whatever its turn."""
    return hashlib.sha256(repr(spec.set(turn=0)).encode()).hexdigest()[:16]


def telling_workload(spec: RouterSpec, other: RouterSpec, focus: Tuple[str, ...], rnd: random.Random,
                     tries: int = WITNESS_TRIES) -> Optional[List[str]]:
    """A workload whose output under `spec` differs from its output under `other`, or None."""
    a, b = spec.to_dict(), other.to_dict()
    for k in range(tries):
        workload = generate_workload(spec, rnd, focus if k % 3 != 2 else ())
        if run_workload(a, workload) != run_workload(b, workload, lenient=True):
            return workload
    return None


def changed_sections(old: RouterSpec, new: RouterSpec) -> List[str]:
    before = dict(spec_sections(old))
    return [title for title, body in spec_sections(new) if before.get(title) != body]


def candidate_steps(spec: RouterSpec, rnd: random.Random) -> List[Tuple[Step, float]]:
    core = []
    for kind, (fn, weight) in CORE_CHANGES.items():
        step = fn(spec, rnd)
        if step is not None:
            core.append((step, weight))
    params = weighted_param_steps(spec, rnd)
    core_total = sum(w for _, w in core)
    scale = max(1.0, CORE_SHARE / (1 - CORE_SHARE) * sum(w for _, w in params) / core_total)
    return [(s, w * scale) for s, w in core] + params


def sample_changes(rnd: random.Random, spec: RouterSpec, n_changes: int) -> TurnChange:
    """Up to `n_changes` steps: FEATURES_PER_TURN features while the catalog lasts, then other changes, each with a
    witness."""
    steps: List[Step] = []
    used: set = set()
    addable = [d.NAME for d in DEFS if not spec.has(d.NAME) and d.available(spec)]
    rnd.shuffle(addable)
    for name in addable:
        if len(steps) == FEATURES_PER_TURN:
            break
        step = add_feature_step(spec, name, rnd)
        if used & set(step.entities):
            continue
        after = apply_all(spec, steps + [step])
        if telling_workload(after, apply_all(spec, steps), step.focus, tries_rng(after, len(steps), "add")):
            steps.append(step)
            used |= set(step.entities)
    rejected = set()
    steps = verified(spec, steps, rnd, rejected)
    used = {e for s in steps for e in s.entities}
    if spec.turn + 1 >= REMOVALS_FROM:
        added = apply_all(spec, steps)
        names = [n for n in removable(added) if spec.has(n)]  # not one that a feature added in this turn requires
        rnd.shuffle(names)
        for name in names:
            if sum(s.kind == "remove_feature" for s in steps) == REMOVALS_PER_TURN:
                break
            step = remove_feature_step(spec, name)
            if used & set(step.entities):
                continue
            after = apply_all(spec, steps + [step])
            if telling_workload(after, apply_all(spec, steps), step.focus, tries_rng(after, len(steps), "remove")):
                steps.append(step)
                used |= set(step.entities)
    for _ in range(4 * n_changes):
        steps = verified(spec, steps, rnd, rejected)
        used = {e for s in steps for e in s.entities}
        if len(steps) >= n_changes:
            break
        candidates = [(s, w) for s, w in candidate_steps(spec, rnd)
                      if not used & set(s.entities) and (s.kind, s.summary) not in rejected]
        if not candidates:
            break
        step = rnd.choices([s for s, _ in candidates], weights=[w for _, w in candidates])[0]
        steps.append(step)
    steps = verified(spec, steps, rnd, rejected)[:n_changes]
    if not steps:
        raise RuntimeError("no change of the turn has a witness")
    turn = TurnChange(before=spec, steps=steps, after=apply_all(spec, steps).set(turn=spec.turn + 1))
    for n, step in enumerate(turn.steps):
        undone = turn.without(n)
        witness = telling_workload(turn.after, undone, step.focus, tries_rng(turn.after, n, "witness"))
        assert witness is not None, f"step {step.kind} lost its witness"
        turn.witnesses.append(witness)
        turn.sections.append(changed_sections(undone, turn.after))
    return turn


def verified(spec: RouterSpec, steps: List[Step], rnd: random.Random, rejected: set) -> List[Step]:
    """The steps without those that have no witness in the turn of all of them, repeated until every one has one."""
    while steps:
        after = apply_all(spec, steps)
        kept = []
        for n, step in enumerate(steps):
            undone = apply_all(spec, steps[:n] + steps[n + 1:])
            if telling_workload(after, undone, step.focus, tries_rng(after, n, "witness")) is not None:
                kept.append(step)
            else:
                rejected.add((step.kind, step.summary))
        if len(kept) == len(steps):
            return kept
        steps = kept
    return steps


def describe_turn(turn: TurnChange) -> str:
    lines = []
    for n, (step, sections) in enumerate(zip(turn.steps, turn.sections), 1):
        see = f" (see {and_list(sections)})" if sections else ""
        lines.append(f"{n}. {step.summary}{see}.")
    changed = changed_sections(turn.before, turn.after)
    for titles in turn.sections:
        changed += [t for t in titles if t not in changed]
    after = dict(spec_sections(turn.after))
    order = [t for t, _ in spec_sections(turn.after)]
    texts = [render_section(t, after[t]) for t in order if t in changed]
    removed = [t for t, _ in spec_sections(turn.before) if t not in after]
    gone = ""
    if len(removed) == 1:
        gone = f" The section {removed[0]} is removed from the specification, with all its rules."
    elif removed:
        gone = f" The sections {and_list(removed)} are removed from the specification, with all their rules."
    return "\n".join(lines) + (
        "\n\nThe full new text of every section of the specification that changed this turn follows, after the line "
        f"`---`.{gone} Sections not listed are unchanged.\n\n---\n\n" + "\n\n".join(texts))
