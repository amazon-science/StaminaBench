"""The registry of the specification side of the optional features, in the same order as engine/features."""

from typing import Dict, List, Tuple

from staminabench.benchmarks.router_sim.engine.features import FEATURES
from staminabench.benchmarks.router_sim.features.base import FeatureDef
from staminabench.benchmarks.router_sim.features.acl import AclDef
from staminabench.benchmarks.router_sim.features.aging import AgingDef
from staminabench.benchmarks.router_sim.features.arp import ArpDef
from staminabench.benchmarks.router_sim.features.backpressure import BackpressureDef
from staminabench.benchmarks.router_sim.features.blackhole import BlackholeDef
from staminabench.benchmarks.router_sim.features.boost import BoostDef
from staminabench.benchmarks.router_sim.features.budget import BudgetDef
from staminabench.benchmarks.router_sim.features.classes import ClassesDef
from staminabench.benchmarks.router_sim.features.clear import ClearDef
from staminabench.benchmarks.router_sim.features.coalesce import CoalesceDef
from staminabench.benchmarks.router_sim.features.conntrack import ConntrackDef
from staminabench.benchmarks.router_sim.features.cutthrough import CutthroughDef
from staminabench.benchmarks.router_sim.features.damping import DampingDef
from staminabench.benchmarks.router_sim.features.deadline import DeadlineDef
from staminabench.benchmarks.router_sim.features.dedup import DedupDef
from staminabench.benchmarks.router_sim.features.drain import DrainDef
from staminabench.benchmarks.router_sim.features.dropstats import DropstatsDef
from staminabench.benchmarks.router_sim.features.drr import DrrDef
from staminabench.benchmarks.router_sim.features.ecmp import EcmpDef
from staminabench.benchmarks.router_sim.features.ecn import EcnDef
from staminabench.benchmarks.router_sim.features.egress import EgressDef
from staminabench.benchmarks.router_sim.features.fairsrc import FairsrcDef
from staminabench.benchmarks.router_sim.features.flowstats import FlowstatsDef
from staminabench.benchmarks.router_sim.features.fragment import FragmentDef
from staminabench.benchmarks.router_sim.features.gap import GapDef
from staminabench.benchmarks.router_sim.features.halfduplex import HalfduplexDef
from staminabench.benchmarks.router_sim.features.histogram import HistogramDef
from staminabench.benchmarks.router_sim.features.hogdrop import HogdropDef
from staminabench.benchmarks.router_sim.features.hybrid import HybridDef
from staminabench.benchmarks.router_sim.features.ingresscap import IngresscapDef
from staminabench.benchmarks.router_sim.features.lag import LagDef
from staminabench.benchmarks.router_sim.features.largest import LargestDef
from staminabench.benchmarks.router_sim.features.latency import LatencyDef
from staminabench.benchmarks.router_sim.features.lifo import LifoDef
from staminabench.benchmarks.router_sim.features.linkdown import LinkdownDef
from staminabench.benchmarks.router_sim.features.llq import LlqDef
from staminabench.benchmarks.router_sim.features.local import LocalDef
from staminabench.benchmarks.router_sim.features.longest import LongestDef
from staminabench.benchmarks.router_sim.features.metric import MetricDef
from staminabench.benchmarks.router_sim.features.mirror import MirrorDef
from staminabench.benchmarks.router_sim.features.multicast import MulticastDef
from staminabench.benchmarks.router_sim.features.nat import NatDef
from staminabench.benchmarks.router_sim.features.newest import NewestDef
from staminabench.benchmarks.router_sim.features.noise import NoiseDef
from staminabench.benchmarks.router_sim.features.pause import PauseDef
from staminabench.benchmarks.router_sim.features.pbr import PbrDef
from staminabench.benchmarks.router_sim.features.pinning import PinningDef
from staminabench.benchmarks.router_sim.features.police import PoliceDef
from staminabench.benchmarks.router_sim.features.portprio import PortprioDef
from staminabench.benchmarks.router_sim.features.preempt import PreemptDef
from staminabench.benchmarks.router_sim.features.qlimit import QlimitDef
from staminabench.benchmarks.router_sim.features.quota import QuotaDef
from staminabench.benchmarks.router_sim.features.ratelimit import RatelimitDef
from staminabench.benchmarks.router_sim.features.rates import RatesDef
from staminabench.benchmarks.router_sim.features.recursive import RecursiveDef
from staminabench.benchmarks.router_sim.features.red import RedDef
from staminabench.benchmarks.router_sim.features.remark import RemarkDef
from staminabench.benchmarks.router_sim.features.reserve import ReserveDef
from staminabench.benchmarks.router_sim.features.roundrobin import RoundrobinDef
from staminabench.benchmarks.router_sim.features.routeage import RouteageDef
from staminabench.benchmarks.router_sim.features.routecache import RoutecacheDef
from staminabench.benchmarks.router_sim.features.routelog import RoutelogDef
from staminabench.benchmarks.router_sim.features.rpf import RpfDef
from staminabench.benchmarks.router_sim.features.shaper import ShaperDef
from staminabench.benchmarks.router_sim.features.sharedbuf import SharedbufDef
from staminabench.benchmarks.router_sim.features.shun import ShunDef
from staminabench.benchmarks.router_sim.features.sla import SlaDef
from staminabench.benchmarks.router_sim.features.sleep import SleepDef
from staminabench.benchmarks.router_sim.features.slots import SlotsDef
from staminabench.benchmarks.router_sim.features.spill import SpillDef
from staminabench.benchmarks.router_sim.features.starve import StarveDef
from staminabench.benchmarks.router_sim.features.timeline import TimelineDef
from staminabench.benchmarks.router_sim.features.toptalkers import ToptalkersDef
from staminabench.benchmarks.router_sim.features.ttl import TtlDef
from staminabench.benchmarks.router_sim.features.tunnel import TunnelDef
from staminabench.benchmarks.router_sim.features.unroute import UnrouteDef
from staminabench.benchmarks.router_sim.features.vlan import VlanDef
from staminabench.benchmarks.router_sim.features.warmup import WarmupDef
from staminabench.benchmarks.router_sim.features.watermark import WatermarkDef
from staminabench.benchmarks.router_sim.features.wfq import WfqDef
from staminabench.benchmarks.router_sim.features.wrr import WrrDef
from staminabench.benchmarks.router_sim.spec import RouterSpec

