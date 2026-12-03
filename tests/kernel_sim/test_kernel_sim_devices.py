"""Devices on hand-checked workloads: requests, factors, the service order, wakeups after timer waits, and kills."""

import random

from kernel_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec


def devices(order="FIFO", factors=(1, 1)):
    return {"order": order, "factors": factors}


def test_fifo_queue_and_factors():
    spec = spec_of(cpus=1, policy="FCFS", features={"devices": devices("FIFO", (2, 1))})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I2,C1 dev=1
        SPAWN at=0 name=bbb prio=5 prog=C1,I1,C1 dev=1
        SPAWN at=0 name=ccc prio=5 prog=C1,I3,C1 dev=2
    """)
    # aaa's request needs 2 x 2 = 4 ticks: started at 1, it ends at 5. bbb's request waits in the queue of device 1
    # and starts at 5, when aaa's ends: 1 x 2 = 2 ticks, so it ends at 7. ccc's request on device 2 (factor 1) starts
    # at 3 and ends at 6. Busy: device 1 serves ticks 1-4 and 5-6, device 2 ticks 3-5.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 IO_START aaa 1", "1 DISPATCH bbb 0",
        "2 BLOCK bbb IO", "2 DISPATCH ccc 0",
        "3 BLOCK ccc IO", "3 IO_START ccc 2",
        "5 WAKE aaa", "5 IO_START bbb 1", "5 DISPATCH aaa 0",
        "6 EXIT aaa", "6 WAKE ccc", "6 DISPATCH ccc 0",
        "7 EXIT ccc", "7 WAKE bbb", "7 DISPATCH bbb 0",
        "8 EXIT bbb",
        "END 8", "PROC aaa EXITED 6 2 0", "PROC bbb EXITED 8 2 1", "PROC ccc EXITED 7 2 2", "CPU 0 6 6",
        "DEVICE 1 2 6", "DEVICE 2 1 3",
    ]


def test_shortest_first_and_timer_waits_wake_first():
    spec = spec_of(cpus=1, policy="FCFS", features={"devices": devices("SHORTEST")})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I3,C1 dev=1
        SPAWN at=0 name=bbb prio=5 prog=C1,I2,C1 dev=1
        SPAWN at=0 name=ccc prio=5 prog=C1,I1,C1 dev=1
        SPAWN at=0 name=ddd prio=5 prog=C1,I3,C1
    """)
    # At 4, aaa's request ends and the device takes the shortest waiting one, ccc's (1 tick) before bbb's (2 ticks).
    # ddd has no device: its wait ends at 4 + 3 = 7, the tick at which bbb's request (started at 5) ends too. The
    # timer wait of ddd ends first, then the device finishes bbb's request.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 ARRIVE ddd", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 IO_START aaa 1", "1 DISPATCH bbb 0",
        "2 BLOCK bbb IO", "2 DISPATCH ccc 0",
        "3 BLOCK ccc IO", "3 DISPATCH ddd 0",
        "4 BLOCK ddd IO", "4 WAKE aaa", "4 IO_START ccc 1", "4 DISPATCH aaa 0",
        "5 EXIT aaa", "5 WAKE ccc", "5 IO_START bbb 1", "5 DISPATCH ccc 0",
        "6 EXIT ccc",
        "7 WAKE ddd", "7 WAKE bbb", "7 DISPATCH ddd 0",
        "8 EXIT ddd", "8 DISPATCH bbb 0",
        "9 EXIT bbb",
        "END 9", "PROC aaa EXITED 5 2 0", "PROC bbb EXITED 9 2 2", "PROC ccc EXITED 6 2 2",
        "PROC ddd EXITED 8 2 3", "CPU 0 8 8", "DEVICE 1 3 6", "DEVICE 2 0 0",
    ]


def test_kill_stops_request_before_wakeups():
    spec = spec_of(cpus=1, policy="FCFS", wake_first=False,
                   features={"kill": {"blocked": "NOW"}, "devices": devices("FIFO")})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I3,C1 dev=1
        SPAWN at=0 name=bbb prio=5 prog=C1,I2,C1 dev=1
        SPAWN at=0 name=ccc prio=5 prog=C1,I2,C1 dev=1
        KILL at=4 name=aaa
        KILL at=4 name=bbb
    """)
    # aaa's request would end at 4, but the commands step comes first: the kill stops it unfinished, and bbb's
    # request starts at 4. The kill of bbb stops that one at once (0 ticks served), and ccc's starts at 4, ending at
    # 6. Done counts only ccc's request; busy is 3 (aaa) + 0 (bbb) + 2 (ccc).
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 IO_START aaa 1", "1 DISPATCH bbb 0",
        "2 BLOCK bbb IO", "2 DISPATCH ccc 0",
        "3 BLOCK ccc IO",
        "4 KILLED aaa", "4 IO_START bbb 1", "4 KILLED bbb", "4 IO_START ccc 1",
        "6 WAKE ccc", "6 DISPATCH ccc 0",
        "7 EXIT ccc",
        "END 7", "PROC aaa KILLED 4 1 0", "PROC bbb KILLED 4 1 1", "PROC ccc EXITED 7 2 2", "CPU 0 4 4",
        "DEVICE 1 1 5", "DEVICE 2 0 0",
    ]


def test_pending_kill_at_finish_and_child_device():
    spec = spec_of(cpus=1, policy="FCFS", features={
        "fork": {"child_queue": "TAIL", "child_prio": "SAME"}, "kill": {"blocked": "ON_WAKE"},
        "devices": devices("FIFO", (1, 2))})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,F,C1,I2,C1 dev=2
        KILL at=3 name=aaa
    """)
    # The child aaa.1 has device 2 too, so its request waits behind aaa's (2 x 2 = 4 ticks, from 2 to 6). The kill of
    # aaa is pending; when the device finishes its request at 6, aaa is killed instead of waking, and only then the
    # device starts aaa.1's request, which ends at 10.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0",
        "1 FORK aaa aaa.1",
        "2 BLOCK aaa IO", "2 IO_START aaa 2", "2 DISPATCH aaa.1 0",
        "3 BLOCK aaa.1 IO", "3 KILL_PENDING aaa",
        "6 KILLED aaa", "6 IO_START aaa.1 2",
        "10 WAKE aaa.1", "10 DISPATCH aaa.1 0",
        "11 EXIT aaa.1",
        "END 11", "PROC aaa KILLED 6 2 0 -", "PROC aaa.1 EXITED 11 2 1 aaa", "CPU 0 4 3",
        "DEVICE 1 0 0", "DEVICE 2 2 8",
    ]


def test_devices_smoke():
    smoke(["devices"], n_specs=10, n_workloads=10)
    smoke(["devices", "mutex", "fork", "kill", "paging"], n_specs=10, n_workloads=10, seed=1)


def test_devices_changes_have_witnesses():
    found = witnessed_changes("devices", n_specs=8)
    assert found.get("add", 0) >= 6, found
    for key in ("A device", "Device 1", "Device 2"):
        assert found.get(key, 0) >= 4, found


def test_devices_texts_render_without_placeholders():
    rnd = random.Random(0)
    for _ in range(10):
        names = ["devices"] + rnd.sample(['fork', 'kill', 'paging'], rnd.randint(0, 3))
        spec = with_features(sample_initial_spec(rnd), names, rnd)
        text = describe_spec(spec)
        assert "{" not in text and "}" not in text
