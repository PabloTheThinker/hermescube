---
title: Parallax ILO slow-response diagnosis (HermesCube as memory provider)
date: 2026-08-04
host: parallax
session: 20260804_012948_a8676b
category: ops-diagnosis
tags: [latency, hermescube, prefetch, skill_view, hermes-serve, x_search, provider]
status: recorded
provider_action: switched_off_to_builtin_same_day
---

# HermesCube / Hermes latency diagnosis — 2026-08-04

Operator note for the **HermesCube project** (SoT: `~/projects/hermescube`).  
Captured after Pablo asked why ILO responses felt slow on Desktop (session `20260804_012948_a8676b`).

**Outcome same day:** durable findings recorded here; **external memory provider set to off** → Hermes **built-in only** (`MEMORY.md` / `USER.md` + native `memory` tool). Cube files under `$HERMES_HOME/memories/` are **left intact** (warehouse not deleted).

---

## Summary

Slow responses were **not** primarily “Grok is broken” or host-wide overload.  
Wall-clock on a research turn was ~**5 minutes** because of **stacked causes**:

1. **hermes-serve thrash** (Desktop backend `:9119`) — one thread ~95% R, peers on futex/GIL  
2. **`skill_view` pathologically slow** (~55–57s) despite ~1ms disk reads  
3. **HermesCube prefetch timeout every turn** — logs showed **8.0s** skip (config lean wanted **1.5s**)  
4. **`hermescube_search` ~13.6s** on a large warehouse (~162MB / 85k+ entries)  
5. **External tools** — `x_search` 15–57s; `web_extract` instant-fail on xAI search-only backend  
6. **Context growth** mid-turn 35k → **92k** tokens; final LLM call ~39s  
7. Work shape was legitimately heavy (Hermes release + X + creators) — but local dead air was the bug class

Host load/RAM were fine. Gateway CPU was fine. Email IMAP SSL flapping was noise, not the main path.

---

## Measured timeline (research turn)

| Phase | Duration | Notes |
|-------|----------|--------|
| Cube prefetch stall | **+8.0s** | `Memory provider 'hermescube' prefetch timed out after 8.0s` |
| API #1 | **19.7s** | grok-4.5 · ~35.7k in · cache ~0% cold |
| `skill_view` (hermes-agent) | **56–57s** | up to ~54k chars payload |
| `hermescube_search` | **13.6s** | warehouse query |
| `x_search` ×3 | **15s + 57s + 47s** | external xAI X tool |
| API #2–4 | **7–12s** | cache 64–97% |
| API #5 (final answer) | **38.7s** | ~92k in · ~2.4k out |
| Turn wall | ~**5 min** | 01:36:21 → 01:41:10 UTC |

Second turn (“why slow”) again paid Cube **+8s** prefetch and dual **`skill_view` ~55s**.

---

## Config vs observed (Cube)

Live lean knobs at diagnosis time (`~/.hermes/config.yaml` → `plugins.hermescube`):

```yaml
lean: true
prefetch_enabled: true
prefetch_timeout_s: 1.5   # intended
prefetch_top_k: 4
char_limit: 800
query_rewrite: false
sync_turn_interval: 15
```

**Observed agent behavior:** prefetch timed out after **8.0s**, not 1.5s.  
→ Gap: agent-level / provider wrapper timeout not honoring lean `prefetch_timeout_s` (or stuck call holding the slot). Worth fixing upstream if Cube returns as provider.

Warehouse path: `$HERMES_HOME/memories/memory.cube` (~162M).  
Plugin path: `$HERMES_HOME/plugins/hermescube/`.  
Product SoT repo: this tree (`~/projects/hermescube`).

---

## Hermes / host context (not Cube-only)

| Signal | Value |
|--------|--------|
| Hermes | v0.20.0 (2026.8.3) Herald |
| Model | grok-4.5 / xai-oauth |
| Platform | Desktop via `hermes serve :9119` |
| serve RSS | ~1.7GB while thrashing |
| Gateway | healthy ~0.2% CPU (Telegram/email/ntfy) |
| Email | IMAP `SSL: WRONG_VERSION_NUMBER` reconnect loop (Bridge) |
| `web_extract` | fails: xAI web backend is search-only; need firecrawl/tavily/exa/parallel |
| MoA | `enabled: true` but reference models disabled → low fanout cost |
| Hot MEMORY/USER | already lean (~1.5k / ~0.9k chars) |

Known class skill: `parallax-host-heat` — soft-bounce serve with TERM + `Restart=always`; do **not** restart gateway for serve-only thrash.

---

## Ranked causes

1. **P0 — hermes-serve GIL thrash** → local tools stretch to tens of seconds  
2. **P0/P1 — skill_view cost under thrash** + large skills (mandatory skill doctrine)  
3. **P1 — Cube prefetch 8s fixed tax** every turn start  
4. **P1 — Cube search latency** on large book  
5. **P2 — x_search / research tool chain** (fair cost when asked)  
6. **P2 — web_extract misconfig** wasted rounds  
7. **P3 — fat single-turn context** after tool dumps  
8. **P3 — email SSL noise**

---

## What “original memory provider” means

Hermes native path (always on):

- Inject: `MEMORY.md` + `USER.md` (+ SOUL identity)
- Tool: built-in `memory` (add/replace/remove, char budgets)
- No external plugin prefetch / no `hermescube_*` tools in the agent loop

Command:

```bash
hermes memory off    # Disable external provider (built-in only)
hermes memory status
# Restart gateway + Desktop serve so the running process drops the plugin
```

Cube data remains on disk for optional CLI use (`hermescube query`, doctor, blackbox) without being the live provider.

---

## Lessons for Cube product (usefulness > sprawl)

Aligned with house crystal: **everyday usefulness > feature sprawl**.

1. Prefetch must **fail fast** at the advertised lean timeout (1.5s), not 8s.  
2. Provider should never be the dominant fixed tax on every chat turn.  
3. Large warehouses need lean defaults that stay lean under Desktop thrash.  
4. Day-one pitch stays: remember + prove + doctor — not hive/dream/HQ.  
5. When provider costs more than it returns on a monotropic ops host, **built-in is correct** until Cube is quiet again.

---

## Related house skills / paths

- `hermescube-library-ops` · `hermes-memory-provider-install` · `parallax-host-heat` · `hermes-token-ops`  
- Live cube (data): `~/.hermes/memories/memory.cube`  
- Agent log evidence: `~/.hermes/logs/agent.log` session `20260804_012948_a8676b`  
- Continuity / ops: ILO `memory/CONTINUITY.md` (posture may note provider off)

---

## Changelog for this note

| When | What |
|------|------|
| 2026-08-04 | Diagnosis written from live tool timings + process samples |
| 2026-08-04 | Provider switched to **built-in only** per Pablo (`hermes memory off`) |
