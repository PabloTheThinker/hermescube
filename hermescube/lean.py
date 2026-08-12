"""Lean rebuild — drop superseded/noise pages; keep doctrine-grade book.

Fat books (tens of thousands of superseded landmarks + float64 vectors) stall
prefetch and dominate disk. Operators export dense text first, then rebuild a
small live ``memory.cube`` for day-to-day recall.

Full text remains in ``memory.dense.jsonl.gz`` (cold archive).
"""
from __future__ import annotations

import gzip
import json
import os
import shutil
import time
from collections import Counter
from pathlib import Path
from typing import Any

from hermescube.cube import CubeFile
from hermescube.journey import is_noise_text

KEEP_TYPES_ALWAYS = frozenset(
    {"resolve", "belief", "focus", "evolution", "epoch_transition"}
)
VALID_TYPES = frozenset(
    {
        "landmark",
        "trait",
        "belief",
        "resolve",
        "relationship",
        "evolution",
        "focus",
        "epoch_transition",
    }
)
VALID_OUTCOMES = frozenset({"none", "success", "pending", "failure"})

# Soft caps after filter (dedupe by normalized description)
DEFAULT_MAX_TRAITS = 800
DEFAULT_MAX_LANDMARKS = 2500
DEFAULT_MAX_RELATIONSHIPS = 400


def _norm(s: str) -> str:
    return " ".join((s or "").lower().split())[:160]


def is_lean_noise_description(desc: str) -> bool:
    """Extra dogfood/test markers beyond journey.is_noise_text."""
    d = (desc or "").strip()
    if not d:
        return True
    if is_noise_text(d):
        return True
    low = d.lower()
    if low.startswith("[hygiene]") or low.startswith("[dot]") or low.startswith("[entity]"):
        return True
    if low.startswith("[handoff"):
        return True
    if "persist-proof" in low or "real-test" in low:
        return True
    return False


def should_keep_entry(
    obj: dict[str, Any],
    *,
    trait_seen: set[str],
    land_seen: set[str],
    rel_seen: set[str],
    max_traits: int = DEFAULT_MAX_TRAITS,
    max_landmarks: int = DEFAULT_MAX_LANDMARKS,
    max_relationships: int = DEFAULT_MAX_RELATIONSHIPS,
) -> bool:
    outcome = (obj.get("outcome") or "none").lower()
    if outcome == "superseded":
        return False
    desc = obj.get("description") or ""
    if is_lean_noise_description(desc):
        return False

    et = (obj.get("type") or obj.get("entry_type") or "landmark").lower()
    if et in KEEP_TYPES_ALWAYS:
        return True
    if et == "trait":
        key = _norm(desc)
        if not key or key in trait_seen or len(trait_seen) >= max_traits:
            return False
        trait_seen.add(key)
        return True
    if et == "landmark":
        key = _norm(desc)
        if not key or key in land_seen or len(land_seen) >= max_landmarks:
            return False
        land_seen.add(key)
        return True
    if et == "relationship":
        key = _norm(desc)
        if not key or key in rel_seen or len(rel_seen) >= max_relationships:
            return False
        rel_seen.add(key)
        return True
    return True


def load_keepers_from_dense(
    dense_path: str | Path,
    *,
    max_traits: int = DEFAULT_MAX_TRAITS,
    max_landmarks: int = DEFAULT_MAX_LANDMARKS,
    max_relationships: int = DEFAULT_MAX_RELATIONSHIPS,
) -> tuple[list[dict[str, Any]], dict[str, int], int]:
    """Return (keepers, type_counts, scanned)."""
    path = Path(dense_path)
    trait_seen: set[str] = set()
    land_seen: set[str] = set()
    rel_seen: set[str] = set()
    keep: list[dict[str, Any]] = []
    types: Counter[str] = Counter()
    scanned = 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            scanned += 1
            obj = json.loads(line)
            if should_keep_entry(
                obj,
                trait_seen=trait_seen,
                land_seen=land_seen,
                rel_seen=rel_seen,
                max_traits=max_traits,
                max_landmarks=max_landmarks,
                max_relationships=max_relationships,
            ):
                keep.append(obj)
                et = (obj.get("type") or obj.get("entry_type") or "?")
                types[str(et)] += 1
    keep.sort(key=lambda o: str(o.get("ts") or o.get("timestamp") or ""))
    return keep, dict(types), scanned


