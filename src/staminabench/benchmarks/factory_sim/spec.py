"""The specification of one turn: the core settings and the optional features with their parameters.

FactorySpec is frozen and hashable. Its plain-dict form (to_dict) is what the reference simulator reads, with the
features in registry order.
"""

from dataclasses import asdict, dataclass, replace
from typing import Any, Dict, Optional, Tuple

from staminabench.benchmarks.factory_sim.engine.core_names import STATION_LETTERS
from staminabench.benchmarks.factory_sim.engine.features import FEATURES

CORE_RULES = ("FIFO", "SPT", "PRIORITY")
HORIZON = 400

Params = Tuple[Tuple[str, Any], ...]


def frozen(value):
    """Lists become tuples, so that parameter values are hashable."""
    if isinstance(value, (list, tuple)):
        return tuple(frozen(v) for v in value)
    return value


@dataclass(frozen=True)
class FactorySpec:
    title: str
    stations: Tuple[int, ...]  # the number of machines of each station, A first
    rule: str  # the dispatching rule
    preempt: bool  # the PRIORITY rule preempts
    urgent: str  # HIGH: a larger priority number is more urgent; LOW: a smaller one
    preempted_to: str  # HEAD or TAIL: where a preempted job enters the queue
    resume: bool  # a preempted job keeps the progress of its operation
    wake_first: bool  # the wakeups step comes before the commands step
    machine_pick: str  # LOWEST idle machine, or the machine IDLE the longest
    transfer: int  # ticks a job takes to move to another station
    ties: str  # QUEUE: jobs that a rule ranks equal keep their queue order; CREATION: they go in creation order
    horizon: int = HORIZON
    features: Tuple[Tuple[str, Params], ...] = ()
    turn: int = 0  # the turn whose changes made this spec; the simulator does not read it

    def station_names(self) -> str:
        return STATION_LETTERS[:len(self.stations)]

    def machine_names(self) -> Tuple[str, ...]:
        return tuple(f"{s}{k}" for s, n in zip(self.station_names(), self.stations) for k in range(1, n + 1))

    def has(self, name: str) -> bool:
        return any(n == name for n, _ in self.features)

    def params(self, name: str) -> Optional[Dict[str, Any]]:
        for n, params in self.features:
            if n == name:
                return dict(params)
        return None

    def param(self, name: str, key: str):
        return self.params(name)[key]

    def with_feature(self, name: str, params: Dict[str, Any]) -> "FactorySpec":
        features = dict(self.features)
        features[name] = tuple(sorted((k, frozen(v)) for k, v in params.items()))
        order = list(FEATURES)
        return replace(self, features=tuple(sorted(features.items(), key=lambda item: order.index(item[0]))))

    def without_feature(self, name: str) -> "FactorySpec":
        assert self.has(name), name
        return replace(self, features=tuple(item for item in self.features if item[0] != name))

    def with_param(self, name: str, key: str, value) -> "FactorySpec":
        params = self.params(name)
        params[key] = value
        return self.with_feature(name, params)

    def set(self, **core) -> "FactorySpec":
        return replace(self, **core)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["stations"] = list(self.stations)
        d["features"] = {name: {k: v for k, v in params} for name, params in self.features}
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "FactorySpec":
        core = {k: v for k, v in d.items() if k != "features"}
        core["stations"] = tuple(core["stations"])
        spec = cls(**core)
        for name, params in d["features"].items():
            spec = spec.with_feature(name, params)
        return spec

    def rule_preempts(self) -> bool:
        """Whether the dispatching rule in force can preempt a job on a machine."""
        if self.rule == "PRIORITY":
            return self.preempt
        if self.rule in CORE_RULES:
            return False
        from staminabench.benchmarks.factory_sim.features import rule_owner
        return rule_owner(self).preempts(self)

    def preempts(self) -> bool:
        """Whether a queued job can preempt a job on a machine: by the rule or by a feature's rule."""
        from staminabench.benchmarks.factory_sim.features import active
        return self.rule_preempts() or any(d.adds_preemption(self, p) for d, p in active(self))
