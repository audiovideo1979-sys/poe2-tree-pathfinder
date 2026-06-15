# PoE2 Passive Tree Pathfinder

A tiny, dependency-free tool for **Path of Exile 2** that answers one question fast:

> *"From where my character already is, what's the cheapest route to the nodes I want?"*

You give it your allocated passive nodes and a search term (e.g. `"Power Charge"`,
`"Critical"`, `"increased Armour"`), and it returns the matching notables/clusters
**sorted by how many new points they cost**, with the exact path to take.

It runs a multi-source breadth-first search over the passive tree graph from *all*
your allocated nodes at once, so distances are the true minimum number of new
points — not a route from a single start.

## Why

In-game and most planners show you the tree, but eyeballing "what's the closest
crit wheel I can reach?" across a 4,900-node graph is tedious. This turns it into
a one-line query.

## Requirements

- **Python 3.8+**
- **No dependencies** — pure standard library.

## Quick start

```bash
# Closest Power Charge nodes for the bundled example build:
python tree_path.py --search "Power Charge"

# Top 8 critical-hit-chance options:
python tree_path.py --search "increased Critical Hit Chance" --top 8

# Only notables/keystones that match:
python tree_path.py --search "Critical" --notables-only

# Path to one specific node id:
python tree_path.py --id 25520
```

### Using your own character

Paste your allocated node IDs (from a PoB2 export) with `--alloc`:

```bash
python tree_path.py --search "Power Charge" --alloc 23861,30141,18157,...
```

> **Where do the IDs come from?** Import your character into
> [Path of Building Community (PoE2)](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2),
> then read the allocated passive node IDs from the build's tree spec. They map
> 1:1 to the IDs this tool uses.

## Example output

```
$ python tree_path.py --search "Resonance"
Allocated IDs: 116/116 resolved to real nodes.

Search term: 'Resonance'  (1 shown, sorted by fewest points)

  1. Resonance (#25520) [Keystone]  ->  20 new point(s)
       stats: Gain Power Charges instead of Frenzy Charges; Gain Frenzy Charges
              instead of Endurance Charges; Gain Endurance Charges instead of Power Charges
       path:  Devoted Protector (#28950) -> Attribute (#10156) -> ... -> Resonance (#25520)
       (start node #28950 is already allocated)
```

The bundled default (`DEFAULT_ALLOC` in `tree_path.py`) is an example endgame
character — **"BitterOG"**, a Level 81 armour-stack crit Bear Druid (116 points).
Override it with `--alloc` for your own build.

## How it works

```
tree.lua (from PoB2)  --lua_to_json.py-->  poe2_tree.json  --tree_path.py-->  shortest paths
```

- `lua_to_json.py` — a small recursive-descent parser for the PoB2 tree's
  pure-data Lua table, dumped to JSON for fast loading.
- `tree_path.py` — builds an undirected graph from each node's `connections`,
  excludes ascendancy/proxy nodes, and runs multi-source BFS from your
  allocated set. Matches search terms against node names **and** stat lines.

## Refreshing the tree data

The bundled `data/poe2_tree.{lua,json}` is a snapshot. To update it for a new
patch, grab the latest `TreeData` lua from
[PathOfBuilding-PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2)
and regenerate:

```bash
python lua_to_json.py path/to/new/tree.lua data/poe2_tree.json
```

## Credits

Tree data and node IDs come from the
[Path of Building Community — PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2)
project. This tool just reads it. Path of Exile 2 is © Grinding Gear Games.

## License

MIT — see [LICENSE](LICENSE).
