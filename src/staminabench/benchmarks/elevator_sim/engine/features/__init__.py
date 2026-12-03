"""The registry of optional features, in registry order: the order in which the simulator calls them and in which
their sections appear in the specification."""

from .accel import Accel
from .alarms import Alarms
from .balk import Balk
from .batching import Batching
from .boardtime import Boardtime
from .breakdowns import Breakdowns
from .bypass import Bypass
from .callage import Callage
from .callog import Callog
from .cancel import Cancel
from .carstats import Carstats
from .collective import Collective
from .couriers import Couriers
from .crowding import Crowding
from .doorlog import Doorlog
from .doortime import Doortime
from .downpeak import Downpeak
from .earthquake import Earthquake
from .energy import Energy
from .errands import Errands
from .eta import Eta
from .express import Express
from .fire import Fire
from .floorclose import Floorclose
from .floorlog import Floorlog
from .fussy import Fussy
from .groups import Groups
from .histogram import Histogram
from .holddoor import Holddoor
from .homing import Homing
from .idlefirst import Idlefirst
from .independent import Independent
from .inspection import Inspection
from .lanterns import Lanterns
from .lightest import Lightest
from .lineorder import Lineorder
from .lobbyhold import Lobbyhold
from .lockout import Lockout
from .maintenance import Maintenance
from .nightmode import Nightmode
from .nudging import Nudging
from .occupancy import Occupancy
from .parking import Parking
from .passing import Passing
from .patience import Patience
from .power import Power
from .priority import Priority
from .reassign import Reassign
from .redirect import Redirect
from .reopen import Reopen
from .repress import Repress
from .rested import Rested
from .score import Score
from .sectorpolicy import Sectorpolicy
from .service import Service
from .sla import Sla
from .sleep import Sleep
from .snapshot import Snapshot
from .speeds import Speeds
from .spread import Spread
from .stairs import Stairs
from .stopsrule import Stopsrule
from .trace import Trace
from .transfers import Transfers
from .tripslog import Tripslog
from .uppeak import Uppeak
from .vip import Vip
from .waitstats import Waitstats
from .walkin import Walkin
from .weights import Weights
from .wheelchair import Wheelchair
from .wrongway import Wrongway
from .zones import Zones

FEATURES = {cls.NAME: cls for cls in (
    Patience,
    Stairs,
    Couriers,
    Transfers,
    Errands,
    Cancel,
    Redirect,
    Vip,
    Groups,
    Balk,
    Wheelchair,
    Repress,
    Lineorder,
    Walkin,
    Wrongway,
    Service,
    Breakdowns,
    Fire,
    Independent,
    Maintenance,
    Inspection,
    Earthquake,
    Power,
    Floorclose,
    Lockout,
    Weights,
    Doortime,
    Reopen,
    Nudging,
    Holddoor,
    Boardtime,
    Accel,
    Express,
    Zones,
    Speeds,
    Energy,
    Parking,
    Sleep,
    Uppeak,
    Nightmode,
    Downpeak,
    Homing,
    Spread,
    Reassign,
    Priority,
    Callage,
    Bypass,
    Batching,
    Crowding,
    Lobbyhold,
    Fussy,
    Eta,
    Collective,
    Lightest,
    Rested,
    Stopsrule,
    Score,
    Idlefirst,
    Sectorpolicy,
    Snapshot,
    Waitstats,
    Carstats,
    Passing,
    Histogram,
    Tripslog,
    Trace,
    Lanterns,
    Alarms,
    Sla,
    Occupancy,
    Floorlog,
    Callog,
    Doorlog,
)}
