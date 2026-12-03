"""Channels on hand-checked workloads, derived from the texts of the Channels section."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

EMPTY = ["CHANNEL 1 0 0 0", "CHANNEL 2 0 0 0"]


def ch_spec(cpus, capacities, serve="FIFO", timeout=10):
    return spec_of(cpus=cpus, policy="FCFS",
                   features={"channel": {"capacities": capacities, "serve": serve, "timeout": timeout}})


def test_hand_over_on_a_channel_without_buffer():
    # Channel 1 has capacity 0: s blocks at t1 until r receives at t3, which writes SENT for s and then RECEIVED.
    out = run(ch_spec(2, (0, 1)), """
        SPAWN at=0 name=s prio=5 prog=C1,M1,C1
        SPAWN at=0 name=r prio=5 prog=C3,R1,C1
    """)
    assert out == [
        "0 ARRIVE s", "0 ARRIVE r", "0 DISPATCH s 0", "0 DISPATCH r 1",
        "1 BLOCK s SEND",
        "3 SENT s 1", "3 RECEIVED r 1 s", "3 WAKE s", "3 DISPATCH s 0",
        "4 EXIT s", "4 EXIT r",
        "END 4", "PROC s EXITED 4 2 0", "PROC r EXITED 4 4 0", "CPU 0 2 2", "CPU 1 4 1",
    ] + EMPTY


def test_buffer_refill_serves_the_most_urgent_sender():
    # Channel 2 holds 1 message: a's message fills it at t1, and b then c block as senders. Each receive of r takes
    # the oldest message and lets the most urgent waiting sender put its message in the buffer: c (9) at t4, b at t5.
    out = run(ch_spec(3, (0, 1), serve="PRIORITY"), """
        SPAWN at=0 name=a prio=3 prog=C1,M2,C1
        SPAWN at=0 name=b prio=4 prog=C1,M2,C1
        SPAWN at=0 name=c prio=9 prog=C1,M2,C1
        SPAWN at=1 name=r prio=5 prog=C3,R2,C1,R2,C1,R2,C1
    """)
    assert out == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "0 DISPATCH b 1", "0 DISPATCH c 2",
        "1 SENT a 2", "1 BLOCK b SEND", "1 BLOCK c SEND", "1 ARRIVE r", "1 DISPATCH r 1",
        "2 EXIT a",
        "4 RECEIVED r 2 a", "4 SENT c 2", "4 WAKE c", "4 DISPATCH c 0",
        "5 EXIT c", "5 RECEIVED r 2 c", "5 SENT b 2", "5 WAKE b", "5 DISPATCH b 0",
        "6 EXIT b", "6 RECEIVED r 2 b",
        "7 EXIT r",
        "END 7", "PROC a EXITED 2 2 0", "PROC b EXITED 6 2 0", "PROC c EXITED 5 2 0", "PROC r EXITED 7 6 0",
        "CPU 0 4 3", "CPU 1 7 2", "CPU 2 1 1",
    ] + EMPTY


def test_fifo_serves_the_first_sender():
    # With FIFO, b, the first waiting sender, refills the buffer at t4.
    out = run(ch_spec(3, (0, 1), serve="FIFO"), """
        SPAWN at=0 name=a prio=3 prog=C1,M2,C1
        SPAWN at=0 name=b prio=4 prog=C1,M2,C1
        SPAWN at=0 name=c prio=9 prog=C1,M2,C1
        SPAWN at=1 name=r prio=5 prog=C3,R2,C1,R2,C1,R2,C1
    """)
    assert out[12:14] == ["4 RECEIVED r 2 a", "4 SENT b 2"]


def test_receiver_and_sender_time_out():
    # r waits to receive at t1 and times out at t1 + 3 = 4. s sends at t7 with no receiver on a channel of capacity
    # 0, waits, and times out at t10 without sending.
    out = run(ch_spec(1, (0, 0), timeout=3), """
        SPAWN at=0 name=r prio=5 prog=C1,R1,C1
        SPAWN at=0 name=s prio=5 prog=C6,M1,C1
    """)
    assert out == [
        "0 ARRIVE r", "0 ARRIVE s", "0 DISPATCH r 0",
        "1 BLOCK r RECV", "1 DISPATCH s 0",
        "4 CHANNEL_TIMEOUT r 1", "4 WAKE r",
        "7 BLOCK s SEND", "7 DISPATCH r 0",
        "8 EXIT r",
        "10 CHANNEL_TIMEOUT s 1", "10 WAKE s", "10 DISPATCH s 0",
        "11 EXIT s",
        "END 11", "PROC r EXITED 8 2 3", "PROC s EXITED 11 7 1", "CPU 0 9 4",
    ] + EMPTY


def test_killed_sender_sends_nothing_and_buffer_stays():
    # Channel 1 holds 1 message: s1's message stays in the buffer after s1 exits; s2 waits as a sender and is killed
    # at t3, so its message is never sent. The report shows 1 buffered message and empty queues.
    spec = spec_of(cpus=2, policy="FCFS",
                   features={"channel": {"capacities": (1, 0), "serve": "FIFO", "timeout": 10},
                             "kill": {"blocked": "NOW"}})
    out = run(spec, """
        SPAWN at=0 name=sa prio=5 prog=C1,M1,C1
        SPAWN at=0 name=sb prio=5 prog=C1,M1,C1
        KILL at=3 name=sb
    """)
    assert out == [
        "0 ARRIVE sa", "0 ARRIVE sb", "0 DISPATCH sa 0", "0 DISPATCH sb 1",
        "1 SENT sa 1", "1 BLOCK sb SEND",
        "2 EXIT sa",
        "3 KILLED sb",
        "END 4", "PROC sa EXITED 2 2 0", "PROC sb KILLED 3 1 0", "CPU 0 2 1", "CPU 1 1 1",
        "CHANNEL 1 1 0 0", "CHANNEL 2 0 0 0",
    ]


def test_smoke():
    smoke(["channel"])
    smoke(["channel", "fork", "kill", "barrier"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("channel", n_specs=10)
    capacities = sum(n for key, n in found.items() if key.startswith("Channel "))
    assert found.get("add", 0) >= 8, found
    assert capacities >= 6, found
    assert found.get("A channel", 0) >= 6, found
    assert found.get("A process", 0) >= 6, found
