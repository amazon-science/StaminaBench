"""The specification of one turn: the core settings and the optional features with their parameters.

WarehouseSpec is frozen and hashable. Its plain-dict form (to_dict) is what the reference simulator reads, with the
features in registry order.
"""

from dataclasses import asdict, dataclass, replace
from typing import Any, Dict, Optional, Tuple

from staminabench.benchmarks.warehouse_sim.engine.core_names import PICKER_NAMES
from staminabench.benchmarks.warehouse_sim.engine.features import FEATURES

CORE_POLICIES = ("FIFO", "PRIORITY", "SMALLEST")
CORE_LOT_POLICIES = ("FIFO", "LIFO")
FILLS = ("PARTIAL", "LINE", "ORDER")

Params = Tuple[Tuple[str, Any], ...]


def frozen(value):
    """Lists become tuples, so that parameter values are hashable."""
    if isinstance(value, (list, tuple)):
        return tuple(frozen(v) for v in value)
    return value


@dataclass(frozen=True)
class WarehouseSpec:
    title: str
    pickers: int  # pickers P1, P2, ...
    pick_ticks: int  # ticks a picker takes to pick a task
    policy: str  # the allocation policy: the order in which the allocation step allocates the orders
    lots: str  # the lot policy: the order in which a line takes units from the lots of its item
    fill: str  # PARTIAL: a line takes what there is; LINE: a line only in full; ORDER: an order only in full
    ship: str  # COMPLETE: an order ships once, when every unit is picked; PARTIAL: it ships what is picked
    pick_first: bool  # the picking step comes before the allocation step
    tasks: str  # FIFO: pickers take tasks by task number; ORDER: by the number of their order, then task number
    features: Tuple[Tuple[str, Params], ...] = ()
    turn: int = 0  # the turn whose changes made this spec; the simulator does not read it

    def picker_names(self) -> Tuple[str, ...]:
        return PICKER_NAMES[:self.pickers]

    def has(self, name: str) -> bool:
        return any(n == name for n, _ in self.features)

    def params(self, name: str) -> Optional[Dict[str, Any]]:
        for n, params in self.features:
            if n == name:
                return dict(params)
        return None

    def param(self, name: str, key: str):
        return self.params(name)[key]

    def with_feature(self, name: str, params: Dict[str, Any]) -> "WarehouseSpec":
        features = dict(self.features)
        features[name] = tuple(sorted((k, frozen(v)) for k, v in params.items()))
        order = list(FEATURES)
        return replace(self, features=tuple(sorted(features.items(), key=lambda item: order.index(item[0]))))

    def without_feature(self, name: str) -> "WarehouseSpec":
        assert self.has(name), name
        return replace(self, features=tuple(item for item in self.features if item[0] != name))

    def with_param(self, name: str, key: str, value) -> "WarehouseSpec":
        params = self.params(name)
        params[key] = value
        return self.with_feature(name, params)

    def set(self, **core) -> "WarehouseSpec":
        return replace(self, **core)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["features"] = {name: {k: v for k, v in params} for name, params in self.features}
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "WarehouseSpec":
        core = {k: v for k, v in d.items() if k != "features"}
        spec = cls(**core)
        for name, params in d["features"].items():
            spec = spec.with_feature(name, params)
        return spec
