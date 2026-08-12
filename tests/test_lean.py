"""Tests for hermescube.lean keep rules and rebuild."""
from __future__ import annotations

import gzip
import json
from pathlib import Path

from hermescube.lean import (
    is_lean_noise_description,
    load_keepers_from_dense,
    rebuild_cube_from_keepers,
    should_keep_entry,
)
from hermescube.cube import CubeFile


def test_noise_markers():
    assert is_lean_noise_description("[DOT] foo")
    assert is_lean_noise_description("PERSIST-PROOF-123-REAL")
    assert is_lean_noise_description("[HYGIENE] x")
    assert not is_lean_noise_description("HermesCube is the library under Hermes")


def test_should_keep_skips_superseded():
    trait_seen: set[str] = set()
    land_seen: set[str] = set()
    rel_seen: set[str] = set()
    assert not should_keep_entry(
        {"outcome": "superseded", "description": "old", "type": "belief"},
        trait_seen=trait_seen,
        land_seen=land_seen,
        rel_seen=rel_seen,
    )
    assert should_keep_entry(
        {"outcome": "success", "description": "User prefers short answers", "type": "belief"},
        trait_seen=trait_seen,
        land_seen=land_seen,
        rel_seen=rel_seen,
    )


def test_dense_load_and_rebuild(tmp_path: Path):
    dense = tmp_path / "memory.dense.jsonl.gz"
    rows = [
        {"id": "1", "type": "belief", "outcome": "success", "description": "Keep me doctrine", "data": {}},
        {"id": "2", "type": "landmark", "outcome": "superseded", "description": "Drop me", "data": {}},
        {"id": "3", "type": "landmark", "outcome": "none", "description": "[DOT] noise", "data": {}},
        {"id": "4", "type": "resolve", "outcome": "none", "description": "Shipped lean command", "data": {}},
        {"id": "5", "type": "trait", "outcome": "none", "description": "directness high", "data": {}},
    ]
    with gzip.open(dense, "wt", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")

    keepers, types, scanned = load_keepers_from_dense(dense)
    assert scanned == 5
    assert len(keepers) == 3
    assert types.get("belief") == 1
    assert types.get("resolve") == 1
    assert types.get("trait") == 1

    out = tmp_path / "lean.cube"
    stats = rebuild_cube_from_keepers(keepers, out)
    assert stats["written"] == 3
    assert stats["errors"] == 0
    assert out.is_file()
    with CubeFile.open(str(out)) as c:
        assert int(c.entry_count or 0) >= 3
        ents = list(c.read_l1() or [])
        descs = " ".join(e.description or "" for e in ents)
        assert "Keep me doctrine" in descs
        assert "Drop me" not in descs
