"""The registry of the specification side of the optional features, in the registry order of engine/features."""

from typing import Dict, List, Tuple

from staminabench.benchmarks.kernel_sim.engine.features import FEATURES
from staminabench.benchmarks.kernel_sim.features.base import FeatureDef
from staminabench.benchmarks.kernel_sim.features.accounting import AccountingDef
from staminabench.benchmarks.kernel_sim.features.affinity import AffinityDef
from staminabench.benchmarks.kernel_sim.features.aging import AgingDef
from staminabench.benchmarks.kernel_sim.features.barrier import BarrierDef
from staminabench.benchmarks.kernel_sim.features.batch import BatchDef
from staminabench.benchmarks.kernel_sim.features.ceiling import CeilingDef
from staminabench.benchmarks.kernel_sim.features.channel import ChannelDef
from staminabench.benchmarks.kernel_sim.features.chclose import ChcloseDef
from staminabench.benchmarks.kernel_sim.features.compaction import CompactionDef
from staminabench.benchmarks.kernel_sim.features.condvar import CondvarDef
from staminabench.benchmarks.kernel_sim.features.cpulimit import CpulimitDef
from staminabench.benchmarks.kernel_sim.features.credit import CreditDef
from staminabench.benchmarks.kernel_sim.features.deadlock import DeadlockDef
from staminabench.benchmarks.kernel_sim.features.decay import DecayDef
from staminabench.benchmarks.kernel_sim.features.devices import DevicesDef
from staminabench.benchmarks.kernel_sim.features.dynslice import DynsliceDef
from staminabench.benchmarks.kernel_sim.features.edf import EdfDef
from staminabench.benchmarks.kernel_sim.features.events import EventsDef
from staminabench.benchmarks.kernel_sim.features.exec import ExecDef
from staminabench.benchmarks.kernel_sim.features.fair import FairDef
from staminabench.benchmarks.kernel_sim.features.fork import ForkDef
from staminabench.benchmarks.kernel_sim.features.forkslice import ForksliceDef
from staminabench.benchmarks.kernel_sim.features.histogram import HistogramDef
from staminabench.benchmarks.kernel_sim.features.hotplug import HotplugDef
from staminabench.benchmarks.kernel_sim.features.hrrn import HrrnDef
from staminabench.benchmarks.kernel_sim.features.idle import IdleDef
from staminabench.benchmarks.kernel_sim.features.inherit import InheritDef
from staminabench.benchmarks.kernel_sim.features.interactive import InteractiveDef
from staminabench.benchmarks.kernel_sim.features.iocost import IocostDef
from staminabench.benchmarks.kernel_sim.features.ioqueue import IoqueueDef
from staminabench.benchmarks.kernel_sim.features.irq import IrqDef
from staminabench.benchmarks.kernel_sim.features.kill import KillDef
from staminabench.benchmarks.kernel_sim.features.loadavg import LoadavgDef
from staminabench.benchmarks.kernel_sim.features.locktimeout import LocktimeoutDef
from staminabench.benchmarks.kernel_sim.features.lottery import LotteryDef
from staminabench.benchmarks.kernel_sim.features.maxprocs import MaxprocsDef
from staminabench.benchmarks.kernel_sim.features.memory import MemoryDef
from staminabench.benchmarks.kernel_sim.features.mlfq import MlfqDef
from staminabench.benchmarks.kernel_sim.features.mutex import MutexDef
from staminabench.benchmarks.kernel_sim.features.oom import OomDef
from staminabench.benchmarks.kernel_sim.features.orphans import OrphansDef
from staminabench.benchmarks.kernel_sim.features.paging import PagingDef
from staminabench.benchmarks.kernel_sim.features.powercap import PowercapDef
from staminabench.benchmarks.kernel_sim.features.profile import ProfileDef
from staminabench.benchmarks.kernel_sim.features.ps import PsDef
from staminabench.benchmarks.kernel_sim.features.quota import QuotaDef
from staminabench.benchmarks.kernel_sim.features.renice import ReniceDef
from staminabench.benchmarks.kernel_sim.features.respawn import RespawnDef
from staminabench.benchmarks.kernel_sim.features.rwlock import RwlockDef
from staminabench.benchmarks.kernel_sim.features.semaphore import SemaphoreDef
from staminabench.benchmarks.kernel_sim.features.signals import SignalsDef
from staminabench.benchmarks.kernel_sim.features.sjf import SjfDef
from staminabench.benchmarks.kernel_sim.features.sleep import SleepDef
from staminabench.benchmarks.kernel_sim.features.slicegrow import SlicegrowDef
from staminabench.benchmarks.kernel_sim.features.slices import SlicesDef
from staminabench.benchmarks.kernel_sim.features.snapshot import SnapshotDef
from staminabench.benchmarks.kernel_sim.features.speed import SpeedDef
from staminabench.benchmarks.kernel_sim.features.spinlock import SpinlockDef
from staminabench.benchmarks.kernel_sim.features.stats import StatsDef
from staminabench.benchmarks.kernel_sim.features.stop import StopDef
from staminabench.benchmarks.kernel_sim.features.swap import SwapDef
from staminabench.benchmarks.kernel_sim.features.switchcost import SwitchcostDef
from staminabench.benchmarks.kernel_sim.features.timeline import TimelineDef
from staminabench.benchmarks.kernel_sim.features.top import TopDef
from staminabench.benchmarks.kernel_sim.features.trylock import TrylockDef
from staminabench.benchmarks.kernel_sim.features.vfork import VforkDef
from staminabench.benchmarks.kernel_sim.features.wait import WaitDef
from staminabench.benchmarks.kernel_sim.features.wakeboost import WakeboostDef
from staminabench.benchmarks.kernel_sim.features.watchdog import WatchdogDef
from staminabench.benchmarks.kernel_sim.features.yielding import YieldDef
from staminabench.benchmarks.kernel_sim.spec import SimSpec

