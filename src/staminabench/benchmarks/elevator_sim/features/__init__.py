"""The registry of the specification side of the optional features, in the registry order of engine/features."""

from typing import Dict, List, Tuple

from staminabench.benchmarks.elevator_sim.engine.features import FEATURES
from staminabench.benchmarks.elevator_sim.features.base import FeatureDef
from staminabench.benchmarks.elevator_sim.features.accel import AccelDef
from staminabench.benchmarks.elevator_sim.features.alarms import AlarmsDef
from staminabench.benchmarks.elevator_sim.features.balk import BalkDef
from staminabench.benchmarks.elevator_sim.features.batching import BatchingDef
from staminabench.benchmarks.elevator_sim.features.boardtime import BoardtimeDef
from staminabench.benchmarks.elevator_sim.features.breakdowns import BreakdownsDef
from staminabench.benchmarks.elevator_sim.features.bypass import BypassDef
from staminabench.benchmarks.elevator_sim.features.callage import CallageDef
from staminabench.benchmarks.elevator_sim.features.callog import CallogDef
from staminabench.benchmarks.elevator_sim.features.cancel import CancelDef
from staminabench.benchmarks.elevator_sim.features.carstats import CarstatsDef
from staminabench.benchmarks.elevator_sim.features.collective import CollectiveDef
from staminabench.benchmarks.elevator_sim.features.couriers import CouriersDef
from staminabench.benchmarks.elevator_sim.features.crowding import CrowdingDef
from staminabench.benchmarks.elevator_sim.features.doorlog import DoorlogDef
from staminabench.benchmarks.elevator_sim.features.doortime import DoortimeDef
from staminabench.benchmarks.elevator_sim.features.downpeak import DownpeakDef
from staminabench.benchmarks.elevator_sim.features.earthquake import EarthquakeDef
from staminabench.benchmarks.elevator_sim.features.energy import EnergyDef
from staminabench.benchmarks.elevator_sim.features.errands import ErrandsDef
from staminabench.benchmarks.elevator_sim.features.eta import EtaDef
from staminabench.benchmarks.elevator_sim.features.express import ExpressDef
from staminabench.benchmarks.elevator_sim.features.fire import FireDef
from staminabench.benchmarks.elevator_sim.features.floorclose import FloorcloseDef
from staminabench.benchmarks.elevator_sim.features.floorlog import FloorlogDef
from staminabench.benchmarks.elevator_sim.features.fussy import FussyDef
from staminabench.benchmarks.elevator_sim.features.groups import GroupsDef
from staminabench.benchmarks.elevator_sim.features.histogram import HistogramDef
from staminabench.benchmarks.elevator_sim.features.holddoor import HolddoorDef
from staminabench.benchmarks.elevator_sim.features.homing import HomingDef
from staminabench.benchmarks.elevator_sim.features.idlefirst import IdlefirstDef
from staminabench.benchmarks.elevator_sim.features.independent import IndependentDef
from staminabench.benchmarks.elevator_sim.features.inspection import InspectionDef
from staminabench.benchmarks.elevator_sim.features.lanterns import LanternsDef
from staminabench.benchmarks.elevator_sim.features.lightest import LightestDef
from staminabench.benchmarks.elevator_sim.features.lineorder import LineorderDef
from staminabench.benchmarks.elevator_sim.features.lobbyhold import LobbyholdDef
from staminabench.benchmarks.elevator_sim.features.lockout import LockoutDef
from staminabench.benchmarks.elevator_sim.features.maintenance import MaintenanceDef
from staminabench.benchmarks.elevator_sim.features.nightmode import NightmodeDef
from staminabench.benchmarks.elevator_sim.features.nudging import NudgingDef
from staminabench.benchmarks.elevator_sim.features.occupancy import OccupancyDef
from staminabench.benchmarks.elevator_sim.features.parking import ParkingDef
from staminabench.benchmarks.elevator_sim.features.passing import PassingDef
from staminabench.benchmarks.elevator_sim.features.patience import PatienceDef
from staminabench.benchmarks.elevator_sim.features.power import PowerDef
from staminabench.benchmarks.elevator_sim.features.priority import PriorityDef
from staminabench.benchmarks.elevator_sim.features.reassign import ReassignDef
from staminabench.benchmarks.elevator_sim.features.redirect import RedirectDef
from staminabench.benchmarks.elevator_sim.features.reopen import ReopenDef
from staminabench.benchmarks.elevator_sim.features.repress import RepressDef
from staminabench.benchmarks.elevator_sim.features.rested import RestedDef
from staminabench.benchmarks.elevator_sim.features.score import ScoreDef
from staminabench.benchmarks.elevator_sim.features.sectorpolicy import SectorpolicyDef
from staminabench.benchmarks.elevator_sim.features.service import ServiceDef
from staminabench.benchmarks.elevator_sim.features.sla import SlaDef
from staminabench.benchmarks.elevator_sim.features.sleep import SleepDef
from staminabench.benchmarks.elevator_sim.features.snapshot import SnapshotDef
from staminabench.benchmarks.elevator_sim.features.speeds import SpeedsDef
from staminabench.benchmarks.elevator_sim.features.spread import SpreadDef
from staminabench.benchmarks.elevator_sim.features.stairs import StairsDef
from staminabench.benchmarks.elevator_sim.features.stopsrule import StopsruleDef
from staminabench.benchmarks.elevator_sim.features.trace import TraceDef
from staminabench.benchmarks.elevator_sim.features.transfers import TransfersDef
from staminabench.benchmarks.elevator_sim.features.tripslog import TripslogDef
from staminabench.benchmarks.elevator_sim.features.uppeak import UppeakDef
from staminabench.benchmarks.elevator_sim.features.vip import VipDef
from staminabench.benchmarks.elevator_sim.features.waitstats import WaitstatsDef
from staminabench.benchmarks.elevator_sim.features.walkin import WalkinDef
from staminabench.benchmarks.elevator_sim.features.weights import WeightsDef
from staminabench.benchmarks.elevator_sim.features.wheelchair import WheelchairDef
from staminabench.benchmarks.elevator_sim.features.wrongway import WrongwayDef
from staminabench.benchmarks.elevator_sim.features.zones import ZonesDef
from staminabench.benchmarks.elevator_sim.spec import ElevatorSpec