def rebuild_cube_from_keepers(
    keepers: list[dict[str, Any]],
    out_path: str | Path,
) -> dict[str, Any]:
    out = Path(out_path)
    if out.exists():
        out.unlink()
    log = Path(str(out) + ".cubelog")
    if log.exists():
        log.unlink()

    cube = CubeFile.create(str(out))
    written = 0
    errors = 0
    try:
        for obj in keepers:
            et = (obj.get("type") or obj.get("entry_type") or "landmark").lower()
            if et not in VALID_TYPES:
                et = "landmark"
            desc = (obj.get("description") or "").strip()
            if not desc:
                continue
            raw_data = obj.get("data")
            data: dict[str, Any] = dict(raw_data) if isinstance(raw_data, dict) else {}
            data["lean_rebuild"] = True
            data["src_id"] = obj.get("id")
            parents = obj.get("parents") or obj.get("causal_parents") or []
            if not isinstance(parents, list):
                parents = []
            outcome = str(obj.get("outcome") or "none")
            if outcome not in VALID_OUTCOMES:
                outcome = "none"
            try:
                cube.append(
                    entry_type=et,
                    description=desc[:2000],
                    data=data,
                    causal_parents=[str(p) for p in parents[:8]],
                    outcome=outcome,
                )
                written += 1
            except Exception:
                errors += 1
    finally:
        cube.close()

    return {
        "written": written,
        "errors": errors,
        "bytes": out.stat().st_size if out.is_file() else 0,
    }


def lean_rebuild(
    *,
    hermes_home: str | Path | None = None,
    dense_path: str | Path | None = None,
    dry_run: bool = True,
    max_traits: int = DEFAULT_MAX_TRAITS,
    max_landmarks: int = DEFAULT_MAX_LANDMARKS,
    max_relationships: int = DEFAULT_MAX_RELATIONSHIPS,
) -> dict[str, Any]:
    """Plan or apply a lean live cube from dense export."""
    home = Path(hermes_home or os.environ.get("HERMES_HOME") or (Path.home() / ".hermes"))
    mem = home / "memories"
    live = mem / "memory.cube"
    dense = Path(dense_path) if dense_path else (mem / "memory.dense.jsonl.gz")
    t0 = time.time()

    out: dict[str, Any] = {
        "ok": False,
        "hermes_home": str(home),
        "dry_run": dry_run,
        "dense": str(dense),
        "live": str(live),
    }

    if not dense.is_file():
        out["error"] = (
            "missing dense archive — run: hermescube dense export"
        )
        return out

    keepers, types, scanned = load_keepers_from_dense(
        dense,
        max_traits=max_traits,
        max_landmarks=max_landmarks,
        max_relationships=max_relationships,
    )
    out.update(
        {
            "scanned": scanned,
            "keepers": len(keepers),
            "types": types,
            "live_bytes_before": live.stat().st_size if live.is_file() else 0,
            "dense_bytes": dense.stat().st_size,
            "seconds_select": round(time.time() - t0, 2),
        }
    )

    if dry_run:
        out["ok"] = True
        out["action"] = "plan"
        return out

    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    bak = mem / f"memory.cube.pre-lean-{ts}"
    bak_log = mem / f"memory.cube.cubelog.pre-lean-{ts}"
    if live.is_file():
        shutil.copy2(live, bak)
        clog = mem / "memory.cube.cubelog"
        if clog.is_file():
            shutil.copy2(clog, bak_log)
        out["backup"] = str(bak)

    lean_path = mem / "memory.cube.lean-build"
    lean_log = mem / "memory.cube.lean-build.cubelog"
    stats = rebuild_cube_from_keepers(keepers, lean_path)
    out["rebuild"] = stats

    # Swap live book + its cubelog
    live_log = mem / "memory.cube.cubelog"
    if live.is_file():
        live.unlink()
    if live_log.is_file():
        live_log.unlink()
    shutil.move(str(lean_path), str(live))
    if lean_log.is_file():
        shutil.move(str(lean_log), str(live_log))
    # drop stale locks
    for lock in mem.glob("memory.cube*.lock"):
        try:
            if lock.name.endswith(".lock") and "pre-lean" not in lock.name:
                if lock.stat().st_size == 0:
                    lock.unlink(missing_ok=True)
        except Exception:
            pass

    with CubeFile.open(str(live)) as c:
        out["live_entries"] = int(c.entry_count or 0)
    out["live_bytes_after"] = live.stat().st_size if live.is_file() else 0
    out["ok"] = True
    out["action"] = "applied"
    out["seconds"] = round(time.time() - t0, 2)

    report = mem / "cube-lean-rebuild-report.json"
    try:
        report.write_text(json.dumps(out, indent=2, default=str) + "\n", encoding="utf-8")
        out["report"] = str(report)
    except Exception:
        pass
    return out
