"""safe_load_yaml works with and without PyYAML (no-numpy matrix)."""

from __future__ import annotations

from pathlib import Path

from hermescube.framework.config import (
    _minimal_yaml_load,
    load_plugin_config,
    safe_load_yaml,
)


SAMPLE = """memory:
  provider: hermescube
plugins:
  hermescube:
    prefetch_top_k: 2
    char_limit: 800
    lean: true
    prefetch_enabled: true
"""


def test_minimal_yaml_nested_map():
    data = _minimal_yaml_load(SAMPLE)
    assert data["memory"]["provider"] == "hermescube"
    hc = data["plugins"]["hermescube"]
    assert hc["prefetch_top_k"] == 2
    assert hc["char_limit"] == 800
    assert hc["lean"] is True
    assert hc["prefetch_enabled"] is True


def test_minimal_yaml_plugin_manifest():
    data = _minimal_yaml_load('name: hermescube\nversion: "0.51.3"\n')
    assert data["name"] == "hermescube"
    assert data["version"] == "0.51.3"


def test_safe_load_yaml_matches_subset():
    a = safe_load_yaml(SAMPLE)
    b = _minimal_yaml_load(SAMPLE)
    assert a["plugins"]["hermescube"]["prefetch_top_k"] == b["plugins"]["hermescube"]["prefetch_top_k"]


def test_load_plugin_config_reads_prefetch(tmp_path: Path):
    home = tmp_path / "hh"
    home.mkdir()
    (home / "config.yaml").write_text(SAMPLE, encoding="utf-8")
    cfg = load_plugin_config(str(home))
    assert cfg.get("prefetch_top_k") == 2
    assert cfg.get("char_limit") == 800
