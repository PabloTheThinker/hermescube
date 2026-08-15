# Lean rebuild — small live book, full cold archive

**Command:** `hermescube lean`  
**Module:** `hermescube.lean`  
**Pairs with:** [dense](CLI.md) export · [hygiene](FLOW.md) · [surface filter](FLOW.md)

## Problem

Long-lived cubes accumulate **superseded** pages, dogfood landmarks, and DOT debris.  
v1 stores **float64 vectors in-file**, so disk grows ~`entries × dim × 8` even when text is noise.  
Fat books stall `hygiene` (full L1 scan) and historically hurt provider prefetch latency.

## Solution

```text
hermescube dense export          # full text cold archive (no vectors)
hermescube lean                  # plan: scanned → keepers
hermescube lean --apply          # backup live · rebuild · swap
hermescube info && hermescube query "…"
```

| Artifact | Role |
|----------|------|
| `memory.cube` | **Live** doctrine-grade book (fast day path) |
| `memory.dense.jsonl.gz` | **Cold** full text (recover / ship / audit) |
| `memory.cube.pre-lean-*` | Safety backup of pre-apply live book |

## Keep rules (default)

Drop:

- `outcome=superseded`
- `is_noise_text` + hygiene/DOT/ENTITY/HANDOFF prefixes
- `PERSIST-PROOF` / `REAL-TEST` dogfood

Keep (with soft caps / desc dedupe):

- Always: resolve · belief · focus · evolution · epoch_transition  
- Cap: trait (800) · landmark (2500) · relationship (400)

## Not the same as hygiene

| | hygiene | lean |
|--|---------|------|
| Mutates | Appends supersede markers | Rebuilds new file |
| Size | Often **grows** | **Shrinks** live book |
| Speed on 80k | Slow (full L1) | Dense scan is linear text |
| Recall | Surface filter hides noise | Noise mostly gone from live |

Use **hygiene** for light ongoing cleanup. Use **lean** when the book is fat and recall/ops hurt.

## Safety

1. Prefer `hermescube checkpoint create` before first lean on a precious home.  
2. Dense export first (lean refuses without dense).  
3. `--apply` copies `memory.cube` → `memory.cube.pre-lean-<ts>`.  
4. Never run lean as a substitute for deleting HERMES_HOME.

## Recovery

```bash
cp -a $HERMES_HOME/memories/memory.cube.pre-lean-TIMESTAMP \
      $HERMES_HOME/memories/memory.cube
# restore cubelog twin if present
```

Or re-import from dense via future tooling / second lean from older dense.

## Metrics (field, Parallax 2026-08-12)

| | Before | After lean |
|--|--------|------------|
| Entries | ~85k | ~550 |
| Live cube | ~162 MB | ~130 KB |
| Dense archive | — | ~3.2 MB |
| Query | works | doctrine hits |

## Doctor

`hermescube doctor` surfaces hot-path knobs (`prefetch_top_k`, `lean`, …) and, when density says vectors dominate (or entries ≥ 5k), prints the lean next step:

```bash
hermescube dense export && hermescube lean && hermescube lean --apply
```

## Related

PURPOSE success metrics (hot path + chapters) · CLI.md · dense · surface filter
