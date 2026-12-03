"""The registry of optional features, in registry order: the order in which the simulator calls them and in which
their sections appear in the specification."""

from .aging import Aging
from .alternates import Alternates
from .breakdowns import Breakdowns
from .buffers import Buffers
from .cadence import Cadence
from .cancel import Cancel
from .conwip import Conwip
from .costs import Costs
from .critratio import Critratio
from .cureboost import Cureboost
from .cycle import Cycle
from .duedates import Duedates
from .eligibility import Eligibility
from .energy import Energy
from .expedite import Expedite
from .fixinherit import Fixinherit
from .fixtimeout import Fixtimeout
from .fixtures import Fixtures
from .flowstats import Flowstats
from .gather import Gather
from .gridlock import Gridlock
from .histogram import Histogram
from .hold import Hold
from .hotlots import Hotlots
from .inspection import Inspection
from .join import Join
from .kanban import Kanban
from .lastmachine import Lastmachine
from .lateboost import Lateboost
from .lookahead import Lookahead
from .lotsize import Lotsize
from .lpt import Lpt
from .maintenance import Maintenance
from .maxflow import Maxflow
from .operators import Operators
from .opsrules import Opsrules
from .orphans import Orphans
from .outsourcing import Outsourcing
from .ovens import Ovens
from .preemptguard import Preemptguard
from .progress import Progress
from .promote import Promote
from .qtime import Qtime
from .racks import Racks
from .recall import Recall
from .replace import Replace
from .reroute import Reroute
from .reserve import Reserve
from .setupaware import Setupaware
from .setups import Setups
from .shifts import Shifts
from .slack import Slack
from .snapshot import Snapshot
from .speeds import Speeds
from .split import Split
from .srpt import Srpt
from .starvation import Starvation
from .stationstats import Stationstats
from .status import Status
from .stores import Stores
from .timeline import Timeline
from .tooling import Tooling
from .trace import Trace
from .transport import Transport
from .utilization import Utilization
from .warmup import Warmup
from .wiplog import Wiplog
from .workrules import Workrules
from .wspt import Wspt
from .pause import Pause
from .quota import Quota
from .alarm import Alarm
from .precedence import Precedence
from .pallets import Pallets
from .pinning import Pinning
from .defects import Defects
from .swap import Swap
from .lifo import Lifo
from .winq import Winq
from .eventcount import Eventcount
from .ranking import Ranking
from .waitstats import Waitstats
from .jobpath import Jobpath
from .sla import Sla

FEATURES = {f.NAME: f for f in (
    Fixtures,
    Fixinherit,
    Fixtimeout,
    Tooling,
    Operators,
    Stores,
    Gather,
    Racks,
    Ovens,
    Lotsize,
    Split,
    Join,
    Inspection,
    Replace,
    Reroute,
    Qtime,
    Cancel,
    Hold,
    Expedite,
    Maxflow,
    Promote,
    Recall,
    Setups,
    Setupaware,
    Breakdowns,
    Maintenance,
    Shifts,
    Warmup,
    Speeds,
    Eligibility,
    Lastmachine,
    Buffers,
    Alternates,
    Transport,
    Cadence,
    Conwip,
    Kanban,
    Energy,
    Reserve,
    Outsourcing,
    Aging,
    Progress,
    Cureboost,
    Duedates,
    Lateboost,
    Hotlots,
    Starvation,
    Lookahead,
    Preemptguard,
    Slack,
    Critratio,
    Workrules,
    Opsrules,
    Wspt,
    Lpt,
    Srpt,
    Cycle,
    Snapshot,
    Status,
    Stationstats,
    Flowstats,
    Utilization,
    Histogram,
    Timeline,
    Wiplog,
    Costs,
    Trace,
    Pause,
    Quota,
    Alarm,
    Precedence,
    Pallets,
    Pinning,
    Defects,
    Swap,
    Lifo,
    Winq,
    Eventcount,
    Ranking,
    Waitstats,
    Jobpath,
    Sla,
    Gridlock,
    Orphans,
)}
