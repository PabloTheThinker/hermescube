"""Missing coverage for 0.51.1 prefetch_top_k + doctor hot_path dense UX."""

from __future__ import annotations

import time
from pathlib import Path

from hermescube.cli import main
from hermescube.cube import CubeFile
from hermescube.framework.void import CubeVoid
from hermescube.har import HARQueryEngine
from hermescube.provider import DEFAULT_PREFETCH_TOP_K, CubeMemoryProvider


def test_default_prefetch_top_k_is_lean():
    assert DEFAULT_PREFETCH_TOP_K == 4


def test_format_prefetch_honors_top_k(tmp_path: Path):
    from hermescube.framework.paths import resolve_cube_paths

    paths = resolve_cube_paths(tmp_path)
    paths.ensure()
    cube = CubeFile.create(str(paths.cube))
    for i in range(8):
        cube.append("belief", f"User prefers topic-{i} setting", data={"durable": True})
    eng = HARQueryEngine(cube)
    eng.evolve()
    void = CubeVoid(cube, eng, paths)
    hits = void.recall("user prefers topic", top_k=8)
    assert len(hits) >= 3
    body2 = void.format_prefetch(hits, top_k=2)
    body6 = void.format_prefetch(hits, top_k=6)
    assert body2
    assert body6
    # Fewer hits → shorter or equal packet
    assert body2.count("\n") <= body6.count("\n")
    cube.close()


def test_provider_reads_prefetch_top_k_from_config(tmp_path: Path):
    home = tmp_path / "hh"
    home.mkdir()
    (home / "config.yaml").write_text(
        "memory:\n  provider: hermescube\n"
        "plugins:\n  hermescube:\n"
        "    prefetch_top_k: 2\n"
        "    char_limit: 800\n",
        encoding="utf-8",
    )
    mem = home / "memories"
    mem.mkdir()
    p = CubeMemoryProvider()
    p.initialize(session_id="s1", hermes_home=str(home))
    assert p._prefetch_top_k == 2
    for i in range(6):
        p.sync_turn(f"User likes flavor-{i}", f"Noted flavor-{i}.")
    p._sync_queue.flush()
    time.sleep(0.05)
    p._engine.evolve()
    # Force cold path (no cache) with unique query
    out = p.prefetch("what flavor does the user like?")
    p.shutdown()
    assert out  # non-empty recall
    # With top_k=2 the body should stay short relative to a fat dump
    assert out.count("\n") < 30


def test_doctor_shows_hot_path_and_density(tmp_path: Path, capsys):
    home = tmp_path / "hh"
    mem = home / "memories"
    mem.mkdir(parents=True)
    cube = CubeFile.create(str(mem / "memory.cube"))
    cube.append("belief", "Prefers dark mode", data={"durable": True})
    for i in range(6):
        cube.append(
            "belief",
            f"Service uses redis and postgres cluster node {i}",
            data={"durable": True},
        )
    cube.close()
    (home / "config.yaml").write_text(
        "memory:\n  provider: hermescube\n"
        "plugins:\n  hermescube:\n"
        "    memory_policy: auto-safe\n"
        "    prefetch_top_k: 3\n"
        "    prefetch_enabled: true\n"
        "    lean: true\n"
        "    char_limit: 800\n"
        "    sync_turn_interval: 15\n",
        encoding="utf-8",
    )
    plugin = home / "plugins" / "hermescube"
    plugin.mkdir(parents=True)
    (plugin / "__init__.py").write_text("# stub\n", encoding="utf-8")
    (plugin / "plugin.yaml").write_text(
        'name: hermescube\nversion: "0.51.2"\n',
        encoding="utf-8",
    )

    rc = main(["doctor", "--hermes-home", str(home)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "HermesCube doctor" in out
    assert "hot_path:" in out
    assert "top_k=3" in out
    assert "lean=True" in out or "lean=true" in out
    assert "density:" in out


def test_density_recommendation_mentions_lean_when_vectors_dominate(tmp_path: Path):
    cube = CubeFile.create(str(tmp_path / "memory.cube"))
    # Short text + high dim vectors → vectors dominate
    for i in range(20):
        cube.append("belief", f"x{i}", data={"durable": True})
    dens = cube.density_stats()
    cube.close()
    assert dens["entries"] == 20
    # With dim=256 float64, vec bytes dwarf tiny text
    if dens.get("vector_share_pct", 0) > dens.get("text_plus_data_share_pct", 0):
        assert "lean" in str(dens.get("recommendation", "")).lower()
