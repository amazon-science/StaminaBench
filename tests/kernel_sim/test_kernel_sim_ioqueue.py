"""Device queues on hand-checked workloads: full queues, the overflow list, the moves into the queue after a start and
after a termination, the shortest-first order, and kills."""

import random

from kernel_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec


def spec(depth=1, order="FIFO", kill=None):
    features = {"devices": {"order": order, "factors": (1, 1)}, "ioqueue": {"depth": depth}}
    if kill:
        features["kill"] = {"blocked": kill}
    return spec_of(cpus=1, policy="FCFS", features=features)


def test_full_queue_and_moves_after_start():
    out = run(spec(depth=1), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I4,C1 dev=1
        SPAWN at=0 name=bbb prio=5 prog=C1,I1,C1 dev=1
        SPAWN at=0 name=ccc prio=5 prog=C1,I2,C1 dev=1
        SPAWN at=0 name=ddd prio=5 prog=C1,I1,C1 dev=1
    """)
    # aaa's request starts at once (1 + 4 = 5). bbb's joins the empty queue; then the queue holds 1 request, so the
    # requests of ccc and ddd find it full: BLOCK IOFULL, overflow list [ccc, ddd]. At 5 the device finishes aaa's,
    # starts bbb's from the queue (ends 6), and the first of the overflow list, ccc's, joins the queue right after
    # the IO_START. At 6 ccc's starts (ends 8) and ddd's moves in; at 8 ddd's starts (ends 9).
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 ARRIVE ddd", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 IO_START aaa 1", "1 DISPATCH bbb 0",
        "2 BLOCK bbb IO", "2 DISPATCH ccc 0",
        "3 BLOCK ccc IOFULL", "3 DISPATCH ddd 0",
        "4 BLOCK ddd IOFULL",
        "5 WAKE aaa", "5 IO_START bbb 1", "5 IO_QUEUE ccc 1", "5 DISPATCH aaa 0",
        "6 EXIT aaa", "6 WAKE bbb", "6 IO_START ccc 1", "6 IO_QUEUE ddd 1", "6 DISPATCH bbb 0",
        "7 EXIT bbb",
        "8 WAKE ccc", "8 IO_START ddd 1", "8 DISPATCH ccc 0",
        "9 EXIT ccc", "9 WAKE ddd", "9 DISPATCH ddd 0",
        "10 EXIT ddd",
        "END 10", "PROC aaa EXITED 6 2 0", "PROC bbb EXITED 7 2 1", "PROC ccc EXITED 9 2 2",
        "PROC ddd EXITED 10 2 3", "CPU 0 8 8", "DEVICE 1 4 8", "DEVICE 2 0 0", "OVERFLOW 1 2", "OVERFLOW 2 0",
    ]


def test_shortest_takes_only_from_the_queue_and_kills_move_requests():
    out = run(spec(depth=2, order="SHORTEST", kill="NOW"), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I5,C1 dev=1
        SPAWN at=0 name=bbb prio=5 prog=C1,I4,C1 dev=1
        SPAWN at=0 name=ccc prio=5 prog=C1,I3,C1 dev=1
        SPAWN at=0 name=ddd prio=5 prog=C1,I1,C1 dev=1
        SPAWN at=0 name=eee prio=5 prog=C1,I3,C1 dev=1
        SPAWN at=0 name=fff prio=5 prog=C1,I2,C1 dev=1
        KILL at=7 name=bbb
        KILL at=7 name=fff
    """)
    # aaa's request is served from 1 to 6; the queue takes bbb's (4) and ccc's (3); ddd's (1), eee's (3) and fff's (2)
    # overflow. At 6 the device starts the shortest request of its queue, ccc's (ends 9), although ddd's is shorter:
    # it is in the overflow list. ddd's joins the queue: [bbb 4, ddd 1]. At 7 the kill of bbb takes its request out of
    # the queue, so eee's moves in: [ddd 1, eee 3]. The kill of fff takes its request out of the overflow list without
    # an event. At 9 ddd's starts (ends 10), at 10 eee's (ends 13).
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 ARRIVE ddd", "0 ARRIVE eee", "0 ARRIVE fff",
        "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 IO_START aaa 1", "1 DISPATCH bbb 0",
        "2 BLOCK bbb IO", "2 DISPATCH ccc 0",
        "3 BLOCK ccc IO", "3 DISPATCH ddd 0",
        "4 BLOCK ddd IOFULL", "4 DISPATCH eee 0",
        "5 BLOCK eee IOFULL", "5 DISPATCH fff 0",
        "6 BLOCK fff IOFULL", "6 WAKE aaa", "6 IO_START ccc 1", "6 IO_QUEUE ddd 1", "6 DISPATCH aaa 0",
        "7 EXIT aaa", "7 KILLED bbb", "7 IO_QUEUE eee 1", "7 KILLED fff",
        "9 WAKE ccc", "9 IO_START ddd 1", "9 DISPATCH ccc 0",
        "10 EXIT ccc", "10 WAKE ddd", "10 IO_START eee 1", "10 DISPATCH ddd 0",
        "11 EXIT ddd",
        "13 WAKE eee", "13 DISPATCH eee 0",
        "14 EXIT eee",
        "END 14", "PROC aaa EXITED 7 2 0", "PROC bbb KILLED 7 1 1", "PROC ccc EXITED 10 2 2",
        "PROC ddd EXITED 11 2 3", "PROC eee EXITED 14 2 4", "PROC fff KILLED 7 1 5", "CPU 0 10 10",
        "DEVICE 1 4 12", "DEVICE 2 0 0", "OVERFLOW 1 3", "OVERFLOW 2 0",
    ]


