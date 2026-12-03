"""The specification of one turn: the core settings and the optional features with their parameters.

SimSpec is frozen and hashable. Its plain-dict form (to_dict) is what the reference simulator reads, with the
features in registry order.
"""

from dataclasses import asdict, dataclass, replace
from typing import Any, Dict, Optional, Tuple

from staminabench.benchmarks.kernel_sim.engine.features import FEATURES

CORE_POLICIES = ("FCFS", "RR", "PRIORITY")
URGENCIES = ("HIGH", "LOW")
PLACES = ("HEAD", "TAIL")
CPU_PICKS = ("LOWEST", "LAST")
HORIZON = 400

Params = Tuple[Tuple[str, Any], ...]


def frozen(value):
    """Lists become tuples, so that parameter values are hashable."""
    if isinstance(value, (list, tuple)):
        return tuple(frozen(v) for v in value)
    return value


@dataclass(frozen=True)
class SimSpec:
    title: str
    cpus: int
    policy: str
    slice: int
    preempt: bool  # the PRIORITY policy preempts
    urgent: str  # HIGH: a larger priority number is more urgent; LOW: a smaller one
    preempted_to: str  # where a preempted process enters the ready queue
    keep_slice: bool  # a preempted process keeps its time slice
    wake_first: bool  # the wakeup step comes before the command step
    cpu_pick: str  # LOWEST idle CPU, or the LAST CPU the process ran on when idle
    horizon: int = HORIZON
    features: Tuple[Tuple[str, Params], ...] = ()
    turn: int = 0  # the turn whose changes made this spec; the simulator does not read it

    def has(self, name: str) -> bool:
        return any(n == name for n, _ in self.features)

    def params(self, name: str) -> Optional[Dict[str, Any]]:
        for n, params in self.features:
            if n == name:
                return dict(params)
        return None

    def param(self, name: str, key: str):
        return self.params(name)[key]

    def with_feature(self, name: str, params: Dict[str, Any]) -> "SimSpec":
        features = dict(self.features)
        features[name] = tuple(sorted((k, frozen(v)) for k, v in params.items()))
        order = list(FEATURES)
        return replace(self, features=tuple(sorted(features.items(), key=lambda item: order.index(item[0]))))

    def without_feature(self, name: str) -> "SimSpec":
        assert self.has(name), name
        return replace(self, features=tuple(item for item in self.features if item[0] != name))

    def with_param(self, name: str, key: str, value) -> "SimSpec":
        params = self.params(name)
        params[key] = value
        return self.with_feature(name, params)

    def set(self, **core) -> "SimSpec":
        return replace(self, **core)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["features"] = {name: {k: v for k, v in params} for name, params in self.features}
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "SimSpec":
        core = {k: v for k, v in d.items() if k != "features"}
        spec = cls(**core)
        for name, params in d["features"].items():
            spec = spec.with_feature(name, params)
        return spec

    def policy_preempts(self) -> bool:
        """Whether the policy in force can preempt a running process."""
        if self.policy == "PRIORITY":
            return self.preempt
        if self.policy in CORE_POLICIES:
            return False
        from staminabench.benchmarks.kernel_sim.features import policy_owner
        return policy_owner(self).preempts(self)

    def preempts(self) -> bool:
        """Whether a ready process can preempt a running one: by the policy or by a feature's rule."""
        from staminabench.benchmarks.kernel_sim.features import active
        return self.policy_preempts() or any(d.adds_preemption(self, p) for d, p in active(self))

    def sliced(self) -> bool:
        """Whether the policy in force has time slices."""
        if self.policy in CORE_POLICIES:
            return self.policy != "FCFS"
        from staminabench.benchmarks.kernel_sim.features import policy_owner
        return policy_owner(self).sliced(self)

    def uses_core_slice(self) -> bool:
        """Whether the time slices of the policy in force come from the core setting `slice`."""
        if self.policy in CORE_POLICIES:
            return self.policy != "FCFS"
        from staminabench.benchmarks.kernel_sim.features import policy_owner
        return policy_owner(self).uses_core_slice(self)
