"""The registry of optional features, in registry order: the order in which the simulator calls them and in which
their sections appear in the specification."""

from .acl import Acl
from .aging import Aging
from .arp import Arp
from .backpressure import Backpressure
from .blackhole import Blackhole
from .boost import Boost
from .budget import Budget
from .classes import Classes
from .clear import Clear
from .coalesce import Coalesce
from .conntrack import Conntrack
from .cutthrough import Cutthrough
from .damping import Damping
from .deadline import Deadline
from .dedup import Dedup
from .drain import Drain
from .dropstats import Dropstats
from .drr import Drr
from .ecmp import Ecmp
from .ecn import Ecn
from .egress import Egress
from .fairsrc import Fairsrc
from .flowstats import Flowstats
from .fragment import Fragment
from .gap import Gap
from .halfduplex import Halfduplex
from .histogram import Histogram
from .hogdrop import Hogdrop
from .hybrid import Hybrid
from .ingresscap import Ingresscap
from .lag import Lag
from .largest import Largest
from .latency import Latency
from .lifo import Lifo
from .linkdown import Linkdown
from .llq import Llq
from .local import Local
from .longest import Longest
from .metric import Metric
from .mirror import Mirror
from .multicast import Multicast
from .nat import Nat
from .newest import Newest
from .noise import Noise
from .pause import Pause
from .pbr import Pbr
from .pinning import Pinning
from .police import Police
from .portprio import Portprio
from .preempt import Preempt
from .qlimit import Qlimit
from .quota import Quota
from .ratelimit import Ratelimit
from .rates import Rates
from .recursive import Recursive
from .red import Red
from .remark import Remark
from .reserve import Reserve
from .roundrobin import Roundrobin
from .routeage import Routeage
from .routecache import Routecache
from .routelog import Routelog
from .rpf import Rpf
from .shaper import Shaper
from .sharedbuf import Sharedbuf
from .shun import Shun
from .sla import Sla
from .sleep import Sleep
from .slots import Slots
from .spill import Spill
from .starve import Starve
from .timeline import Timeline
from .toptalkers import Toptalkers
from .ttl import Ttl
from .tunnel import Tunnel
from .unroute import Unroute
from .vlan import Vlan
from .warmup import Warmup
from .watermark import Watermark
from .wfq import Wfq
from .wrr import Wrr

FEATURES = {cls.NAME: cls for cls in (
    Ttl,
    Acl,
    Police,
    Nat,
    Conntrack,
    Dedup,
    Quota,
    Shun,
    Local,
    Rpf,
    Backpressure,
    Ingresscap,
    Ratelimit,
    Remark,
    Vlan,
    Linkdown,
    Unroute,
    Metric,
    Ecmp,
    Spill,
    Blackhole,
    Routeage,
    Pbr,
    Damping,
    Recursive,
    Pinning,
    Shaper,
    Pause,
    Preempt,
    Sleep,
    Rates,
    Noise,
    Gap,
    Coalesce,
    Halfduplex,
    Slots,
    Warmup,
    Budget,
    Drain,
    Routecache,
    Llq,
    Aging,
    Classes,
    Red,
    Ecn,
    Sharedbuf,
    Largest,
    Newest,
    Hogdrop,
    Qlimit,
    Reserve,
    Boost,
    Roundrobin,
    Wrr,
    Drr,
    Fairsrc,
    Deadline,
    Longest,
    Lifo,
    Wfq,
    Hybrid,
    Starve,
    Mirror,
    Multicast,
    Fragment,
    Tunnel,
    Arp,
    Cutthrough,
    Lag,
    Portprio,
    Egress,
    Flowstats,
    Latency,
    Histogram,
    Dropstats,
    Watermark,
    Routelog,
    Timeline,
    Sla,
    Toptalkers,
    Clear,
)}
