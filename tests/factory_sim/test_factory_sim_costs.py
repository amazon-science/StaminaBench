"""Costs on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

THREE = """
    RELEASE at=0 name=aaa prio=5 route=A2,B1
    RELEASE at=0 name=bbb prio=5 route=A1,W1,B1
    RELEASE at=0 name=ccc prio=5 route=A1
"""
THREE_EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
    "0 START aaa A1", "0 START bbb A2",
    "1 FINISH bbb A2", "1 WAIT bbb CURE", "1 START ccc A2",
    "2 FINISH aaa A1", "2 QUEUE aaa B", "2 FINISH ccc A2", "2 DONE ccc", "2 WAKE bbb", "2 QUEUE bbb B",
    "2 START aaa B1",
    "3 FINISH aaa B1", "3 DONE aaa", "3 START bbb B1",
    "4 FINISH bbb B1", "4 DONE bbb",
    "END 4",
]


def costs_spec(charge, scope, rates=(3, 1, 2), wait=2, stations=(2, 1), **features):
    return spec_of(stations=stations, features={**features, "costs": {"rates": list(rates), "wait": wait,
                                                                      "charge": charge, "scope": scope}})


def test_machine_rates_and_queue_waiting():
    # Machines of number 1 charge 3 and of number 2 charge 1. aaa: A1 in ticks 0 and 1, B1 in tick 2: 9. bbb: A2 in
    # tick 0 (1), B1 in tick 3 (3), queued at B in tick 2 (2): 6; its cure in tick 1 costs nothing. ccc: queued in
    # tick 0 (2), A2 in tick 1 (1): 3. Machine costs 9 + 4 + 1 = 14, waiting costs 0 + 2 + 2 = 4.
    out = run(costs_spec("PROCESSED", "QUEUE"), THREE)
    assert out == THREE_EVENTS + [
        "JOB aaa DONE 3 3 0 9", "JOB bbb DONE 4 2 1 6", "JOB ccc DONE 2 1 1 3", "MACHINE A1 2 1", "MACHINE A2 2 2",
        "MACHINE B1 2 2", "COSTS 18 14 4",
    ]


def test_waiting_cost_in_every_state():
    # With the scope ALL, bbb also pays 2 for its cure in tick 1.
    out = run(costs_spec("PROCESSED", "ALL"), THREE)
    assert out[-4:] == ["MACHINE A1 2 1", "MACHINE A2 2 2", "MACHINE B1 2 2", "COSTS 20 14 6"]
    assert out[-7:-4] == ["JOB aaa DONE 3 3 0 9", "JOB bbb DONE 4 2 1 8", "JOB ccc DONE 2 1 1 3"]


SETUP = """
    RELEASE at=0 name=aaa prio=5 route=A1
    RELEASE at=0 name=bbb prio=5 route=A1
"""
# A1 has no family and needs a setup (first True): aaa is on A1 from 0, set up in run steps 0 and 1 and processed
# in 2; bbb, of the same family, starts at 3 without a setup.
SETUP_EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 SETUP A1 1",
    "3 FINISH aaa A1", "3 DONE aaa", "3 START bbb A1",
    "4 FINISH bbb A1", "4 DONE bbb",
    "END 4",
]


def test_setup_ticks_wait_when_only_processing_is_charged():
    # A1 charges 2. aaa: 2 setup run steps in which A1 does not charge it, so it pays the waiting cost 1 for each,
    # and 2 for tick 2: 4. bbb: queued in ticks 0 to 2 (3), A1 in tick 3 (2): 5.
    spec = costs_spec("PROCESSED", "ALL", rates=(2, 1, 1), wait=1, stations=(1,),
                      setups={"ticks": 2, "first": True})
    assert run(spec, SETUP) == SETUP_EVENTS + [
        "JOB aaa DONE 3 1 0 4", "JOB bbb DONE 4 1 3 5", "MACHINE A1 2 2", "SETUPS A1 1 1", "COSTS 9 4 5"]


def test_setup_ticks_charged_when_held_is_charged():
    # A1 charges aaa for its two setup run steps too: 6.
    spec = costs_spec("HELD", "ALL", rates=(2, 1, 1), wait=1, stations=(1,), setups={"ticks": 2, "first": True})
    assert run(spec, SETUP) == SETUP_EVENTS + [
        "JOB aaa DONE 3 1 0 6", "JOB bbb DONE 4 1 3 5", "MACHINE A1 2 2", "SETUPS A1 1 1", "COSTS 11 8 3"]


def test_costs_smoke_and_witnesses():
    smoke(["costs", "setups", "speeds", "buffers", "split"], n_specs=8, n_workloads=10)
    found = witnessed_changes("costs", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("A job", 0) >= 4, found  # the scope
    assert found.get("The waiting cost of a job", 0) >= 4, found
