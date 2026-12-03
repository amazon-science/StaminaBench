"""The specification of one turn: the core settings and the optional features with their parameters.

RouterSpec is frozen and hashable. Its plain-dict form (to_dict) is what the reference simulator reads, with the
features in registry order.
"""

from dataclasses import asdict, dataclass, replace
from typing import Any, Dict, Optional, Tuple

from staminabench.benchmarks.router_sim.engine.core_names import PORT_NAMES
from staminabench.benchmarks.router_sim.engine.features import FEATURES

CORE_POLICIES = ("FIFO", "PRIORITY", "SHORTEST")
CORE_DROPS = ("TAIL", "HEAD", "LOWEST")
CORE_LOOKUPS = ("LONGEST", "FIRST", "LAST")
INGRESS = ("FIFO", "PRIORITY", "ROUND")

Params = Tuple[Tuple[str, Any], ...]


def frozen(value):
    """Lists become tuples, so that parameter values are hashable."""
    if isinstance(value, (list, tuple)):
        return tuple(frozen(v) for v in value)
    return value


@dataclass(frozen=True)
class RouterSpec:
    title: str
    ports: int  # ports P1, P2, ...
    rate: int  # bytes that a port sends per tick
    buffer: int  # bytes that the queue of a port holds
    fwd: int  # packets that the forwarding step takes per tick
    policy: str  # the scheduling policy: the order in which a port sends the packets of its queue
    drop: str  # the drop rule: what a full queue does with a packet that does not fit
    lookup: str  # the lookup rule: which of the routes that match a packet it takes
    ingress: str  # the ingress order: the order in which the forwarding step takes the waiting packets
    send_first: bool  # the sending step comes before the forwarding step
    features: Tuple[Tuple[str, Params], ...] = ()
    turn: int = 0  # the turn whose changes made this spec; the simulator does not read it

    def port_names(self) -> Tuple[str, ...]:
        return PORT_NAMES[:self.ports]

    def has(self, name: str) -> bool:
        return any(n == name for n, _ in self.features)

    def params(self, name: str) -> Optional[Dict[str, Any]]:
        for n, params in self.features:
            if n == name:
                return dict(params)
        return None

    def param(self, name: str, key: str):
        return self.params(name)[key]

    def with_feature(self, name: str, params: Dict[str, Any]) -> "RouterSpec":
        features = dict(self.features)
        features[name] = tuple(sorted((k, frozen(v)) for k, v in params.items()))
        order = list(FEATURES)
        return replace(self, features=tuple(sorted(features.items(), key=lambda item: order.index(item[0]))))

    def without_feature(self, name: str) -> "RouterSpec":
        assert self.has(name), name
        return replace(self, features=tuple(item for item in self.features if item[0] != name))

    def with_param(self, name: str, key: str, value) -> "RouterSpec":
        params = self.params(name)
        params[key] = value
        return self.with_feature(name, params)

    def set(self, **core) -> "RouterSpec":
        return replace(self, **core)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["features"] = {name: {k: v for k, v in params} for name, params in self.features}
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "RouterSpec":
        core = {k: v for k, v in d.items() if k != "features"}
        spec = cls(**core)
        for name, params in d["features"].items():
            spec = spec.with_feature(name, params)
        return spec
