"""The rule CYCLE on hand-checked workloads: the families in turn after every start (EACH) or the last family until
none of it is queued (EXHAUST), the order within a family by the parameter, a last family that changes in the middle
of a dispatch step, and a last family per station."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

SETUPS = {"ticks": 1, "first": False}


def cycle(mode, within, stations=(1,), ties="QUEUE"):
    return spec_of(stations=stations, rule="CYCLE", ties=ties,
                   features={"setups": SETUPS, "cycle": {"mode": mode, "within": within}})


FIVE = """
    RELEASE at=0 name=aaa prio=5 route=A1 fam=1
    RELEASE at=0 name=bbb prio=5 route=A1 fam=1
    RELEASE at=0 name=ccc prio=5 route=A1 fam=2
    RELEASE at=0 name=ddd prio=5 route=A1 fam=3
    RELEASE at=0 name=eee prio=5 route=A1 fam=2
"""
FIVE_HEAD = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
             "0 RELEASE ddd", "0 QUEUE ddd A", "0 RELEASE eee", "0 QUEUE eee A"]


def test_each_start_passes_the_turn_to_the_next_family():
    # A has no last family at 0: family 1 first, so aaa starts (no setup on a machine without a family). Then the
    # family after the last one comes first: 2 (ccc), 3 (ddd), 1 (bbb), 2 (eee). Each change of family costs a setup
    # run step, so every job after aaa takes 2 ticks.
    assert run(cycle("EACH", "QUEUE"), FIVE) == FIVE_HEAD + [
        "0 START aaa A1", "1 FINISH aaa A1", "1 DONE aaa", "1 START ccc A1", "1 SETUP A1 2",
        "3 FINISH ccc A1", "3 DONE ccc", "3 START ddd A1", "3 SETUP A1 3",
        "5 FINISH ddd A1", "5 DONE ddd", "5 START bbb A1", "5 SETUP A1 1",
        "7 FINISH bbb A1", "7 DONE bbb", "7 START eee A1", "7 SETUP A1 2",
        "9 FINISH eee A1", "9 DONE eee",
        "END 9", "JOB aaa DONE 1 1 0", "JOB bbb DONE 7 1 5", "JOB ccc DONE 3 1 1", "JOB ddd DONE 5 1 3",
        "JOB eee DONE 9 1 7", "MACHINE A1 5 5", "SETUPS A1 2 4",
    ]


def test_exhaust_serves_a_family_until_none_is_queued():
    # The last family comes first: after aaa, bbb (family 1, no setup), then family 2 (ccc, eee), then family 3.
    assert run(cycle("EXHAUST", "QUEUE"), FIVE) == FIVE_HEAD + [
        "0 START aaa A1", "1 FINISH aaa A1", "1 DONE aaa", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START ccc A1", "2 SETUP A1 2",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START eee A1",
        "5 FINISH eee A1", "5 DONE eee", "5 START ddd A1", "5 SETUP A1 3",
        "7 FINISH ddd A1", "7 DONE ddd",
        "END 7", "JOB aaa DONE 1 1 0", "JOB bbb DONE 2 1 1", "JOB ccc DONE 4 1 2", "JOB ddd DONE 7 1 5",
        "JOB eee DONE 5 1 4", "MACHINE A1 5 5", "SETUPS A1 3 2",
    ]


def test_the_last_family_changes_within_a_dispatch_step():
    workload = """
        RELEASE at=0 name=aaa prio=3 route=A2 fam=1
        RELEASE at=0 name=bbb prio=8 route=A2 fam=1
        RELEASE at=0 name=ccc prio=5 route=A2 fam=2
        RELEASE at=0 name=ddd prio=1 route=A2 fam=3
    """
    # At 0, family 1 comes first, the more urgent first: bbb starts on A1. The last family is now 1, so family 2
    # comes first for the second start: ccc on A2. At 2, after both end, family 3 comes first (ddd on A1, a setup
    # from family 1), then family 1 (aaa on A2, a setup from family 2).
    assert run(cycle("EACH", "PRIORITY", stations=(2,)), workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START bbb A1", "0 START ccc A2",
        "2 FINISH bbb A1", "2 DONE bbb", "2 FINISH ccc A2", "2 DONE ccc",
        "2 START ddd A1", "2 SETUP A1 3", "2 START aaa A2", "2 SETUP A2 1",
        "5 FINISH ddd A1", "5 DONE ddd", "5 FINISH aaa A2", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 2 2", "JOB bbb DONE 2 2 0", "JOB ccc DONE 2 2 0", "JOB ddd DONE 5 2 2",
        "MACHINE A1 4 2", "MACHINE A2 4 2", "SETUPS A1 3 1", "SETUPS A2 1 1",
    ]


def test_spt_within_a_family_and_a_last_family_per_station():
    workload = """
        RELEASE at=0 name=xxx prio=5 route=B1 fam=2
        RELEASE at=0 name=aaa prio=5 route=A3 fam=1
        RELEASE at=0 name=bbb prio=5 route=A2 fam=1
        RELEASE at=0 name=ccc prio=5 route=A1 fam=2
    """
    # The start of xxx (family 2) at B does not change the last family of A. A has none at 0: family 1 first, the
    # fewest ticks left first, so bbb (2) starts. With EXHAUST, family 1 stays first: aaa at 2, then ccc at 5.
    assert run(cycle("EXHAUST", "SPT", stations=(1, 1)), workload) == [
        "0 RELEASE xxx", "0 QUEUE xxx B", "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A",
        "0 RELEASE ccc", "0 QUEUE ccc A", "0 START bbb A1", "0 START xxx B1",
        "1 FINISH xxx B1", "1 DONE xxx",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa", "5 START ccc A1", "5 SETUP A1 2",
        "7 FINISH ccc A1", "7 DONE ccc",
        "END 7", "JOB xxx DONE 1 1 0", "JOB aaa DONE 5 3 2", "JOB bbb DONE 2 2 0", "JOB ccc DONE 7 1 5",
        "MACHINE A1 6 3", "MACHINE B1 1 1", "SETUPS A1 2 1", "SETUPS B1 2 0",
    ]


def test_cycle_smoke_and_witnesses():
    smoke(["cycle"], n_specs=10, n_workloads=10)
    smoke(["cycle", "setupaware", "split", "replace", "tooling", "hold", "alternates", "maintenance"], n_specs=6,
          n_workloads=10, seed=1)
    found = witnessed_changes("cycle", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert sum(v for k, v in found.items() if k != "add") >= 12, found
