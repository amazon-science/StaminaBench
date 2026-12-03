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

from staminabench.benchmarks.warehouse_sim.describe import and_list, render_section, spec_sections, ticks_text
from staminabench.benchmarks.warehouse_sim.engine import run_workload
from staminabench.benchmarks.warehouse_sim.engine.core_names import PICKER_NAMES
from staminabench.benchmarks.warehouse_sim.features import BY_NAME, DEFS, active, all_lot_policies, all_policies
from staminabench.benchmarks.warehouse_sim.sampling import MAX_PICKERS, MIN_PICKERS
from staminabench.benchmarks.warehouse_sim.sessions import generate_workload
from staminabench.benchmarks.warehouse_sim.spec import CORE_LOT_POLICIES, CORE_POLICIES, FILLS, WarehouseSpec

WITNESS_TRIES = 40
# 5 features per turn, so that the catalog is on by turn 18 and the code of turn 20 has it all (factory_sim version
# 2: with 69 features and 4 per turn its code had 1,923 lines at turn 20, with 84 and 5 per turn 2,410; elevator_sim,
# 73 features, 2,026).
FEATURES_PER_TURN = 5
# Every turn from REMOVALS_FROM on removes up to this many features, and as a removed feature is addable again, the
# next turn adds it back with new parameters.
REMOVALS_PER_TURN = 3
REMOVALS_FROM = 21  # the first turn that can remove features, so that the code of turn 20 has every feature


@dataclass(frozen=True)
class Step:
    kind: str
    summary: str  # one sentence, without the sections and the final period
    patch: Callable[[WarehouseSpec], WarehouseSpec]
    focus: Tuple[str, ...]
    entities: Tuple[str, ...]  # what it touches: core settings and features


@dataclass
class TurnChange:
    before: WarehouseSpec
    steps: List[Step]
    after: WarehouseSpec
    witnesses: List[List[str]] = field(default_factory=list)  # one workload per step
    sections: List[List[str]] = field(default_factory=list)  # the titles of the sections each step changes

    def without(self, n: int) -> WarehouseSpec:
        spec = self.before
        for k, step in enumerate(self.steps):
            if k != n:
                spec = step.patch(spec)
        return spec

    def summaries(self) -> List[str]:
        return [s.summary for s in self.steps]


def apply_all(spec: WarehouseSpec, steps: List[Step]) -> WarehouseSpec:
    for step in steps:
        spec = step.patch(spec)
    return spec


# ----------------------------------------------------------------------
# Core changes
# ----------------------------------------------------------------------

def core_setter(key: str, value) -> Callable[[WarehouseSpec], WarehouseSpec]:
    return lambda spec: spec.set(**{key: value})


def policy_entity(policy: str) -> str:
    """The entity of one policy: a step that removes the feature of a policy cannot go with a switch to it."""
    return f"policy={policy}"


def lot_policy_entity(policy: str) -> str:
    return f"lots={policy}"


