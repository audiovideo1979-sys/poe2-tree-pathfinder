"""
Path of Exile 2 — Passive Tree Pathfinder
==========================================

Computes the optimal (shortest) allocation route from a character's currently
allocated passive nodes to target notables / clusters matching a search term.

Node IDs are sourced from the PathOfBuildingCommunity/PathOfBuilding-PoE2
TreeData (the same IDs a PoB2 export uses), so allocated IDs from a PoB2
export resolve directly.

Data pipeline:
    poe2_tree.lua  --(lua_to_json.py)-->  poe2_tree.json  --(this script)--> graph

Usage:
    python tree_path.py --search "Power Charge"
    python tree_path.py --search "increased Critical Hit Chance" --top 8
    python tree_path.py --search "Critical" --alloc 23861,30141,...   # override allocated set
    python tree_path.py --id 12345                                    # path to one specific node

By default it uses the allocated set baked in below (an example endgame
character — "BitterOG", a Lv81 armour-stack crit Bear Druid). Override with
--alloc to analyse your own build (paste the allocated node IDs from your PoB2
export).
"""

import argparse
import json
import os
from collections import deque

# Default tree data lives alongside this script in ./data/. Override with --json.
TREE_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "poe2_tree.json")

# Default allocated node IDs (PoB2 export). Override with --alloc.
# Example build: "BitterOG" — Level 81 armour-stack crit Bear Druid, 116 points.
DEFAULT_ALLOC = [
    23861, 30141, 18157, 32564, 36027, 37258, 28892, 16347, 21274, 38707,
    14654, 17260, 61490, 39207, 17584, 61525, 50084, 57703, 57608, 6529,
    22616, 38876, 63451, 2864, 7721, 27726, 8406, 59945, 31903, 18073,
    26725, 35535, 37276, 35921, 64312, 55925, 3723, 54818, 17045, 35762,
    32416, 38694, 27859, 4527, 5642, 33518, 22975, 63209, 8600, 16725,
    63579, 54886, 58295, 47263, 44406, 18448, 17468, 27439, 64807, 22188,
    37290, 20645, 37612, 59767, 46674, 63114, 61703, 18505, 37519, 58528,
    6222, 57190, 7716, 56978, 30704, 56933, 55190, 52373, 64299, 54512,
    45363, 48305, 54127, 27373, 52556, 55131, 41126, 54811, 11786, 13279,
    35426, 1170, 2491, 12430, 53405, 48631, 60068, 17655, 52298, 17092,
    35920, 28446, 9037, 19873, 5710, 19011, 51561, 28950, 45090, 64443,
    28304, 29447, 64284, 15182, 6898, 10484,
]


def load_tree(path=TREE_JSON):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def lua_seq(value):
    """Normalize a Lua sequence to a Python list.

    The Lua->JSON parser renders `{[1]=a,[2]=b}` as a dict {"1":a,"2":b} and
    bare-value arrays as real lists. This coerces either form into a list of
    values (ordered by integer key for the dict form).
    """
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        items = []
        for k, v in value.items():
            try:
                ik = int(k)
            except (TypeError, ValueError):
                continue
            items.append((ik, v))
        items.sort(key=lambda kv: kv[0])
        return [v for _, v in items]
    return [value]


def is_pathable(node):
    """A node usable for normal tree pathing.

    Exclude ascendancy nodes and class-start/proxy nodes that aren't real
    allocatable passives, so BFS doesn't route through them.
    """
    if node is None:
        return False
    if node.get("ascendancyName"):
        return False
    if node.get("classStartIndex") is not None:
        # class start node — passable as a connector but not a real point;
        # treat as pathable so the graph stays connected.
        return True
    if node.get("isProxy"):
        return False
    return True


def build_graph(tree):
    """Build an undirected adjacency graph from node `connections`.

    Returns (adj, nodes) where adj is {node_id: set(neighbor_ids)} and nodes is
    the raw id->node dict (keys are ints).
    """
    raw = tree["nodes"]
    nodes = {}
    for k, v in raw.items():
        try:
            nid = int(k)
        except (TypeError, ValueError):
            continue
        nodes[nid] = v

    adj = {nid: set() for nid in nodes}
    for nid, node in nodes.items():
        if not is_pathable(node):
            continue
        for conn in lua_seq(node.get("connections")):
            if not isinstance(conn, dict):
                continue
            tgt = conn.get("id")
            if tgt is None:
                continue
            if tgt not in nodes:
                continue
            if not is_pathable(nodes[tgt]):
                continue
            # undirected — add both directions
            adj[nid].add(tgt)
            adj[tgt].add(nid)
    return adj, nodes


def multi_source_bfs(adj, nodes, sources):
    """BFS from ALL allocated nodes simultaneously (the tree is connected, so
    every allocated node is a valid frontier).

    Returns:
        dist[node_id]  = number of NEW points required to reach node_id
                         (0 for already-allocated nodes)
        parent[node_id] = predecessor on the shortest path (None for sources)
    """
    dist = {}
    parent = {}
    q = deque()
    for s in sources:
        if s in adj:
            dist[s] = 0
            parent[s] = None
            q.append(s)
    while q:
        cur = q.popleft()
        for nxt in adj[cur]:
            if nxt not in dist:
                dist[nxt] = dist[cur] + 1
                parent[nxt] = cur
                q.append(nxt)
    return dist, parent


