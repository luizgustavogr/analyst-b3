"""The market as a graph: correlations, minimum spanning tree, communities, centrality.

- Correlation: Pearson on daily log returns, pair by pair over the sessions both
  assets have (Brent follows the U.S. calendar). Fewer than MIN_OVERLAP common
  sessions: no correlation for the pair.
- Distance: Mantegna's d = sqrt(2 (1 - rho)), 0 for perfectly correlated assets
  and 2 for perfectly opposite ones; it is a true metric, so a tree can be built.
- Minimum spanning tree (Kruskal): the n - 1 links that connect every asset with
  the smallest total distance. Each asset hangs on the one it moves most with.
- Communities: Louvain on the graph of positive correlations (weight = rho), so
  groups come from every pair, not only from the tree's links.
- Centrality: degree and betweenness on the tree. A hub is what most paths pass
  through: the asset the rest of the market moves around.
- Contagion path: Dijkstra on the tree (distance as weight). In a tree the path
  is unique; on the complete graph a metric distance always picks the direct
  link, so the tree is where a path says something: the chain of strongest
  links between two assets.
- Layout: radial, from the most central asset outward. Each branch gets an angle
  in proportion to its leaves and each hop moves one ring out, so the tree is
  drawn without crossings and the same data always gives the same drawing.

Pure functions (numpy + networkx, no database): app/network/service.py loads the data.
"""

import math
from dataclasses import dataclass

import networkx as nx
import numpy as np

MIN_OVERLAP = 200  # common sessions for a pair's correlation (of ~252)
COMMUNITY_SEED = 42


@dataclass(frozen=True)
class Node:
    code: str
    community: int  # 1 = largest; 0 = alone in its community
    degree: int  # links in the tree
    betweenness: float  # share of shortest tree paths through it (0 to 1)
    x: float  # layout position, 0 to 1
    y: float


@dataclass(frozen=True)
class Edge:
    a: str
    b: str
    rho: float
    distance: float


@dataclass(frozen=True)
class Network:
    nodes: list[Node]
    edges: list[Edge]  # the tree's links
    correlations: dict[str, dict[str, float]]  # code -> code -> rho (pairs with enough data)
    modularity: float


def correlation_matrix(returns: np.ndarray) -> np.ndarray:
    """Pairwise Pearson of the columns of `returns` (sessions x assets, NaN = no data).

    Each pair uses only the sessions where both have a value; NaN when they share
    fewer than MIN_OVERLAP sessions.
    """
    n = returns.shape[1]
    present = ~np.isnan(returns)
    rho = np.full((n, n), np.nan)
    for i in range(n):
        rho[i, i] = 1.0
        for j in range(i + 1, n):
            both = present[:, i] & present[:, j]
            if both.sum() < MIN_OVERLAP:
                continue
            a, b = returns[both, i], returns[both, j]
            if a.std() == 0 or b.std() == 0:
                continue
            rho[i, j] = rho[j, i] = float(np.corrcoef(a, b)[0, 1])
    return rho


def mantegna_distance(rho: float) -> float:
    return math.sqrt(max(0.0, 2 * (1 - rho)))


def radial_layout(
    tree: nx.Graph, centrality: dict[str, float], community: dict[str, int]
) -> dict[str, tuple[float, float]]:
    """Positions for the tree drawn from its most central node outward.

    Rings grow with the square root of the hop count: the first ring, where a hub's
    many neighbors sit, gets more room than a linear scale would give it. Siblings
    are ordered by community, so groups sit side by side. A forest (an asset with
    no correlation to any other) hangs each component from one invisible center.
    """
    components = sorted(nx.connected_components(tree), key=lambda c: (-len(c), min(c)))
    centers = [max(sorted(c), key=lambda n: centrality.get(n, 0.0)) for c in components]
    graph = tree.copy()
    root = centers[0] if len(centers) == 1 else ""
    if root == "":
        graph.add_edges_from((root, center) for center in centers)

    depth = {root: 0}
    order = [root]
    children: dict[str, list[str]] = {}
    for node in order:  # breadth first; the list grows as it is read
        kids = sorted(
            (n for n in graph[node] if n not in depth), key=lambda n: (community.get(n, 0), n)
        )
        children[node] = kids
        for kid in kids:
            depth[kid] = depth[node] + 1
            order.append(kid)

    leaves: dict[str, int] = {}
    for node in reversed(order):
        leaves[node] = sum(leaves[k] for k in children[node]) or 1

    span = {root: (0.0, 2 * math.pi)}
    positions: dict[str, tuple[float, float]] = {}
    for node in order:
        low, high = span[node]
        angle = (low + high) / 2
        radius = math.sqrt(depth[node])
        positions[node] = (radius * math.cos(angle), radius * math.sin(angle))
        start = low
        for kid in children[node]:
            width = (high - low) * leaves[kid] / leaves[node]
            span[kid] = (start, start + width)
            start += width
    positions.pop("", None)
    return positions


