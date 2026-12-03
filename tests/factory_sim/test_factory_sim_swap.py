"""The command SWAP on hand-checked workloads: two jobs of one queue trade places, and by the parameter also their
priorities; every other case fails; a held job that stays in its queue can be swapped."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def swap(prio, rule="FIFO", stations=(1,), extra=None):
    features = {"swap": {"prio": prio}}
    features.update(extra or {})
    return spec_of(stations=stations, rule=rule, preempt=False, features=features)


def test_places_traded_and_failures():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1
        RELEASE at=0 name=ddd prio=5 route=A1
        RELEASE at=0 name=fff prio=5 route=B2
        RELEASE at=0 name=ggg prio=5 route=B1
        SWAP at=1 a=bbb b=ddd
        SWAP at=1 a=aaa b=ccc
        SWAP at=1 a=ccc b=ccc
        SWAP at=1 a=ccc b=zzz
        SWAP at=1 a=ggg b=ccc
        SWAP at=4 a=aaa b=bbb
    """
    # At 0, aaa starts on A1 and fff on B1; the queue of A is bbb, ccc, ddd and that of B is ggg. At 1, bbb and ddd
    # trade places (queue bbb, ccc, ddd becomes ddd, ccc, bbb). The other swaps of tick 1 fail: aaa is BUSY, ccc is
    # named twice, zzz is no job, and ggg is in the queue of B, not of A. At 4, aaa has terminated: the swap fails.
    # FIFO then takes ddd, ccc, bbb, one tick each, from tick 3 on. The last JOB field counts the SWAPPED events.
    assert run(swap(False, stations=(1, 1)), workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 RELEASE fff", "0 QUEUE fff B", "0 RELEASE ggg", "0 QUEUE ggg B",
        "0 START aaa A1", "0 START fff B1",
        "1 SWAPPED bbb ddd", "1 SWAP_FAILED aaa ccc", "1 SWAP_FAILED ccc ccc", "1 SWAP_FAILED ccc zzz",
        "1 SWAP_FAILED ggg ccc",
        "2 FINISH fff B1", "2 DONE fff", "2 START ggg B1",
        "3 FINISH aaa A1", "3 DONE aaa", "3 FINISH ggg B1", "3 DONE ggg", "3 START ddd A1",
        "4 FINISH ddd A1", "4 DONE ddd", "4 SWAP_FAILED aaa bbb", "4 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc", "5 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 3 3 0 0", "JOB bbb DONE 6 1 5 1", "JOB ccc DONE 5 1 4 0", "JOB ddd DONE 4 1 3 1",
        "JOB fff DONE 2 2 0 0", "JOB ggg DONE 3 1 2 0", "MACHINE A1 6 4", "MACHINE B1 3 2",
    ]


def test_priorities_traded_by_the_parameter():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=1 name=bbb prio=3 route=A1
        RELEASE at=1 name=ccc prio=7 route=A3
        SWAP at=1 a=bbb b=ccc
    """
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
            "1 RELEASE bbb", "1 QUEUE bbb A", "1 RELEASE ccc", "1 QUEUE ccc A", "1 SWAPPED bbb ccc",
            "2 FINISH aaa A1", "2 DONE aaa"]
    # PRIORITY without preemption, a larger number more urgent. With the trade, bbb has 7 and ccc 3 at tick 2, so bbb
    # starts first (1 tick), then ccc (3 ticks).
    assert run(swap(True, rule="PRIORITY"), workload) == head + [
        "2 START bbb A1", "3 FINISH bbb A1", "3 DONE bbb", "3 START ccc A1", "6 FINISH ccc A1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 2 2 0 0", "JOB bbb DONE 3 1 1 1", "JOB ccc DONE 6 3 2 1", "MACHINE A1 6 3",
    ]
    # Without it, ccc keeps 7 and goes first, whatever the places in queue order.
    assert run(swap(False, rule="PRIORITY"), workload) == head + [
        "2 START ccc A1", "5 FINISH ccc A1", "5 DONE ccc", "5 START bbb A1", "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 2 2 0 0", "JOB bbb DONE 6 1 4 1", "JOB ccc DONE 5 3 1 1", "MACHINE A1 6 3",
    ]


def test_held_job_in_its_queue_is_swapped_and_stays_held():
    hold = {"hold": {"queued": "STAY", "busy": "FINISH", "free_to": "TAIL"}}
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1
        RELEASE at=0 name=ddd prio=5 route=A1
        HOLD at=1 name=ddd
        SWAP at=1 a=ddd b=bbb
        FREE at=3 name=ddd
    """
    # At 1, ddd is held and stays in its queue, then trades places with bbb: the queue is ddd, ccc, bbb. At 2 the rule
    # order leaves ddd out, so ccc starts. At 3 ddd is freed at its place, the head, and starts; bbb comes last.
    assert run(swap(False, extra=hold), workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1",
        "1 HELD ddd", "1 SWAPPED ddd bbb",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START ccc A1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 FREED ddd", "3 START ddd A1",
        "4 FINISH ddd A1", "4 DONE ddd", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 2 2 0 0", "JOB bbb DONE 5 1 4 1", "JOB ccc DONE 3 1 2 0", "JOB ddd DONE 4 1 3 1",
        "MACHINE A1 5 4",
    ]


def test_swap_smoke_and_witnesses():
    smoke(["swap"], n_specs=10, n_workloads=10)
    smoke(["swap", "hold", "expedite", "qtime", "lifo", "winq", "fixinherit", "split", "status", "snapshot"],
          n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("swap", n_specs=8)
    assert found.get("add", 0) >= 7, found
    # The trade of priorities shows only where a rule reads the urgency, such as PRIORITY.
    assert sum(v for k, v in found.items() if k != "add") >= 2, found