DEFS: List[FeatureDef] = [
    PatienceDef(),
    StairsDef(),
    CouriersDef(),
    TransfersDef(),
    ErrandsDef(),
    CancelDef(),
    RedirectDef(),
    VipDef(),
    GroupsDef(),
    BalkDef(),
    WheelchairDef(),
    RepressDef(),
    LineorderDef(),
    WalkinDef(),
    WrongwayDef(),
    ServiceDef(),
    BreakdownsDef(),
    FireDef(),
    IndependentDef(),
    MaintenanceDef(),
    InspectionDef(),
    EarthquakeDef(),
    PowerDef(),
    FloorcloseDef(),
    LockoutDef(),
    WeightsDef(),
    DoortimeDef(),
    ReopenDef(),
    NudgingDef(),
    HolddoorDef(),
    BoardtimeDef(),
    AccelDef(),
    ExpressDef(),
    ZonesDef(),
    SpeedsDef(),
    EnergyDef(),
    ParkingDef(),
    SleepDef(),
    UppeakDef(),
    NightmodeDef(),
    DownpeakDef(),
    HomingDef(),
    SpreadDef(),
    ReassignDef(),
    PriorityDef(),
    CallageDef(),
    BypassDef(),
    BatchingDef(),
    CrowdingDef(),
    LobbyholdDef(),
    FussyDef(),
    EtaDef(),
    CollectiveDef(),
    LightestDef(),
    RestedDef(),
    StopsruleDef(),
    ScoreDef(),
    IdlefirstDef(),
    SectorpolicyDef(),
    SnapshotDef(),
    WaitstatsDef(),
    CarstatsDef(),
    PassingDef(),
    HistogramDef(),
    TripslogDef(),
    TraceDef(),
    LanternsDef(),
    AlarmsDef(),
    SlaDef(),
    OccupancyDef(),
    FloorlogDef(),
    CallogDef(),
    DoorlogDef(),
]
BY_NAME: Dict[str, FeatureDef] = {d.NAME: d for d in DEFS}
assert list(BY_NAME) == list(FEATURES), "the two registries must list the same features in the same order"


def active(spec: ElevatorSpec) -> List[Tuple[FeatureDef, Dict]]:
    """The features of `spec` with their parameters, in registry order."""
    return [(BY_NAME[name], dict(params)) for name, params in spec.features]


def policy_owner(spec: ElevatorSpec) -> FeatureDef:
    return next(d for d, _ in active(spec) if spec.policy in d.POLICIES)


def all_policies(spec: ElevatorSpec) -> Tuple[str, ...]:
    from staminabench.benchmarks.elevator_sim.spec import CORE_POLICIES
    return CORE_POLICIES + tuple(policy for d, _ in active(spec) for policy in d.POLICIES)
