"""The registry of optional features, in registry order: the order in which the simulator calls them and in which
their sections appear in the specification."""

from .affinity import Affinity
from .aging import Aging
from .alerts import Alerts
from .amend import Amend
from .backlog import Backlog
from .batching import Batching
from .breaks import Breaks
from .cancel import Cancel
from .capacity import Capacity
from .caps import Caps
from .carriers import Carriers
from .checks import Checks
from .consolidate import Consolidate
from .counts import Counts
from .credit import Credit
from .customers import Customers
from .damage import Damage
from .docks import Docks
from .dropship import Dropship
from .due import Due
from .duepolicy import Duepolicy
from .expiry import Expiry
from .fair import Fair
from .fatigue import Fatigue
from .fefo import Fefo
from .fillrate import Fillrate
from .fitlot import Fitlot
from .histogram import Histogram
from .holds import Holds
from .idlework import Idlework
from .inbound import Inbound
from .itemstats import Itemstats
from .kits import Kits
from .largelot import Largelot
from .largest import Largest
from .lineorder import Lineorder
from .lines import Lines
from .locks import Locks
from .lotreport import Lotreport
from .maxship import Maxship
from .merge import Merge
from .minship import Minship
from .nearfull import Nearfull
from .nomix import Nomix
from .noskip import Noskip
from .orderlog import Orderlog
from .outage import Outage
from .packing import Packing
from .pickerstats import Pickerstats
from .pickorder import Pickorder
from .preempt import Preempt
from .prorata import Prorata
from .putaway import Putaway
from .quarantine import Quarantine
from .quotas import Quotas
from .recall import Recall
from .reorder import Reorder
from .reprio import Reprio
from .reserve import Reserve
from .returns import Returns
from .roundrobin import Roundrobin
from .rush import Rush
from .safety import Safety
from .shifts import Shifts
from .shortship import Shortship
from .sizes import Sizes
from .sla import Sla
from .smalllot import Smalllot
from .snapshot import Snapshot
from .splitpick import Splitpick
from .stale import Stale
from .stockage import Stockage
from .subs import Subs
from .tasklog import Tasklog
from .taskprio import Taskprio
from .timeline import Timeline
from .topup import Topup
from .travel import Travel
from .utilization import Utilization
from .waitpolicy import Waitpolicy
from .waitstats import Waitstats
from .waves import Waves
from .zones import Zones

FEATURES = {
    "cancel": Cancel,
    "amend": Amend,
    "holds": Holds,
    "rush": Rush,
    "credit": Credit,
    "due": Due,
    "waves": Waves,
    "aging": Aging,
    "returns": Returns,
    "kits": Kits,
    "subs": Subs,
    "expiry": Expiry,
    "fefo": Fefo,
    "quarantine": Quarantine,
    "damage": Damage,
    "capacity": Capacity,
    "reorder": Reorder,
    "putaway": Putaway,
    "safety": Safety,
    "nomix": Nomix,
    "locks": Locks,
    "counts": Counts,
    "breaks": Breaks,
    "shifts": Shifts,
    "zones": Zones,
    "batching": Batching,
    "sizes": Sizes,
    "fatigue": Fatigue,
    "preempt": Preempt,
    "pickorder": Pickorder,
    "travel": Travel,
    "splitpick": Splitpick,
    "idlework": Idlework,
    "carriers": Carriers,
    "packing": Packing,
    "docks": Docks,
    "minship": Minship,
    "maxship": Maxship,
    "snapshot": Snapshot,
    "lotreport": Lotreport,
    "alerts": Alerts,
    "backlog": Backlog,
    "waitstats": Waitstats,
    "caps": Caps,
    "reserve": Reserve,
    "noskip": Noskip,
    "topup": Topup,
    "lineorder": Lineorder,
    "largest": Largest,
    "lines": Lines,
    "duepolicy": Duepolicy,
    "waitpolicy": Waitpolicy,
    "prorata": Prorata,
    "roundrobin": Roundrobin,
    "fair": Fair,
    "nearfull": Nearfull,
    "smalllot": Smalllot,
    "largelot": Largelot,
    "fitlot": Fitlot,
    "outage": Outage,
    "recall": Recall,
    "merge": Merge,
    "reprio": Reprio,
    "inbound": Inbound,
    "taskprio": Taskprio,
    "stale": Stale,
    "checks": Checks,
    "affinity": Affinity,
    "customers": Customers,
    "consolidate": Consolidate,
    "shortship": Shortship,
    "quotas": Quotas,
    "dropship": Dropship,
    "orderlog": Orderlog,
    "tasklog": Tasklog,
    "itemstats": Itemstats,
    "pickerstats": Pickerstats,
    "timeline": Timeline,
    "sla": Sla,
    "fillrate": Fillrate,
    "histogram": Histogram,
    "utilization": Utilization,
    "stockage": Stockage,
}