def build_network(codes: list[str], returns: np.ndarray) -> Network:
    """The tree, communities and centrality of the assets in `codes` (columns of `returns`)."""
    rho = correlation_matrix(returns)
    n = len(codes)

    complete = nx.Graph()
    complete.add_nodes_from(codes)
    positive = nx.Graph()
    positive.add_nodes_from(codes)
    correlations: dict[str, dict[str, float]] = {c: {} for c in codes}
    for i in range(n):
        for j in range(i + 1, n):
            if math.isnan(rho[i, j]):
                continue
            r = float(rho[i, j])
            correlations[codes[i]][codes[j]] = correlations[codes[j]][codes[i]] = r
            complete.add_edge(codes[i], codes[j], distance=mantegna_distance(r), rho=r)
            if r > 0:
                positive.add_edge(codes[i], codes[j], weight=r)

    tree = nx.minimum_spanning_tree(complete, weight="distance", algorithm="kruskal")

    groups = nx.community.louvain_communities(positive, weight="weight", seed=COMMUNITY_SEED)
    modularity = nx.community.modularity(positive, groups, weight="weight") if groups else 0.0
    # Largest first; ties by the first code, so numbering is stable.
    groups = sorted(groups, key=lambda g: (-len(g), min(g)))
    community = {
        code: (index + 1 if len(group) > 1 else 0)
        for index, group in enumerate(groups)
        for code in group
    }

    betweenness = nx.betweenness_centrality(tree, weight="distance", normalized=True)
    layout = radial_layout(tree, betweenness, community)
    xs = [p[0] for p in layout.values()]
    ys = [p[1] for p in layout.values()]

    def scale(value: float, low: float, high: float) -> float:
        return 0.5 if high == low else (value - low) / (high - low)

    nodes = [
        Node(
            code=c,
            community=community.get(c, 0),
            degree=tree.degree(c),
            betweenness=round(betweenness.get(c, 0.0), 4),
            x=round(scale(layout[c][0], min(xs), max(xs)), 4),
            y=round(scale(layout[c][1], min(ys), max(ys)), 4),
        )
        for c in codes
    ]
    edges = [
        Edge(a=a, b=b, rho=round(d["rho"], 4), distance=round(d["distance"], 4))
        for a, b, d in sorted(tree.edges(data=True), key=lambda e: e[2]["distance"])
    ]
    return Network(nodes=nodes, edges=edges, correlations=correlations, modularity=modularity)


def tree_path(network: Network, source: str, target: str) -> list[Edge]:
    """The links from source to target along the minimum spanning tree, in order.

    Each Edge is oriented along the walk (a -> b). Empty when source == target or
    when the two are in different components (an asset without correlations).
    """
    tree = nx.Graph()
    tree.add_nodes_from(n.code for n in network.nodes)
    for e in network.edges:
        tree.add_edge(e.a, e.b, distance=e.distance, rho=e.rho)
    try:
        codes = nx.dijkstra_path(tree, source, target, weight="distance")
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []
    return [
        Edge(a=a, b=b, rho=tree[a][b]["rho"], distance=tree[a][b]["distance"])
        for a, b in zip(codes, codes[1:], strict=False)
    ]
