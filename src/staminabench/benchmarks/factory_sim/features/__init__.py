"""The registry of the specification side of the optional features, in the registry order of engine/features."""

from typing import Dict, List, Tuple

from staminabench.benchmarks.factory_sim.engine.features import FEATURES
from staminabench.benchmarks.factory_sim.features.base import FeatureDef
from staminabench.benchmarks.factory_sim.features.aging import AgingDef
from staminabench.benchmarks.factory_sim.features.alternates import AlternatesDef
from staminabench.benchmarks.factory_sim.features.breakdowns import BreakdownsDef
from staminabench.benchmarks.factory_sim.features.buffers import BuffersDef
from staminabench.benchmarks.factory_sim.features.cadence import CadenceDef
from staminabench.benchmarks.factory_sim.features.cancel import CancelDef
from staminabench.benchmarks.factory_sim.features.conwip import ConwipDef
from staminabench.benchmarks.factory_sim.features.costs import CostsDef
from staminabench.benchmarks.factory_sim.features.critratio import CritratioDef
from staminabench.benchmarks.factory_sim.features.cureboost import CureboostDef
from staminabench.benchmarks.factory_sim.features.cycle import CycleDef
from staminabench.benchmarks.factory_sim.features.duedates import DuedatesDef
from staminabench.benchmarks.factory_sim.features.eligibility import EligibilityDef
from staminabench.benchmarks.factory_sim.features.energy import EnergyDef
from staminabench.benchmarks.factory_sim.features.expedite import ExpediteDef
from staminabench.benchmarks.factory_sim.features.fixinherit import FixinheritDef
from staminabench.benchmarks.factory_sim.features.fixtimeout import FixtimeoutDef
from staminabench.benchmarks.factory_sim.features.fixtures import FixturesDef
from staminabench.benchmarks.factory_sim.features.flowstats import FlowstatsDef
from staminabench.benchmarks.factory_sim.features.gather import GatherDef
from staminabench.benchmarks.factory_sim.features.gridlock import GridlockDef
from staminabench.benchmarks.factory_sim.features.histogram import HistogramDef
from staminabench.benchmarks.factory_sim.features.hold import HoldDef
from staminabench.benchmarks.factory_sim.features.hotlots import HotlotsDef
from staminabench.benchmarks.factory_sim.features.inspection import InspectionDef
from staminabench.benchmarks.factory_sim.features.join import JoinDef
from staminabench.benchmarks.factory_sim.features.kanban import KanbanDef
from staminabench.benchmarks.factory_sim.features.lastmachine import LastmachineDef
from staminabench.benchmarks.factory_sim.features.lateboost import LateboostDef
from staminabench.benchmarks.factory_sim.features.lookahead import LookaheadDef
from staminabench.benchmarks.factory_sim.features.lotsize import LotsizeDef
from staminabench.benchmarks.factory_sim.features.lpt import LptDef
from staminabench.benchmarks.factory_sim.features.maintenance import MaintenanceDef
from staminabench.benchmarks.factory_sim.features.maxflow import MaxflowDef
from staminabench.benchmarks.factory_sim.features.operators import OperatorsDef
from staminabench.benchmarks.factory_sim.features.opsrules import OpsrulesDef
from staminabench.benchmarks.factory_sim.features.orphans import OrphansDef
from staminabench.benchmarks.factory_sim.features.outsourcing import OutsourcingDef
from staminabench.benchmarks.factory_sim.features.ovens import OvensDef
from staminabench.benchmarks.factory_sim.features.preemptguard import PreemptguardDef
from staminabench.benchmarks.factory_sim.features.progress import ProgressDef
from staminabench.benchmarks.factory_sim.features.promote import PromoteDef
from staminabench.benchmarks.factory_sim.features.qtime import QtimeDef
from staminabench.benchmarks.factory_sim.features.racks import RacksDef
from staminabench.benchmarks.factory_sim.features.recall import RecallDef
from staminabench.benchmarks.factory_sim.features.replace import ReplaceDef
from staminabench.benchmarks.factory_sim.features.reroute import RerouteDef
from staminabench.benchmarks.factory_sim.features.reserve import ReserveDef
from staminabench.benchmarks.factory_sim.features.setupaware import SetupawareDef
from staminabench.benchmarks.factory_sim.features.setups import SetupsDef
from staminabench.benchmarks.factory_sim.features.shifts import ShiftsDef
from staminabench.benchmarks.factory_sim.features.slack import SlackDef
from staminabench.benchmarks.factory_sim.features.snapshot import SnapshotDef
from staminabench.benchmarks.factory_sim.features.speeds import SpeedsDef
from staminabench.benchmarks.factory_sim.features.split import SplitDef
from staminabench.benchmarks.factory_sim.features.srpt import SrptDef
from staminabench.benchmarks.factory_sim.features.starvation import StarvationDef
from staminabench.benchmarks.factory_sim.features.stationstats import StationstatsDef
from staminabench.benchmarks.factory_sim.features.status import StatusDef
from staminabench.benchmarks.factory_sim.features.stores import StoresDef
from staminabench.benchmarks.factory_sim.features.timeline import TimelineDef
from staminabench.benchmarks.factory_sim.features.tooling import ToolingDef
from staminabench.benchmarks.factory_sim.features.trace import TraceDef
from staminabench.benchmarks.factory_sim.features.transport import TransportDef
from staminabench.benchmarks.factory_sim.features.utilization import UtilizationDef
from staminabench.benchmarks.factory_sim.features.warmup import WarmupDef
from staminabench.benchmarks.factory_sim.features.wiplog import WiplogDef
from staminabench.benchmarks.factory_sim.features.workrules import WorkrulesDef
from staminabench.benchmarks.factory_sim.features.wspt import WsptDef
from staminabench.benchmarks.factory_sim.features.pause import PauseDef
from staminabench.benchmarks.factory_sim.features.quota import QuotaDef
from staminabench.benchmarks.factory_sim.features.alarm import AlarmDef
from staminabench.benchmarks.factory_sim.features.precedence import PrecedenceDef
from staminabench.benchmarks.factory_sim.features.pallets import PalletsDef
from staminabench.benchmarks.factory_sim.features.pinning import PinningDef
from staminabench.benchmarks.factory_sim.features.defects import DefectsDef
from staminabench.benchmarks.factory_sim.features.swap import SwapDef
from staminabench.benchmarks.factory_sim.features.lifo import LifoDef
from staminabench.benchmarks.factory_sim.features.winq import WinqDef
from staminabench.benchmarks.factory_sim.features.eventcount import EventcountDef
from staminabench.benchmarks.factory_sim.features.ranking import RankingDef
from staminabench.benchmarks.factory_sim.features.waitstats import WaitstatsDef
from staminabench.benchmarks.factory_sim.features.jobpath import JobpathDef
from staminabench.benchmarks.factory_sim.features.sla import SlaDef
from staminabench.benchmarks.factory_sim.spec import FactorySpec

