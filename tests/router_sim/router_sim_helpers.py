"""Helpers for the router_sim tests: specs with chosen features, hand-written workloads and smoke checks."""

import random
from typing import Dict, List, Optional

from staminabench.benchmarks.router_sim.changes import add_feature_step, apply_all, param_steps, telling_workload
from staminabench.benchmarks.router_sim.describe import describe_spec
from staminabench.benchmarks.router_sim.engine import run_workload
from staminabench.benchmarks.router_sim.features import BY_NAME
from staminabench.benchmarks.router_sim.sampling import sample_initial_spec
from staminabench.benchmarks.router_sim.sessions import generate_workload
from staminabench.benchmarks.router_sim.spec import RouterSpec


def spec_of(ports: int = 3, rate: int = 100, buffer: int = 600, fwd: int = 2, policy: str = "FIFO",
            drop: str = "TAIL", lookup: str = "LONGEST", ingress: str = "FIFO", send_first: bool = False,
            features: Optional[Dict[str, Dict]] = None) -> RouterSpec:
    spec = RouterSpec("Oak Gateway", ports, rate, buffer, fwd, policy, drop, lookup, ingress, send_first)
    for name, params in (features or {}).items():
        spec = spec.with_feature(name, params)
    return spec


def run(spec: RouterSpec, workload: str) -> List[str]:
    return run_workload(spec.to_dict(), [line.strip() for line in workload.strip().splitlines()])


def with_features(spec: RouterSpec, names: List[str], rnd: random.Random) -> RouterSpec:
    """`spec` with the features `names` and their requirements, each with sampled parameters, added in registry
    order."""
    wanted = set()

    def need(name):
        if name not in wanted:
            wanted.add(name)
            for r in BY_NAME[name].REQUIRES:
                need(r)
    for name in names:
        need(name)
    for name in BY_NAME:
        if name in wanted and not spec.has(name):
            spec = apply_all(spec, [add_feature_step(spec, name, rnd)])
    return spec


def smoke(names: List[str], n_specs: int = 20, n_workloads: int = 15, seed: int = 0) -> None:
    """Random specs with the features `names` (and their requirements): every workload runs and every text renders.
    Raises on any error."""
    rnd = random.Random(seed)
    for _ in range(n_specs):
        spec = with_features(sample_initial_spec(rnd), names, rnd)
        describe_spec(spec)
        for _ in range(n_workloads):
            focus = (rnd.choice(names),) if names and rnd.random() < 0.7 else ()
            run_workload(spec.to_dict(), generate_workload(spec, rnd, focus))


def witnessed_changes(name: str, n_specs: int = 10, seed: int = 0) -> Dict[str, int]:
    """For specs with feature `name` added: how often the step that adds it and each of its parameter changes has a
    witness, by step kind and summary."""
    rnd = random.Random(seed)
    found: Dict[str, int] = {}
    for _ in range(n_specs):
        spec = with_features(sample_initial_spec(rnd), list(BY_NAME[name].REQUIRES), rnd)
        step = add_feature_step(spec, name, rnd)
        after = apply_all(spec, [step])
        if telling_workload(after, spec, step.focus, rnd) is not None:
            found["add"] = found.get("add", 0) + 1
        for s in param_steps(after, rnd):
            if name not in s.entities:
                continue
            key = s.summary.split(" now ")[0]
            if telling_workload(s.patch(after), after, s.focus, rnd) is not None:
                found[key] = found.get(key, 0) + 1
    return found


def witnessed_under(name: str, setting: str, rule: str, n_specs: int = 10, seed: int = 0) -> Dict[str, int]:
    """For specs with feature `name` added and the rule `rule` of the core setting `setting` (policy, drop or lookup:
    one of the feature's rules) in force: how often each parameter change of the feature has a witness, by
    summary."""
    rnd = random.Random(seed)
    found: Dict[str, int] = {}
    for _ in range(n_specs):
        spec = with_features(sample_initial_spec(rnd), [name], rnd).set(**{setting: rule})
        for s in param_steps(spec, rnd):
            if name not in s.entities:
                continue
            key = s.summary.split(" now ")[0]
            if telling_workload(s.patch(spec), spec, s.focus, rnd) is not None:
                found[key] = found.get(key, 0) + 1
    return found
