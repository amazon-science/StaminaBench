"""The registry of the specification side of the optional features, in the registry order of engine/features."""

from typing import Dict, List, Tuple

from staminabench.benchmarks.warehouse_sim.engine.features import FEATURES
from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef
from staminabench.benchmarks.warehouse_sim.features.affinity import AffinityDef
from staminabench.benchmarks.warehouse_sim.features.aging import AgingDef
from staminabench.benchmarks.warehouse_sim.features.alerts import AlertsDef
from staminabench.benchmarks.warehouse_sim.features.amend import AmendDef
from staminabench.benchmarks.warehouse_sim.features.backlog import BacklogDef
from staminabench.benchmarks.warehouse_sim.features.batching import BatchingDef
from staminabench.benchmarks.warehouse_sim.features.breaks import BreaksDef
from staminabench.benchmarks.warehouse_sim.features.cancel import CancelDef
from staminabench.benchmarks.warehouse_sim.features.capacity import CapacityDef
from staminabench.benchmarks.warehouse_sim.features.caps import CapsDef
from staminabench.benchmarks.warehouse_sim.features.carriers import CarriersDef
from staminabench.benchmarks.warehouse_sim.features.checks import ChecksDef
from staminabench.benchmarks.warehouse_sim.features.consolidate import ConsolidateDef
from staminabench.benchmarks.warehouse_sim.features.counts import CountsDef
from staminabench.benchmarks.warehouse_sim.features.credit import CreditDef
from staminabench.benchmarks.warehouse_sim.features.customers import CustomersDef
from staminabench.benchmarks.warehouse_sim.features.damage import DamageDef
from staminabench.benchmarks.warehouse_sim.features.docks import DocksDef
from staminabench.benchmarks.warehouse_sim.features.dropship import DropshipDef
from staminabench.benchmarks.warehouse_sim.features.due import DueDef
from staminabench.benchmarks.warehouse_sim.features.duepolicy import DuepolicyDef
from staminabench.benchmarks.warehouse_sim.features.expiry import ExpiryDef
from staminabench.benchmarks.warehouse_sim.features.fair import FairDef
from staminabench.benchmarks.warehouse_sim.features.fatigue import FatigueDef
from staminabench.benchmarks.warehouse_sim.features.fefo import FefoDef
from staminabench.benchmarks.warehouse_sim.features.fillrate import FillrateDef
from staminabench.benchmarks.warehouse_sim.features.fitlot import FitlotDef
from staminabench.benchmarks.warehouse_sim.features.histogram import HistogramDef
from staminabench.benchmarks.warehouse_sim.features.holds import HoldsDef
from staminabench.benchmarks.warehouse_sim.features.idlework import IdleworkDef
from staminabench.benchmarks.warehouse_sim.features.inbound import InboundDef
from staminabench.benchmarks.warehouse_sim.features.itemstats import ItemstatsDef
from staminabench.benchmarks.warehouse_sim.features.kits import KitsDef
from staminabench.benchmarks.warehouse_sim.features.largelot import LargelotDef
from staminabench.benchmarks.warehouse_sim.features.largest import LargestDef
from staminabench.benchmarks.warehouse_sim.features.lineorder import LineorderDef
from staminabench.benchmarks.warehouse_sim.features.lines import LinesDef
from staminabench.benchmarks.warehouse_sim.features.locks import LocksDef
from staminabench.benchmarks.warehouse_sim.features.lotreport import LotreportDef
from staminabench.benchmarks.warehouse_sim.features.maxship import MaxshipDef
from staminabench.benchmarks.warehouse_sim.features.merge import MergeDef
from staminabench.benchmarks.warehouse_sim.features.minship import MinshipDef
from staminabench.benchmarks.warehouse_sim.features.nearfull import NearfullDef
from staminabench.benchmarks.warehouse_sim.features.nomix import NomixDef
from staminabench.benchmarks.warehouse_sim.features.noskip import NoskipDef
from staminabench.benchmarks.warehouse_sim.features.orderlog import OrderlogDef
from staminabench.benchmarks.warehouse_sim.features.outage import OutageDef
from staminabench.benchmarks.warehouse_sim.features.packing import PackingDef
from staminabench.benchmarks.warehouse_sim.features.pickerstats import PickerstatsDef
from staminabench.benchmarks.warehouse_sim.features.pickorder import PickorderDef
from staminabench.benchmarks.warehouse_sim.features.preempt import PreemptDef
from staminabench.benchmarks.warehouse_sim.features.prorata import ProrataDef
from staminabench.benchmarks.warehouse_sim.features.putaway import PutawayDef
from staminabench.benchmarks.warehouse_sim.features.quarantine import QuarantineDef
from staminabench.benchmarks.warehouse_sim.features.quotas import QuotasDef
from staminabench.benchmarks.warehouse_sim.features.recall import RecallDef
from staminabench.benchmarks.warehouse_sim.features.reorder import ReorderDef
from staminabench.benchmarks.warehouse_sim.features.reprio import ReprioDef
from staminabench.benchmarks.warehouse_sim.features.reserve import ReserveDef
from staminabench.benchmarks.warehouse_sim.features.returns import ReturnsDef
from staminabench.benchmarks.warehouse_sim.features.roundrobin import RoundrobinDef
from staminabench.benchmarks.warehouse_sim.features.rush import RushDef
from staminabench.benchmarks.warehouse_sim.features.safety import SafetyDef
from staminabench.benchmarks.warehouse_sim.features.shifts import ShiftsDef
from staminabench.benchmarks.warehouse_sim.features.shortship import ShortshipDef
from staminabench.benchmarks.warehouse_sim.features.sizes import SizesDef
from staminabench.benchmarks.warehouse_sim.features.sla import SlaDef
from staminabench.benchmarks.warehouse_sim.features.smalllot import SmalllotDef
from staminabench.benchmarks.warehouse_sim.features.snapshot import SnapshotDef
from staminabench.benchmarks.warehouse_sim.features.splitpick import SplitpickDef
from staminabench.benchmarks.warehouse_sim.features.stale import StaleDef
from staminabench.benchmarks.warehouse_sim.features.stockage import StockageDef
from staminabench.benchmarks.warehouse_sim.features.subs import SubsDef
from staminabench.benchmarks.warehouse_sim.features.tasklog import TasklogDef
from staminabench.benchmarks.warehouse_sim.features.taskprio import TaskprioDef
from staminabench.benchmarks.warehouse_sim.features.timeline import TimelineDef
from staminabench.benchmarks.warehouse_sim.features.topup import TopupDef
from staminabench.benchmarks.warehouse_sim.features.travel import TravelDef
from staminabench.benchmarks.warehouse_sim.features.utilization import UtilizationDef
from staminabench.benchmarks.warehouse_sim.features.waitpolicy import WaitpolicyDef
from staminabench.benchmarks.warehouse_sim.features.waitstats import WaitstatsDef
from staminabench.benchmarks.warehouse_sim.features.waves import WavesDef
from staminabench.benchmarks.warehouse_sim.features.zones import ZonesDef
from staminabench.benchmarks.warehouse_sim.spec import WarehouseSpec

