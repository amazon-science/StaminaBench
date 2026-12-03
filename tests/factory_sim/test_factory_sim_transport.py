"""Transport on hand-checked workloads: rides instead of the core's transfer, the vehicle queue, the vehicle step after
the wakeups step, vehicles that drive back, a cancelled job in the vehicle queue, and jobs that count toward a
station with buffers while they wait for a vehicle."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A1,B1
    RELEASE at=0 name=bbb prio=5 route=A1,B1
    RELEASE at=0 name=ccc prio=5 route=B1,B1
"""

# 1: aaa takes vehicle 1 for 2 ticks, although the core's transfer is 0; ccc stays at B and needs no vehicle.
# 2: bbb finds no free vehicle and waits for one.
START = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
    "0 START aaa A1", "0 START ccc B1",
    "1 FINISH aaa A1", "1 LOAD aaa 1", "1 WAIT aaa MOVE", "1 FINISH ccc B1", "1 QUEUE ccc B", "1 START bbb A1",
    "1 START ccc B1",
    "2 FINISH bbb A1", "2 WAIT bbb VEHICLE", "2 FINISH ccc B1", "2 DONE ccc",
]


def test_vehicle_is_free_when_its_ride_ends():
    spec = spec_of(stations=(1, 1), transfer=0, features={"transport": {"vehicles": 1, "ticks": 2, "back": False}})
    # 3: aaa's move ends in the wakeups step; then, in the vehicle step, vehicle 1 is free and bbb takes it.
    assert run(spec, WORKLOAD) == START + [
        "3 WAKE aaa", "3 QUEUE aaa B", "3 LOAD bbb 1", "3 WAIT bbb MOVE", "3 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa",
        "5 WAKE bbb", "5 QUEUE bbb B", "5 START bbb B1",
        "6 FINISH bbb B1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 4 2 0", "JOB bbb DONE 6 2 1", "JOB ccc DONE 2 2 0", "MACHINE A1 2 2",
        "MACHINE B1 4 4", "VEHICLE 1 2",
    ]


def test_vehicle_drives_back_before_it_is_free():
    spec = spec_of(stations=(1, 1), transfer=2, features={"transport": {"vehicles": 1, "ticks": 2, "back": True}})
    # Vehicle 1, taken at 1, carries aaa until 3 and drives back until 5: bbb takes it in the vehicle step of 5. The
    # core's transfer of 2 ticks plays no part.
    assert run(spec, WORKLOAD) == START + [
        "3 WAKE aaa", "3 QUEUE aaa B", "3 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa",
        "5 LOAD bbb 1", "5 WAIT bbb MOVE",
        "7 WAKE bbb", "7 QUEUE bbb B", "7 START bbb B1",
        "8 FINISH bbb B1", "8 DONE bbb",
        "END 8", "JOB aaa DONE 4 2 0", "JOB bbb DONE 8 2 1", "JOB ccc DONE 2 2 0", "MACHINE A1 2 2",
        "MACHINE B1 4 4", "VEHICLE 1 2",
    ]


def test_vehicle_queue_in_fifo_order_and_a_cancelled_waiter():
    spec = spec_of(stations=(3, 1), wake_first=False, features={
        "cancel": {"mode": "NOW"}, "transport": {"vehicles": 1, "ticks": 2, "back": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        RELEASE at=0 name=bbb prio=5 route=A2,B1
        RELEASE at=0 name=ccc prio=9 route=A2,B1
        CANCEL at=3 name=bbb
    """)
    # 2: bbb and then ccc join the vehicle queue. 3: the commands step comes first; bbb, the first waiter, is
    # cancelled and leaves the vehicle queue, so ccc takes vehicle 1 in the vehicle step after the wakeups step.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1", "0 START bbb A2", "0 START ccc A3",
        "1 FINISH aaa A1", "1 LOAD aaa 1", "1 WAIT aaa MOVE",
        "2 FINISH bbb A2", "2 WAIT bbb VEHICLE", "2 FINISH ccc A3", "2 WAIT ccc VEHICLE",
        "3 CANCELLED bbb", "3 WAKE aaa", "3 QUEUE aaa B", "3 LOAD ccc 1", "3 WAIT ccc MOVE", "3 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa",
        "5 WAKE ccc", "5 QUEUE ccc B", "5 START ccc B1",
        "6 FINISH ccc B1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 4 2 0", "JOB bbb CANCELLED 3 2 0", "JOB ccc DONE 6 3 0", "MACHINE A1 1 1",
        "MACHINE A2 2 1", "MACHINE A3 2 1", "MACHINE B1 2 2", "VEHICLE 1 2",
    ]


def test_job_that_waits_for_a_vehicle_counts_toward_its_station():
    spec = spec_of(stations=(3, 1), features={"buffers": {"caps": [3, 2], "order": "FIFO"},
                                              "transport": {"vehicles": 1, "ticks": 1, "back": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        RELEASE at=0 name=bbb prio=5 route=A1,B1
        RELEASE at=0 name=ccc prio=5 route=A1,B1
    """)
    # 1: aaa rides to B and bbb waits for the vehicle: both count toward B (capacity 2), so ccc is blocked on A3.
    # 3: B has room again; ccc is unblocked, leaves A3 and takes the vehicle that bbb freed at 3.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1", "0 START bbb A2", "0 START ccc A3",
        "1 FINISH aaa A1", "1 LOAD aaa 1", "1 WAIT aaa MOVE", "1 FINISH bbb A2", "1 WAIT bbb VEHICLE",
        "1 FINISH ccc A3", "1 BLOCKED ccc B",
        "2 WAKE aaa", "2 QUEUE aaa B", "2 LOAD bbb 1", "2 WAIT bbb MOVE", "2 START aaa B1",
        "3 FINISH aaa B1", "3 DONE aaa", "3 WAKE bbb", "3 QUEUE bbb B", "3 UNBLOCKED ccc", "3 LOAD ccc 1",
        "3 WAIT ccc MOVE", "3 START bbb B1",
        "4 FINISH bbb B1", "4 DONE bbb", "4 WAKE ccc", "4 QUEUE ccc B", "4 START ccc B1",
        "5 FINISH ccc B1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 3 2 0 0", "JOB bbb DONE 4 2 0 0", "JOB ccc DONE 5 2 0 2", "MACHINE A1 1 1",
        "MACHINE A2 1 1", "MACHINE A3 1 1", "MACHINE B1 3 3", "BUFFER A 0 0", "BUFFER B 1 0", "VEHICLE 1 3",
    ]


def test_transport_smoke_and_witnesses():
    smoke(["transport"], n_specs=8, n_workloads=10)
    smoke(["transport", "fixtures", "cancel", "setups", "buffers", "alternates"], n_specs=8, n_workloads=10, seed=2)
    found = witnessed_changes("transport", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A vehicle", 0) + found.get("A vehicle is", 0) >= 5, found
