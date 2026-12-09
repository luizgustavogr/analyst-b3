"""app/network/graph.py, app/market/macro.py and app/network/query.py: pure functions."""

import math
from datetime import date
from decimal import Decimal

import networkx as nx
import numpy as np
import pytest

from app.market.macro import (
    BRENT,
    IRON_ORE,
    USDBRL,
    parse_brent,
    parse_ore,
    parse_ptax,
    ptax_params,
)
from app.network.graph import (
    MIN_OVERLAP,
    build_network,
    correlation_matrix,
    mantegna_distance,
    radial_layout,
    tree_path,
)
from app.network.query import resolve


def two_blocks(n: int = 252, seed: int = 1) -> tuple[list[str], np.ndarray]:
    """Six assets: A1-A3 follow factor A, B1-B3 follow factor B, independent of A."""
    rng = np.random.default_rng(seed)
    a, b = rng.normal(0, 0.01, n), rng.normal(0, 0.01, n)
    columns = [a + rng.normal(0, 0.004, n) for _ in range(3)]
    columns += [b + rng.normal(0, 0.004, n) for _ in range(3)]
    return ["A1", "A2", "A3", "B1", "B2", "B3"], np.column_stack(columns)


def test_mantegna_distance():
    assert mantegna_distance(1.0) == 0
    assert mantegna_distance(0.0) == pytest.approx(math.sqrt(2))
    assert mantegna_distance(-1.0) == pytest.approx(2)


def test_correlation_uses_common_sessions_and_needs_enough_of_them():
    codes, returns = two_blocks()
    returns[:30, 0] = np.nan  # A1 misses 30 sessions: still enough
    returns[: len(returns) - MIN_OVERLAP + 1, 5] = np.nan  # B3 misses too many
    rho = correlation_matrix(returns)
    assert rho[0, 1] > 0.8
    assert math.isnan(rho[0, 5]) and math.isnan(rho[5, 3])
    assert rho[1, 1] == 1.0


def test_two_blocks_become_two_communities_joined_by_one_tree_link():
    codes, returns = two_blocks()
    net = build_network(codes, returns)

    assert len(net.edges) == len(codes) - 1  # a tree
    community = {n.code: n.community for n in net.nodes}
    assert community["A1"] == community["A2"] == community["A3"] != 0
    assert community["B1"] == community["B2"] == community["B3"] != 0
    assert community["A1"] != community["B1"]
    across = [e for e in net.edges if e.a[0] != e.b[0]]
    assert len(across) == 1 and abs(across[0].rho) < 0.3
    assert net.modularity > 0.3
    # The bridge's ends carry every path between the blocks.
    bridge = {across[0].a, across[0].b}
    top = max(net.nodes, key=lambda n: n.betweenness)
    assert top.code in bridge
    for n in net.nodes:
        assert 0 <= n.x <= 1 and 0 <= n.y <= 1


def test_layout_is_the_same_on_every_call():
    codes, returns = two_blocks()
    first = build_network(codes, returns)
    again = build_network(codes, returns)
    assert [(n.x, n.y) for n in first.nodes] == [(n.x, n.y) for n in again.nodes]


def test_tree_path_crosses_the_bridge_between_blocks():
    codes, returns = two_blocks()
    net = build_network(codes, returns)
    bridge = next(e for e in net.edges if e.a[0] != e.b[0])

    hops = tree_path(net, "A1", "B3")

    assert hops[0].a == "A1" and hops[-1].b == "B3"
    assert all(x.b == y.a for x, y in zip(hops, hops[1:], strict=False))  # a walk
    assert {bridge.a, bridge.b} <= {h.a for h in hops} | {h.b for h in hops}
    assert tree_path(net, "A1", "A1") == []
    assert tree_path(net, "A1", "NOPE") == []


def test_radial_layout_puts_the_center_in_the_middle_and_rings_by_hops():
    # A star around H with a tail: H - A - A2.
    tree = nx.Graph([("H", "A"), ("H", "B"), ("H", "C"), ("A", "A2")])
    centrality = {"H": 1.0, "A": 0.5}
    pos = radial_layout(tree, centrality, {})
    assert pos["H"] == (0.0, 0.0)
    for code in ("A", "B", "C"):
        assert math.hypot(*pos[code]) == pytest.approx(1)
    assert math.hypot(*pos["A2"]) == pytest.approx(math.sqrt(2))


def test_radial_layout_places_every_node_of_a_forest():
    tree = nx.Graph([("H", "A"), ("H", "B")])
    tree.add_node("ALONE")
    pos = radial_layout(tree, {"H": 1.0}, {})
    assert set(pos) == {"H", "A", "B", "ALONE"}
    assert len(set(pos.values())) == 4


def test_an_opposite_asset_stays_out_of_every_community():
    codes, returns = two_blocks()
    hedge = -returns[:, 0]  # moves against A1
    net = build_network([*codes, "H"], np.column_stack([returns, hedge]))
    (h,) = [n for n in net.nodes if n.code == "H"]
    assert h.community == 0
    assert net.correlations["H"]["A1"] < -0.9


def test_parse_brent_skips_holidays():
    text = (
        "observation_date,DCOILBRENTEU\n"
        "2026-11-27,99.91\n2026-11-28,\n2026-11-30,.\n2026-12-01,98.28\n"
    )
    points = list(parse_brent(text))
    assert [(p.series, p.day, p.value) for p in points] == [
        (BRENT, date(2026, 11, 27), Decimal("99.91")),
        (BRENT, date(2026, 12, 1), Decimal("98.28")),
    ]


def test_parse_ptax():
    rows = [{"data": "07/12/2026", "valor": "5.6706"}, {"data": "x", "valor": "1"}]
    assert [(p.series, p.day, p.value) for p in parse_ptax(rows)] == [
        (USDBRL, date(2026, 12, 7), Decimal("5.6706"))
    ]
    assert ptax_params(date(2024, 1, 2), date(2026, 12, 8))["dataInicial"] == "02/01/2024"


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Brent", "BRENT"),
        ("petróleo", "BRENT"),
        ("Dólar", "USDBRL"),
        ("Ibovespa", "BOVA11"),
        ("Petrobras", "PETR4"),
        ("PETR3", "PETR4"),  # another class of a company in the network
        ("prio3", "PRIO3"),
        ("MGLU3", None),  # not in this network
    ],
)
def test_resolve(text, code):
    codes = {"PETR4", "PRIO3", "VALE3", "BOVA11", "BRENT", "USDBRL"}
    assert resolve(text, codes) == code


def test_parse_ore_takes_the_close_and_skips_bad_rows():
    rows = [
        {"d": "2026-12-07", "o": "651.5", "c": "649.000", "s": "650.500"},
        {"d": "2026-12-08", "c": "0"},
        {"d": "bad", "c": "1"},
        {"d": "2026-12-09"},
    ]
    assert [(p.series, p.day, p.value) for p in parse_ore(rows)] == [
        (IRON_ORE, date(2026, 12, 7), Decimal("649.000"))
    ]