DEFS: List[FeatureDef] = [
    TtlDef(),
    AclDef(),
    PoliceDef(),
    NatDef(),
    ConntrackDef(),
    DedupDef(),
    QuotaDef(),
    ShunDef(),
    LocalDef(),
    RpfDef(),
    BackpressureDef(),
    IngresscapDef(),
    RatelimitDef(),
    RemarkDef(),
    VlanDef(),
    LinkdownDef(),
    UnrouteDef(),
    MetricDef(),
    EcmpDef(),
    SpillDef(),
    BlackholeDef(),
    RouteageDef(),
    PbrDef(),
    DampingDef(),
    RecursiveDef(),
    PinningDef(),
    ShaperDef(),
    PauseDef(),
    PreemptDef(),
    SleepDef(),
    RatesDef(),
    NoiseDef(),
    GapDef(),
    CoalesceDef(),
    HalfduplexDef(),
    SlotsDef(),
    WarmupDef(),
    BudgetDef(),
    DrainDef(),
    RoutecacheDef(),
    LlqDef(),
    AgingDef(),
    ClassesDef(),
    RedDef(),
    EcnDef(),
    SharedbufDef(),
    LargestDef(),
    NewestDef(),
    HogdropDef(),
    QlimitDef(),
    ReserveDef(),
    BoostDef(),
    RoundrobinDef(),
    WrrDef(),
    DrrDef(),
    FairsrcDef(),
    DeadlineDef(),
    LongestDef(),
    LifoDef(),
    WfqDef(),
    HybridDef(),
    StarveDef(),
    MirrorDef(),
    MulticastDef(),
    FragmentDef(),
    TunnelDef(),
    ArpDef(),
    CutthroughDef(),
    LagDef(),
    PortprioDef(),
    EgressDef(),
    FlowstatsDef(),
    LatencyDef(),
    HistogramDef(),
    DropstatsDef(),
    WatermarkDef(),
    RoutelogDef(),
    TimelineDef(),
    SlaDef(),
    ToptalkersDef(),
    ClearDef(),
]
BY_NAME: Dict[str, FeatureDef] = {d.NAME: d for d in DEFS}
assert list(BY_NAME) == list(FEATURES), "the two registries must list the same features in the same order"


def active(spec: RouterSpec) -> List[Tuple[FeatureDef, Dict]]:
    """The features of `spec` with their parameters, in registry order."""
    return [(BY_NAME[name], dict(params)) for name, params in spec.features]


def policy_owner(spec: RouterSpec) -> FeatureDef:
    return next(d for d, _ in active(spec) if spec.policy in d.POLICIES)


def drop_owner(spec: RouterSpec) -> FeatureDef:
    return next(d for d, _ in active(spec) if spec.drop in d.DROPS)


def lookup_owner(spec: RouterSpec) -> FeatureDef:
    return next(d for d, _ in active(spec) if spec.lookup in d.LOOKUPS)


def all_policies(spec: RouterSpec) -> Tuple[str, ...]:
    from staminabench.benchmarks.router_sim.spec import CORE_POLICIES
    return CORE_POLICIES + tuple(policy for d, _ in active(spec) for policy in d.POLICIES)


def all_drops(spec: RouterSpec) -> Tuple[str, ...]:
    from staminabench.benchmarks.router_sim.spec import CORE_DROPS
    return CORE_DROPS + tuple(rule for d, _ in active(spec) for rule in d.DROPS)


def all_lookups(spec: RouterSpec) -> Tuple[str, ...]:
    from staminabench.benchmarks.router_sim.spec import CORE_LOOKUPS
    return CORE_LOOKUPS + tuple(rule for d, _ in active(spec) for rule in d.LOOKUPS)
