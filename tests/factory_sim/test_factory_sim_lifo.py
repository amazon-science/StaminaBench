"""The rule LIFO on hand-checked workloads: the latest entry first, by the order of the QUEUE events or by their
ticks with the tie-break of the rules; a job that entered at the head ranks by its entry; a swap keeps the entries."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def lifo(by, ties="QUEUE", stations=(1,), extra=None):
    features = {"lifo": {"by": by}}
    features.update(extra or {})
    return spec_of(stations=stations, rule="LIFO", ties=ties, features=features)


THREE = """
    RELEASE at=0 name=aaa prio=5 route=A2
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=0 name=ccc prio=5 route=A1
    RELEASE at=1 name=ddd prio=5 route=A1
"""
THREE_HEAD = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A"]


def test_latest_entry_first_by_event_or_by_tick():
    # EVENT: at 0 the latest entry is ccc's, so ccc starts; at 1 ddd enters and starts; then bbb, then aaa.
    assert run(lifo("EVENT"), THREE) == THREE_HEAD + [
        "0 START ccc A1", "1 FINISH ccc A1", "1 DONE ccc", "1 RELEASE ddd", "1 QUEUE ddd A", "1 START ddd A1",
        "2 FINISH ddd A1", "2 DONE ddd", "2 START bbb A1", "3 FINISH bbb A1", "3 DONE bbb", "3 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 2 3", "JOB bbb DONE 3 1 2", "JOB ccc DONE 1 1 0", "JOB ddd DONE 2 1 0",
        "MACHINE A1 5 4",
    ]
    # TICK: the three entries of tick 0 rank equal and keep their queue order, so aaa starts; at 2 ddd, which entered
    # at tick 1, comes first; then bbb and ccc in queue order.
    assert run(lifo("TICK"), THREE) == THREE_HEAD + [
        "0 START aaa A1", "1 RELEASE ddd", "1 QUEUE ddd A", "2 FINISH aaa A1", "2 DONE aaa", "2 START ddd A1",
        "3 FINISH ddd A1", "3 DONE ddd", "3 START bbb A1", "4 FINISH bbb A1", "4 DONE bbb", "4 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 2 2 0", "JOB bbb DONE 4 1 3", "JOB ccc DONE 5 1 4", "JOB ddd DONE 3 1 1",
        "MACHINE A1 5 4",
    ]


def test_head_entry_ranks_by_its_entry():
    recall = {"recall": {"to": "HEAD", "rest": False}}
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A2
        RECALL at=1 machine=A1
        RELEASE at=1 name=ccc prio=5 route=A1
    """
    # At 0 bbb, the later entry, starts. At 1 it is recalled with 1 tick left and enters at the head: the queue is
    # bbb, aaa, then ccc enters at the tail. ccc has the latest entry and starts though bbb is at the head; at 2 bbb's
    # entry is later than aaa's, so bbb goes on before aaa.
    assert run(lifo("EVENT", extra=recall), workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START bbb A1",
        "1 RECALLED bbb A1", "1 QUEUE bbb A", "1 RELEASE ccc", "1 QUEUE ccc A", "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 3 3", "JOB bbb DONE 3 2 1", "JOB ccc DONE 2 1 0", "MACHINE A1 6 4",
    ]


def test_swap_keeps_the_entries():
    workload = """
        RELEASE at=0 name=xxx prio=5 route=A3
        RELEASE at=1 name=aaa prio=5 route=A1
        RELEASE at=1 name=bbb prio=5 route=A1
        RELEASE at=1 name=ccc prio=5 route=A1
        SWAP at=2 a=bbb b=aaa
    """
    head = ["0 RELEASE xxx", "0 QUEUE xxx A", "0 START xxx A1",
            "1 RELEASE aaa", "1 QUEUE aaa A", "1 RELEASE bbb", "1 QUEUE bbb A", "1 RELEASE ccc", "1 QUEUE ccc A",
            "2 SWAPPED bbb aaa", "3 FINISH xxx A1", "3 DONE xxx"]

    def tail(first, second, third):
        # first starts at 3, second at 4, third at 5; their queue times are 2, 3 and 4. The last field counts swaps.
        done = {first: (4, 2), second: (5, 3), third: (6, 4)}
        swaps = {"aaa": 1, "bbb": 1, "ccc": 0}
        return [f"3 START {first} A1", f"4 FINISH {first} A1", f"4 DONE {first}", f"4 START {second} A1",
                f"5 FINISH {second} A1", f"5 DONE {second}", f"5 START {third} A1", f"6 FINISH {third} A1",
                f"6 DONE {third}", "END 6", "JOB xxx DONE 3 3 0 0"] + [
            f"JOB {j} DONE {done[j][0]} 1 {done[j][1]} {swaps[j]}" for j in ("aaa", "bbb", "ccc")] + [
            "MACHINE A1 6 4"]
    swap = {"swap": {"prio": False}}
    # The swap makes the queue bbb, aaa, ccc. EVENT reads only the entries: ccc, bbb, aaa as without the swap.
    assert run(lifo("EVENT", extra=swap), workload) == head + tail("ccc", "bbb", "aaa")
    # TICK: the three entries of tick 1 rank equal; by queue order bbb, aaa, ccc, by creation order aaa, bbb, ccc.
    assert run(lifo("TICK", extra=swap), workload) == head + tail("bbb", "aaa", "ccc")
    assert run(lifo("TICK", ties="CREATION", extra=swap), workload) == head + tail("aaa", "bbb", "ccc")


def test_lifo_smoke_and_witnesses():
    smoke(["lifo"], n_specs=10, n_workloads=10)
    smoke(["lifo", "swap", "expedite", "qtime", "hold", "split", "recall", "hotlots", "starvation", "snapshot"],
          n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("lifo", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert sum(v for k, v in found.items() if k != "add") >= 4, found
