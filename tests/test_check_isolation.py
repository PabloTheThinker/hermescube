"""Repo isolation guard + generic needles (no house hostnames in the scanner)."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_isolation.sh"


def test_check_isolation_script_uses_generic_needles_only():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "generic" in text.lower()
    # Must scan absolute homes as a class, not a named operator.
    assert "/home/[a-zA-Z0-9._-]+" in text
    assert "/Users/[a-zA-Z0-9._-]+" in text
    # House-specific path needles must never be hard-coded (build fragments so
    # this test file itself stays clean of operator homes).
    house_bits = (
        "/" + "home" + "/" + "ilo",
        "/" + "home" + "/" + "pablothethinker",
        "parallax" + ".local",
    )
    for bad in house_bits:
        assert bad not in text, f"house-specific needle leaked into scanner: {bad}"


def test_check_isolation_script_passes_on_clean_tree():
    proc = subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "check_isolation: OK" in proc.stdout