def reconstruct_path(parent, target):
    """List of node ids from a source frontier to target (inclusive)."""
    path = []
    cur = target
    while cur is not None:
        path.append(cur)
        cur = parent.get(cur)
    path.reverse()
    return path


def node_label(nodes, nid):
    n = nodes.get(nid, {})
    name = n.get("name", f"<{nid}>")
    tags = []
    if n.get("isKeystone"):
        tags.append("Keystone")
    elif n.get("isNotable"):
        tags.append("Notable")
    suffix = f" [{'/'.join(tags)}]" if tags else ""
    return f"{name} (#{nid}){suffix}"


def matches(node, term):
    """Case-insensitive match of term against node name and stat lines."""
    t = term.lower()
    if t in (node.get("name") or "").lower():
        return True
    for stat in lua_seq(node.get("stats")):
        if isinstance(stat, str) and t in stat.lower():
            return True
    return False


def search(tree, alloc_ids, term, top=10, notables_only=False):
    adj, nodes = build_graph(tree)

    resolved = [i for i in alloc_ids if i in nodes]
    missing = [i for i in alloc_ids if i not in nodes]

    dist, parent = multi_source_bfs(adj, nodes, resolved)

    results = []
    for nid, node in nodes.items():
        if not is_pathable(node):
            continue
        if nid in resolved:
            continue  # already allocated
        if notables_only and not (node.get("isNotable") or node.get("isKeystone")):
            continue
        if not matches(node, term):
            continue
        d = dist.get(nid)
        if d is None:
            continue  # unreachable from allocated frontier
        results.append((d, nid, node))

    results.sort(key=lambda r: (r[0], r[1]))
    return results[:top], resolved, missing, parent, nodes


def format_result(rank, d, nid, node, parent, nodes):
    lines = []
    lines.append(f"  {rank}. {node_label(nodes, nid)}  ->  {d} new point(s)")
    stats = [s for s in lua_seq(node.get("stats")) if isinstance(s, str)]
    if stats:
        lines.append(f"       stats: {'; '.join(stats)}")
    path = reconstruct_path(parent, nid)
    # path[0] is an already-allocated source; the rest are NEW nodes to take
    if len(path) > 1:
        steps = " -> ".join(node_label(nodes, p) for p in path)
        lines.append(f"       path:  {steps}")
        lines.append(f"       (start node #{path[0]} is already allocated)")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="PoE2 passive tree pathfinder")
    ap.add_argument("--search", help="search term, e.g. 'Power Charge'")
    ap.add_argument("--id", type=int, help="path to a single specific node id")
    ap.add_argument("--alloc", help="comma-separated allocated node ids (overrides default)")
    ap.add_argument("--top", type=int, default=10, help="number of results to show")
    ap.add_argument("--notables-only", action="store_true",
                    help="restrict matches to notables/keystones")
    ap.add_argument("--json", default=TREE_JSON, help="path to poe2_tree.json")
    args = ap.parse_args()

    if not os.path.exists(args.json):
        raise SystemExit(f"Tree JSON not found: {args.json}\n"
                         f"Run lua_to_json.py first to generate it.")
    tree = load_tree(args.json)

    if args.alloc:
        alloc_ids = [int(x) for x in args.alloc.split(",") if x.strip()]
    else:
        alloc_ids = DEFAULT_ALLOC

    adj, nodes = build_graph(tree)
    resolved = [i for i in alloc_ids if i in nodes]
    missing = [i for i in alloc_ids if i not in nodes]
    print(f"Allocated IDs: {len(resolved)}/{len(alloc_ids)} resolved to real nodes.")
    if missing:
        print(f"  Unresolved IDs: {missing}")

    if args.id is not None:
        dist, parent = multi_source_bfs(adj, nodes, resolved)
        if args.id not in nodes:
            raise SystemExit(f"Node id {args.id} not found in tree.")
        d = dist.get(args.id)
        if d is None:
            print(f"Node {node_label(nodes, args.id)} is unreachable from allocated set.")
            return
        print(f"\nTarget: {node_label(nodes, args.id)}")
        print(format_result(1, d, args.id, nodes[args.id], parent, nodes))
        return

    if not args.search:
        ap.error("provide --search TERM or --id NODE_ID")

    results, resolved, missing, parent, nodes = search(
        tree, alloc_ids, args.search, top=args.top,
        notables_only=args.notables_only,
    )
    print(f"\nSearch term: {args.search!r}  ({len(results)} shown, sorted by fewest points)\n")
    if not results:
        print("  No matching reachable nodes found.")
        return
    for rank, (d, nid, node) in enumerate(results, start=1):
        print(format_result(rank, d, nid, node, parent, nodes))
        print()


if __name__ == "__main__":
    main()