def test_kill_of_the_served_request_starts_then_moves():
    out = run(spec(depth=1, kill="NOW"), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I5,C1 dev=1
        SPAWN at=0 name=bbb prio=5 prog=C1,I1,C1 dev=1
        SPAWN at=0 name=ccc prio=5 prog=C1,I1,C1 dev=1
        KILL at=4 name=aaa
    """)
    # The kill of aaa stops its request (served 1 to 3), the device starts bbb's from the queue (IO_START, ends 5),
    # and then ccc's moves from the overflow list into the queue (IO_QUEUE). Busy: 3 + 1 + 1.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 IO_START aaa 1", "1 DISPATCH bbb 0",
        "2 BLOCK bbb IO", "2 DISPATCH ccc 0",
        "3 BLOCK ccc IOFULL",
        "4 KILLED aaa", "4 IO_START bbb 1", "4 IO_QUEUE ccc 1",
        "5 WAKE bbb", "5 IO_START ccc 1", "5 DISPATCH bbb 0",
        "6 EXIT bbb", "6 WAKE ccc", "6 DISPATCH ccc 0",
        "7 EXIT ccc",
        "END 7", "PROC aaa KILLED 4 1 0", "PROC bbb EXITED 6 2 1", "PROC ccc EXITED 7 2 2", "CPU 0 5 5",
        "DEVICE 1 2 5", "DEVICE 2 0 0", "OVERFLOW 1 1", "OVERFLOW 2 0",
    ]


def test_pending_kill_of_an_overflowing_process():
    out = run(spec(depth=1, kill="ON_WAKE"), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I3,C1 dev=1
        SPAWN at=0 name=bbb prio=5 prog=C1,I2,C1 dev=1
        SPAWN at=0 name=ccc prio=5 prog=C1,I1,C1 dev=1
        KILL at=3 name=ccc
    """)
    # ccc blocks with IOFULL at 3, and the KILL finds it BLOCKED: pending. Its request still moves into the queue at
    # 4 and is served from 6 to 7; when it ends, ccc is killed instead of waking, and the request counts as finished.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 IO_START aaa 1", "1 DISPATCH bbb 0",
        "2 BLOCK bbb IO", "2 DISPATCH ccc 0",
        "3 BLOCK ccc IOFULL", "3 KILL_PENDING ccc",
        "4 WAKE aaa", "4 IO_START bbb 1", "4 IO_QUEUE ccc 1", "4 DISPATCH aaa 0",
        "5 EXIT aaa",
        "6 WAKE bbb", "6 IO_START ccc 1", "6 DISPATCH bbb 0",
        "7 EXIT bbb", "7 KILLED ccc",
        "END 8", "PROC aaa EXITED 5 2 0", "PROC bbb EXITED 7 2 1", "PROC ccc KILLED 7 1 2", "CPU 0 5 5",
        "DEVICE 1 3 6", "DEVICE 2 0 0", "OVERFLOW 1 1", "OVERFLOW 2 0",
    ]


def test_ioqueue_smoke():
    smoke(["ioqueue"], n_specs=8, n_workloads=10)
    smoke(["ioqueue", "kill", "stop", "fork", "sleep", "memory", "swap"], n_specs=8, n_workloads=10, seed=3)


def test_ioqueue_changes_have_witnesses():
    found = witnessed_changes("ioqueue", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert found.get("The queue of a device", 0) >= 5, found


def test_ioqueue_texts_render_without_placeholders():
    rnd = random.Random(0)
    for _ in range(10):
        names = ["ioqueue"] + rnd.sample(["fork", "kill", "stop", "memory"], rnd.randint(0, 4))
        text = describe_spec(with_features(sample_initial_spec(rnd), names, rnd))
        assert "{" not in text and "}" not in text and "IOFULL" in text
