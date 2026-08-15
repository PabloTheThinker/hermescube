#!/usr/bin/env bash
# Fail if HermesCube git tree contains operator pollution or live memory artifacts.
# Needles are GENERIC only — never bake a specific operator hostname or home user
# into this script (that would re-pollute the public tree with house names).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

fail=0

echo "check_isolation: scanning $ROOT"

# Tracked live memory / learning surfaces
if git ls-files | grep -E '\.(cube)$|memory\.cube|engram_net\.json|yield_gradient\.json|journey\.jsonl$' >/dev/null; then
  echo "FAIL: tracked memory/learning data files present"
  git ls-files | grep -E '\.(cube)$|memory\.cube|engram_net\.json|yield_gradient\.json|journey\.jsonl$' || true
  fail=1
fi

# Absolute operator home paths (POSIX + macOS). Generic class only.
# Excludes: this script, scrub source, scrub tests, and docs that teach the rule.
hits=$(git grep -nE '/home/[a-zA-Z0-9._-]+|/Users/[a-zA-Z0-9._-]+' -- \
  ':(exclude)scripts/check_isolation.sh' \
  ':(exclude)CONTRIBUTING.md' \
  ':(exclude)docs/SECURITY.md' \
  ':(exclude)hermescube/trajectory.py' \
  ':(exclude)tests/test_trajectory.py' \
  ':(exclude)**/*.png' \
  ':(exclude)**/*.jpg' \
  2>/dev/null || true)
if [[ -n "${hits}" ]]; then
  echo "FAIL: operator absolute home paths in tracked files:"
  echo "$hits"
  fail=1
fi

# Private agent-home style paths (generic). Allow docs that name the pattern.
hits_priv=$(git grep -nE '(^|[^A-Za-z0-9_])~/?\.ilo/|(^|[^A-Za-z0-9_])\.ilo/brain' -- \
  ':(exclude)scripts/check_isolation.sh' \
  ':(exclude)CONTRIBUTING.md' \
  ':(exclude)docs/SECURITY.md' \
  ':(exclude)**/*.png' \
  ':(exclude)**/*.jpg' \
  2>/dev/null || true)
if [[ -n "${hits_priv}" ]]; then
  echo "FAIL: private agent-home paths in tracked files:"
  echo "$hits_priv"
  fail=1
fi

# Secrets-ish
if git grep -nE 'sk-[a-zA-Z0-9]{10,}|api_key\s*=\s*['\''\"][^'\''\"]{8,}' -- \
  ':(exclude)**/*.md' 2>/dev/null | head -5 | grep -q .; then
  echo "FAIL: possible secrets in tracked code"
  fail=1
fi

# Plugin manifest drift. install_hermes.sh ships the ROOT plugin.yaml.
if ! diff -q plugin.yaml plugin/plugin.yaml >/dev/null 2>&1; then
  echo "FAIL: plugin.yaml and plugin/plugin.yaml differ (installer ships the root one)"
  diff plugin.yaml plugin/plugin.yaml | head -20
  fail=1
fi

manifest_v=$(sed -n 's/^version:[[:space:]]*"\{0,1\}\([^"]*\)"\{0,1\}[[:space:]]*$/\1/p' plugin.yaml | head -1)
package_v=$(sed -n 's/^__version__[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' hermescube/__init__.py | head -1)
pyproject_v=$(sed -n 's/^version[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' pyproject.toml | head -1)
if [[ "$manifest_v" != "$package_v" || "$package_v" != "$pyproject_v" ]]; then
  echo "FAIL: version drift — plugin.yaml=$manifest_v hermescube/__init__.py=$package_v pyproject.toml=$pyproject_v"
  fail=1
fi

if [[ "$fail" -ne 0 ]]; then
  echo "check_isolation: FAILED"
  exit 1
fi
echo "check_isolation: OK"
