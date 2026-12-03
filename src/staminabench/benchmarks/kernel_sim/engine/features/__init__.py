"""The registry of optional features, in registry order: the order in which the simulator calls them and in which
their sections appear in the specification."""

from .accounting import Accounting
from .affinity import Affinity
from .aging import Aging
from .barrier import Barrier
from .batch import Batch
from .ceiling import Ceiling
from .channel import Channel
from .chclose import Chclose
from .compaction import Compaction
from .condvar import Condvar
from .cpulimit import Cpulimit
from .credit import Credit
from .deadlock import Deadlock
from .decay import Decay
from .devices import Devices
from .dynslice import Dynslice
from .edf import Edf
from .events import Events
from .exec import Exec
from .fair import Fair
from .fork import Fork
from .forkslice import Forkslice
from .histogram import Histogram
from .hotplug import Hotplug
from .hrrn import Hrrn
from .idle import Idle
from .inherit import Inherit
from .interactive import Interactive
from .iocost import Iocost
from .ioqueue import Ioqueue
from .irq import Irq
from .kill import Kill
from .loadavg import Loadavg
from .locktimeout import Locktimeout
from .lottery import Lottery
from .maxprocs import Maxprocs
from .memory import Memory
from .mlfq import Mlfq
from .mutex import Mutex
from .oom import Oom
from .orphans import Orphans
from .paging import Paging
from .powercap import Powercap
from .profile import Profile
from .ps import Ps
from .quota import Quota
from .renice import Renice
from .respawn import Respawn
from .rwlock import Rwlock
from .semaphore import Semaphore
from .signals import Signals
from .sjf import Sjf
from .sleep import Sleep
from .slicegrow import Slicegrow
from .slices import Slices
from .snapshot import Snapshot
from .speed import Speed
from .spinlock import Spinlock
from .stats import Stats
from .stop import Stop
from .swap import Swap
from .switchcost import Switchcost
from .timeline import Timeline
from .top import Top
from .trylock import Trylock
from .vfork import Vfork
from .wait import Wait
from .wakeboost import Wakeboost
from .watchdog import Watchdog
from .yielding import Yield

REGISTRY = (
    Mutex, Inherit, Ceiling, Locktimeout, Trylock, Semaphore, Condvar, Rwlock, Barrier, Channel, Chclose, Events,
    Spinlock, Fork, Vfork, Forkslice, Wait, Kill, Watchdog, Signals, Exec, Respawn, Stop, Renice, Cpulimit,
    Aging, Wakeboost, Decay, Interactive, Slices, Slicegrow, Dynslice, Mlfq, Fair, Lottery, Sjf, Hrrn, Credit, Edf,
    Batch, Affinity, Hotplug, Powercap, Switchcost, Idle, Irq, Speed, Devices, Ioqueue, Iocost, Memory, Compaction,
    Swap, Oom, Paging, Quota, Maxprocs, Deadlock, Yield, Sleep, Snapshot, Ps, Top, Stats, Accounting, Histogram,
    Loadavg, Profile, Timeline, Orphans,
)
FEATURES = {f.NAME: f for f in REGISTRY}
