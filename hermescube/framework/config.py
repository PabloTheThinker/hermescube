"""Config loading for HermesCube (Hermes config.yaml plugin block)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any


def coerce_bool(val: Any, default: bool = False) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        return val.strip().lower() in ("1", "true", "yes", "on")
    return default


_SCALAR_TRUE = {"true", "yes", "on"}
_SCALAR_FALSE = {"false", "no", "off"}


def _parse_scalar(raw: str) -> Any:
    s = raw.strip()
    if not s or s == "~" or s.lower() == "null":
        return None
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    low = s.lower()
    if low in _SCALAR_TRUE:
        return True
    if low in _SCALAR_FALSE:
        return False
    if re.fullmatch(r"-?\d+", s):
        try:
            return int(s)
        except ValueError:
            return s
    if re.fullmatch(r"-?\d+\.\d+", s):
        try:
            return float(s)
        except ValueError:
            return s
    # Inline comment after unquoted scalar
    if " #" in s:
        s = s.split(" #", 1)[0].rstrip()
    return s


def _minimal_yaml_load(text: str) -> Any:
    """Indentation-map YAML subset (no anchors/tags/flow). Stdlib fallback.

    Enough for Hermes ``config.yaml`` and simple ``plugin.yaml`` manifests
    when PyYAML is not installed (no-numpy / minimal CI matrix).
    """
    lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        # full-line comments
        stripped = raw.lstrip()
        if stripped.startswith("#"):
            continue
        indent = len(raw) - len(stripped)
        # strip trailing inline comments only when not inside quotes
        content = stripped
        if " #" in content and not (content.startswith('"') or content.startswith("'")):
            # keep if # is inside quotes — simple check
            q = content.find('"')
            a = content.find("'")
            hash_at = content.find(" #")
            first_q = min(x for x in (q, a) if x >= 0) if (q >= 0 or a >= 0) else -1
            if first_q < 0 or hash_at < first_q:
                content = content[:hash_at].rstrip()
        lines.append((indent, content))

    if not lines:
        return {}

    def parse_block(start: int, min_indent: int) -> tuple[Any, int]:
        if start >= len(lines):
            return {}, start
        ind0, _ = lines[start]
        if ind0 < min_indent:
            return {}, start

        # Detect list vs map at this indent
        is_list = lines[start][1].startswith("- ")
        if is_list:
            items: list[Any] = []
            i = start
            while i < len(lines):
                ind, content = lines[i]
                if ind < ind0:
                    break
                if ind > ind0:
                    # nested under previous — shouldn't start here
                    break
                if not content.startswith("- "):
                    break
                rest = content[2:].strip()
                if not rest:
                    # nested block after bare dash
                    child, i = parse_block(i + 1, ind0 + 1)
                    items.append(child)
                    continue
                if ":" in rest and not rest.startswith("{"):
                    # map entry on list item: - key: val
                    key, _, val = rest.partition(":")
                    key = key.strip()
                    val = val.strip()
                    if val:
                        node: dict[str, Any] = {key: _parse_scalar(val)}
                        # possible nested continuation under this list item
                        j = i + 1
                        while j < len(lines) and lines[j][0] > ind0:
                            child_map, j2 = parse_block(j, ind0 + 1)
                            if isinstance(child_map, dict):
                                node.update(child_map)
                            j = j2
                            break
                        items.append(node)
                        i = j if j > i + 1 else i + 1
                    else:
                        child, i = parse_block(i + 1, ind0 + 1)
                        items.append({key: child})
                else:
                    items.append(_parse_scalar(rest))
                    i += 1
            return items, i

        # mapping
        result: dict[str, Any] = {}
        i = start
        while i < len(lines):
            ind, content = lines[i]
            if ind < ind0:
                break
            if ind > ind0:
                break
            if content.startswith("- "):
                break
            if ":" not in content:
                i += 1
                continue
            key, _, val = content.partition(":")
            key = key.strip()
            val = val.strip()
            if val:
                result[key] = _parse_scalar(val)
                i += 1
            else:
                # nested block
                if i + 1 < len(lines) and lines[i + 1][0] > ind0:
                    child, i = parse_block(i + 1, ind0 + 1)
                    result[key] = child
                else:
                    result[key] = {}
                    i += 1
        return result, i

    root, _ = parse_block(0, lines[0][0])
    return root if root is not None else {}


def safe_load_yaml(text: str | bytes | None) -> Any:
    """Load YAML text. Prefer PyYAML; fall back to subset parser."""
    if text is None:
        return {}
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig")
    if not str(text).strip():
        return {}
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
        return {} if data is None else data
    except ImportError:
        return _minimal_yaml_load(str(text))
    except Exception:
        # Corrupt or exotic YAML — try subset before giving up
        try:
            return _minimal_yaml_load(str(text))
        except Exception:
            return {}


def safe_load_yaml_path(path: str | Path) -> Any:
    p = Path(path)
    if not p.is_file():
        return {}
    try:
        return safe_load_yaml(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def load_plugin_config(hermes_home: str | None = None) -> dict[str, Any]:
    """Read hermescube block from config.yaml. Empty dict on failure."""
    try:
        if hermes_home:
            config_path = Path(hermes_home) / "config.yaml"
        else:
            try:
                from hermes_constants import get_hermes_home as _get_home

                config_path = Path(str(_get_home())) / "config.yaml"
            except Exception:
                config_path = Path.home() / ".hermes" / "config.yaml"
        if not config_path.exists():
            return {}
        all_config = safe_load_yaml_path(config_path)
        if not isinstance(all_config, dict):
            return {}
        memory = all_config.get("memory", {})
        if isinstance(memory, dict) and "hermescube" in memory:
            return dict(memory["hermescube"])
        plugins = all_config.get("plugins", {})
        if isinstance(plugins, dict) and "hermescube" in plugins:
            return dict(plugins["hermescube"])
        return {}
    except Exception:
        return {}


def query_rewrite_enabled(config: dict[str, Any] | None = None) -> bool:
    """Default OFF (Quicksilver). Env HERMESCUBE_QUERY_REWRITE=1 forces on."""
    env = os.environ.get("HERMESCUBE_QUERY_REWRITE", "").strip().lower()
    if env in ("1", "true", "yes", "on"):
        return True
    if env in ("0", "false", "no", "off"):
        return False
    if config is None:
        return False
    return coerce_bool(config.get("query_rewrite"), False)