DEFS: List[FeatureDef] = [
    FixturesDef(),
    FixinheritDef(),
    FixtimeoutDef(),
    ToolingDef(),
    OperatorsDef(),
    StoresDef(),
    GatherDef(),
    RacksDef(),
    OvensDef(),
    LotsizeDef(),
    SplitDef(),
    JoinDef(),
    InspectionDef(),
    ReplaceDef(),
    RerouteDef(),
    QtimeDef(),
    CancelDef(),
    HoldDef(),
    ExpediteDef(),
    MaxflowDef(),
    PromoteDef(),
    RecallDef(),
    SetupsDef(),
    SetupawareDef(),
    BreakdownsDef(),
    MaintenanceDef(),
    ShiftsDef(),
    WarmupDef(),
    SpeedsDef(),
    EligibilityDef(),
    LastmachineDef(),
    BuffersDef(),
    AlternatesDef(),
    TransportDef(),
    CadenceDef(),
    ConwipDef(),
    KanbanDef(),
    EnergyDef(),
    ReserveDef(),
    OutsourcingDef(),
    AgingDef(),
    ProgressDef(),
    CureboostDef(),
    DuedatesDef(),
    LateboostDef(),
    HotlotsDef(),
    StarvationDef(),
    LookaheadDef(),
    PreemptguardDef(),
    SlackDef(),
    CritratioDef(),
    WorkrulesDef(),
    OpsrulesDef(),
    WsptDef(),
    LptDef(),
    SrptDef(),
    CycleDef(),
    SnapshotDef(),
    StatusDef(),
    StationstatsDef(),
    FlowstatsDef(),
    UtilizationDef(),
    HistogramDef(),
    TimelineDef(),
    WiplogDef(),
    CostsDef(),
    TraceDef(),
    PauseDef(),
    QuotaDef(),
    AlarmDef(),
    PrecedenceDef(),
    PalletsDef(),
    PinningDef(),
    DefectsDef(),
    SwapDef(),
    LifoDef(),
    WinqDef(),
    EventcountDef(),
    RankingDef(),
    WaitstatsDef(),
    JobpathDef(),
    SlaDef(),
    GridlockDef(),
    OrphansDef(),
]
BY_NAME: Dict[str, FeatureDef] = {d.NAME: d for d in DEFS}
assert list(BY_NAME) == list(FEATURES), "the two registries must list the same features in the same order"


def active(spec: FactorySpec) -> List[Tuple[FeatureDef, Dict]]:
    """The features of `spec` with their parameters, in registry order."""
    return [(BY_NAME[name], dict(params)) for name, params in spec.features]


def rule_owner(spec: FactorySpec) -> FeatureDef:
    return next(d for d, _ in active(spec) if spec.rule in d.RULES)


def all_rules(spec: FactorySpec) -> Tuple[str, ...]:
    from staminabench.benchmarks.factory_sim.spec import CORE_RULES
    return CORE_RULES + tuple(rule for d, _ in active(spec) for rule in d.RULES)
