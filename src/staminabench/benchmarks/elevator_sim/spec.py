"""The specification of one turn: the core settings and the optional features with their parameters.

ElevatorSpec is frozen and hashable. Its plain-dict form (to_dict) is what the reference simulator reads, with the
features in registry order.
"""

from dataclasses import asdict, dataclass, replace
from typing import Any, Dict, Optional, Tuple

from staminabench.benchmarks.elevator_sim.engine.core_names import CAR_LETTERS
from staminabench.benchmarks.elevator_sim.engine.features import FEATURES

CORE_POLICIES = ("NEAREST", "LEAST", "ROUND")
HORIZON = 300

Params = Tuple[Tuple[str, Any], ...]


def frozen(value):
    """Lists become tuples, so that parameter values are hashable."""
    if isinstance(value, (list, tuple)):
        return tuple(frozen(v) for v in value)
    return value


@dataclass(frozen=True)
class ElevatorSpec:
    title: str
    floors: int  # floors 0 to floors - 1
    cars: int  # cars A, B, ...
    starts: Tuple[int, ...]  # the floor of each car at tick 0, for every car letter (also those the building lacks)
    capacity: int  # the most riders a car holds
    travel: int  # ticks a car takes to travel one floor
    dwell: int  # ticks a door stays open
    policy: str  # the dispatch policy
    assign_first: bool  # the assignment step comes before the doors step
    ties: str  # ORDER: cars that a policy ranks equal go in car order; IDLE: idle cars first, then car order
    keep: bool  # a hall call keeps its car when the car closes its door at the call's floor
    stop_any: bool  # a moving car also stops for hall calls in its direction that are not assigned to it
    horizon: int = HORIZON
    features: Tuple[Tuple[str, Params], ...] = ()
    turn: int = 0  # the turn whose changes made this spec; the simulator does not read it

    def car_names(self) -> str:
        return CAR_LETTERS[:self.cars]

    def top(self) -> int:
        return self.floors - 1

    def has(self, name: str) -> bool:
        return any(n == name for n, _ in self.features)

    def params(self, name: str) -> Optional[Dict[str, Any]]:
        for n, params in self.features:
            if n == name:
                return dict(params)
        return None

    def param(self, name: str, key: str):
        return self.params(name)[key]

    def with_feature(self, name: str, params: Dict[str, Any]) -> "ElevatorSpec":
        features = dict(self.features)
        features[name] = tuple(sorted((k, frozen(v)) for k, v in params.items()))
        order = list(FEATURES)
        return replace(self, features=tuple(sorted(features.items(), key=lambda item: order.index(item[0]))))

    def without_feature(self, name: str) -> "ElevatorSpec":
        assert self.has(name), name
        return replace(self, features=tuple(item for item in self.features if item[0] != name))

    def with_param(self, name: str, key: str, value) -> "ElevatorSpec":
        params = self.params(name)
        params[key] = value
        return self.with_feature(name, params)

    def set(self, **core) -> "ElevatorSpec":
        return replace(self, **core)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["starts"] = list(self.starts)
        d["features"] = {name: {k: v for k, v in params} for name, params in self.features}
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "ElevatorSpec":
        core = {k: v for k, v in d.items() if k != "features"}
        core["starts"] = tuple(core["starts"])
        spec = cls(**core)
        for name, params in d["features"].items():
            spec = spec.with_feature(name, params)
        return spec