def set_policy(spec: WarehouseSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([r for r in all_policies(spec) if r != spec.policy])
    return Step("set_policy", f"The allocation policy changes from `{spec.policy}` to `{new}`",
                core_setter("policy", new), ("scarce",), ("policy", policy_entity(new)))


def set_lots(spec: WarehouseSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([r for r in all_lot_policies(spec) if r != spec.lots])
    return Step("set_lots", f"The lot policy changes from `{spec.lots}` to `{new}`", core_setter("lots", new),
                ("late",), ("lots", lot_policy_entity(new)))


def set_fill(spec: WarehouseSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([f for f in FILLS if f != spec.fill])
    return Step("set_fill", f"The fill rule of the allocation changes from `{spec.fill}` to `{new}`",
                core_setter("fill", new), ("scarce",), ("fill",))


def set_ship(spec: WarehouseSpec, rnd: random.Random) -> Optional[Step]:
    new = "PARTIAL" if spec.ship == "COMPLETE" else "COMPLETE"
    return Step("set_ship", f"The shipping rule changes from `{spec.ship}` to `{new}`", core_setter("ship", new),
                ("scarce",), ("ship",))


def toggle_pick_first(spec: WarehouseSpec, rnd: random.Random) -> Optional[Step]:
    summary = ("The allocation step now comes before the picking step" if spec.pick_first else
               "The picking step now comes before the allocation step")
    return Step("toggle_pick_first", summary, core_setter("pick_first", not spec.pick_first), ("burst",),
                ("pick_first",))


def set_tasks(spec: WarehouseSpec, rnd: random.Random) -> Optional[Step]:
    new = "ORDER" if spec.tasks == "FIFO" else "FIFO"
    return Step("set_tasks", f"The task order changes from `{spec.tasks}` to `{new}`", core_setter("tasks", new),
                ("burst",), ("tasks",))


def set_pickers(spec: WarehouseSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([v for v in (spec.pickers - 1, spec.pickers + 1) if MIN_PICKERS <= v <= MAX_PICKERS])
    if new > spec.pickers:
        summary = (f"The warehouse now has {new} pickers instead of {spec.pickers}: picker {PICKER_NAMES[new - 1]} is "
                   "added, and it is idle at tick 0")
    else:
        summary = (f"The warehouse now has {new} {'picker' if new == 1 else 'pickers'} instead of {spec.pickers}: "
                   f"picker {PICKER_NAMES[new]} is removed")
    return Step("set_pickers", summary, core_setter("pickers", new), ("burst",), ("pickers",))


def set_pick_ticks(spec: WarehouseSpec, rnd: random.Random) -> Optional[Step]:
    new = rnd.choice([v for v in (1, 2, 3) if v != spec.pick_ticks])
    return Step("set_pick_ticks", f"A picker now takes {ticks_text(new)} to pick a task, instead of "
                f"{ticks_text(spec.pick_ticks)}", core_setter("pick_ticks", new), ("burst",), ("pick_ticks",))


# The weights follow the failure rates that earlier kernel_sim runs measured per kind of change: a new policy and the
# order of two steps of a tick failed most often.
CORE_CHANGES = {
    "set_policy": (set_policy, 10.0),
    "set_lots": (set_lots, 4.0),
    "set_fill": (set_fill, 3.0),
    "set_ship": (set_ship, 2.0),
    "toggle_pick_first": (toggle_pick_first, 3.0),
    "set_tasks": (set_tasks, 2.0),
    "set_pickers": (set_pickers, 1.0),
    "set_pick_ticks": (set_pick_ticks, 1.5),
}
PARAM_WEIGHT = 1.5  # weight of a change of a rule of one feature
NUMBER_WEIGHT = 0.3  # weight of a change of a number of one feature, such as a timeout
# The core changes reach every feature (a new policy, the order of the steps), so they keep at least this share of
# the weight however many parameter changes the features offer.
CORE_SHARE = 0.6


# ----------------------------------------------------------------------
# Feature changes
# ----------------------------------------------------------------------

def add_feature_step(spec: WarehouseSpec, name: str, rnd: random.Random) -> Step:
    """The step that adds feature `name`. A feature with policies also puts its first policy in force (and one with
    lot policies its first lot policy), so that the step is observable and the policy is never added without being
    used."""
    d = BY_NAME[name]
    params = d.sample_params(spec, rnd)
    core = {}
    entities = (name,)
    if d.POLICIES:
        core["policy"] = d.POLICIES[0]
        entities += ("policy",)
    if d.LOT_POLICIES:
        core["lots"] = d.LOT_POLICIES[0]
        entities += ("lots",)
    return Step("add_feature", d.ADDED, lambda s: s.with_feature(name, params).set(**core), (name,), entities)


def removable(spec: WarehouseSpec) -> List[str]:
    """The features that a turn can remove: no other feature that is on requires them."""
    required = {r for d, _ in active(spec) for r in d.REQUIRES}
    return [d.NAME for d, _ in active(spec) if d.NAME not in required]


def remove_feature_step(spec: WarehouseSpec, name: str) -> Step:
    """The step that removes feature `name`. A feature whose policy (or lot policy) is in force is removed together
    with a switch to a policy of the core, so that the step touches the policy too. The removal of a feature whose
    policies are not in force can go with a switch to any other policy."""
    d = BY_NAME[name]
    summary = (f"The simulator no longer has the rules of the section {d.TITLE}: that section is removed from the "
               "specification, and so is everything that the other sections said about them")
    core = {}
    entities = (name,)
    if spec.policy in d.POLICIES:
        core["policy"] = next(r for r in CORE_POLICIES if r != spec.policy)
        summary += f", and the allocation policy changes from `{spec.policy}` to `{core['policy']}`"
        entities += ("policy",)
    else:
        entities += tuple(policy_entity(policy) for policy in d.POLICIES)
    if spec.lots in d.LOT_POLICIES:
        core["lots"] = next(r for r in CORE_LOT_POLICIES if r != spec.lots)
        summary += f", and the lot policy changes from `{spec.lots}` to `{core['lots']}`"
        entities += ("lots",)
    else:
        entities += tuple(lot_policy_entity(policy) for policy in d.LOT_POLICIES)
    return Step("remove_feature", summary, lambda s: s.without_feature(name).set(**core), ("scarce",), entities)


def param_steps(spec: WarehouseSpec, rnd: random.Random) -> List[Step]:
    return [step for step, _ in weighted_param_steps(spec, rnd)]


def weighted_param_steps(spec: WarehouseSpec, rnd: random.Random) -> List[Tuple[Step, float]]:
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

def tries_rng(spec: WarehouseSpec, n: int, salt: str) -> random.Random:
    key = f"{hash_spec(spec)}|{n}|{salt}".encode()
    return random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8], "big"))


def hash_spec(spec: WarehouseSpec) -> str:
    """The hash of the rules of `spec`, whatever its turn."""
    return hashlib.sha256(repr(spec.set(turn=0)).encode()).hexdigest()[:16]


def telling_workload(spec: WarehouseSpec, other: WarehouseSpec, focus: Tuple[str, ...], rnd: random.Random,
                     tries: int = WITNESS_TRIES) -> Optional[List[str]]:
    """A workload whose output under `spec` differs from its output under `other`, or None."""
    a, b = spec.to_dict(), other.to_dict()
    for k in range(tries):
        workload = generate_workload(spec, rnd, focus if k % 3 != 2 else ())
        if run_workload(a, workload) != run_workload(b, workload, lenient=True):
            return workload
    return None


def changed_sections(old: WarehouseSpec, new: WarehouseSpec) -> List[str]:
    before = dict(spec_sections(old))
    return [title for title, body in spec_sections(new) if before.get(title) != body]


def candidate_steps(spec: WarehouseSpec, rnd: random.Random) -> List[Tuple[Step, float]]:
    core = []
    for kind, (fn, weight) in CORE_CHANGES.items():
        step = fn(spec, rnd)
        if step is not None:
            core.append((step, weight))
    params = weighted_param_steps(spec, rnd)
    core_total = sum(w for _, w in core)
    scale = max(1.0, CORE_SHARE / (1 - CORE_SHARE) * sum(w for _, w in params) / core_total)
    return [(s, w * scale) for s, w in core] + params


def sample_changes(rnd: random.Random, spec: WarehouseSpec, n_changes: int) -> TurnChange:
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


def verified(spec: WarehouseSpec, steps: List[Step], rnd: random.Random, rejected: set) -> List[Step]:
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