DEFS: List[FeatureDef] = [
    CancelDef(),
    AmendDef(),
    HoldsDef(),
    RushDef(),
    CreditDef(),
    DueDef(),
    WavesDef(),
    AgingDef(),
    ReturnsDef(),
    KitsDef(),
    SubsDef(),
    ExpiryDef(),
    FefoDef(),
    QuarantineDef(),
    DamageDef(),
    CapacityDef(),
    ReorderDef(),
    PutawayDef(),
    SafetyDef(),
    NomixDef(),
    LocksDef(),
    CountsDef(),
    BreaksDef(),
    ShiftsDef(),
    ZonesDef(),
    BatchingDef(),
    SizesDef(),
    FatigueDef(),
    PreemptDef(),
    PickorderDef(),
    TravelDef(),
    SplitpickDef(),
    IdleworkDef(),
    CarriersDef(),
    PackingDef(),
    DocksDef(),
    MinshipDef(),
    MaxshipDef(),
    SnapshotDef(),
    LotreportDef(),
    AlertsDef(),
    BacklogDef(),
    WaitstatsDef(),
    CapsDef(),
    ReserveDef(),
    NoskipDef(),
    TopupDef(),
    LineorderDef(),
    LargestDef(),
    LinesDef(),
    DuepolicyDef(),
    WaitpolicyDef(),
    ProrataDef(),
    RoundrobinDef(),
    FairDef(),
    NearfullDef(),
    SmalllotDef(),
    LargelotDef(),
    FitlotDef(),
    OutageDef(),
    RecallDef(),
    MergeDef(),
    ReprioDef(),
    InboundDef(),
    TaskprioDef(),
    StaleDef(),
    ChecksDef(),
    AffinityDef(),
    CustomersDef(),
    ConsolidateDef(),
    ShortshipDef(),
    QuotasDef(),
    DropshipDef(),
    OrderlogDef(),
    TasklogDef(),
    ItemstatsDef(),
    PickerstatsDef(),
    TimelineDef(),
    SlaDef(),
    FillrateDef(),
    HistogramDef(),
    UtilizationDef(),
    StockageDef(),
]
BY_NAME: Dict[str, FeatureDef] = {d.NAME: d for d in DEFS}
assert list(BY_NAME) == list(FEATURES), "the two registries must list the same features in the same order"


def active(spec: WarehouseSpec) -> List[Tuple[FeatureDef, Dict]]:
    """The features of `spec` with their parameters, in registry order."""
    return [(BY_NAME[name], dict(params)) for name, params in spec.features]


def policy_owner(spec: WarehouseSpec) -> FeatureDef:
    return next(d for d, _ in active(spec) if spec.policy in d.POLICIES)


def lot_policy_owner(spec: WarehouseSpec) -> FeatureDef:
    return next(d for d, _ in active(spec) if spec.lots in d.LOT_POLICIES)


def all_policies(spec: WarehouseSpec) -> Tuple[str, ...]:
    from staminabench.benchmarks.warehouse_sim.spec import CORE_POLICIES
    return CORE_POLICIES + tuple(policy for d, _ in active(spec) for policy in d.POLICIES)


def all_lot_policies(spec: WarehouseSpec) -> Tuple[str, ...]:
    from staminabench.benchmarks.warehouse_sim.spec import CORE_LOT_POLICIES
    return CORE_LOT_POLICIES + tuple(policy for d, _ in active(spec) for policy in d.LOT_POLICIES)