DEFS: List[FeatureDef] = [
    MutexDef(),
    InheritDef(),
    CeilingDef(),
    LocktimeoutDef(),
    TrylockDef(),
    SemaphoreDef(),
    CondvarDef(),
    RwlockDef(),
    BarrierDef(),
    ChannelDef(),
    ChcloseDef(),
    EventsDef(),
    SpinlockDef(),
    ForkDef(),
    VforkDef(),
    ForksliceDef(),
    WaitDef(),
    KillDef(),
    WatchdogDef(),
    SignalsDef(),
    ExecDef(),
    RespawnDef(),
    StopDef(),
    ReniceDef(),
    CpulimitDef(),
    AgingDef(),
    WakeboostDef(),
    DecayDef(),
    InteractiveDef(),
    SlicesDef(),
    SlicegrowDef(),
    DynsliceDef(),
    MlfqDef(),
    FairDef(),
    LotteryDef(),
    SjfDef(),
    HrrnDef(),
    CreditDef(),
    EdfDef(),
    BatchDef(),
    AffinityDef(),
    HotplugDef(),
    PowercapDef(),
    SwitchcostDef(),
    IdleDef(),
    IrqDef(),
    SpeedDef(),
    DevicesDef(),
    IoqueueDef(),
    IocostDef(),
    MemoryDef(),
    CompactionDef(),
    SwapDef(),
    OomDef(),
    PagingDef(),
    QuotaDef(),
    MaxprocsDef(),
    DeadlockDef(),
    YieldDef(),
    SleepDef(),
    SnapshotDef(),
    PsDef(),
    TopDef(),
    StatsDef(),
    AccountingDef(),
    HistogramDef(),
    LoadavgDef(),
    ProfileDef(),
    TimelineDef(),
    OrphansDef(),
]
BY_NAME: Dict[str, FeatureDef] = {d.NAME: d for d in DEFS}
assert list(BY_NAME) == list(FEATURES), "the two registries must list the same features in the same order"


def active(spec: SimSpec) -> List[Tuple[FeatureDef, Dict]]:
    """The features of `spec` with their parameters, in registry order."""
    return [(BY_NAME[name], dict(params)) for name, params in spec.features]


def policy_owner(spec: SimSpec) -> FeatureDef:
    return next(d for d, _ in active(spec) if spec.policy in d.POLICIES)


def all_policies(spec: SimSpec) -> Tuple[str, ...]:
    from staminabench.benchmarks.kernel_sim.spec import CORE_POLICIES
    return CORE_POLICIES + tuple(policy for d, _ in active(spec) for policy in d.POLICIES)
