"""Autonomous dynamic selection of provider model, variant, and internal reasoning effort.

Pure Python 3.11+ standard library implementation with zero external dependencies and zero
token spend. Scores task stage, text complexity, retry/RCA escalation, and quota headroom
to select (model, variant, effort, thinking_budget, fallback_models, reason).
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

MODEL_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")
EFFORT_LEVELS: tuple[str, ...] = ("low", "medium", "high", "xhigh", "max")
VARIANT_TIERS: tuple[str, ...] = ("economy", "balanced", "flagship")
THINKING_BUDGETS: dict[str, int] = {
    "none": 0,
    "low": 0,
    "medium": 2048,
    "high": 6144,
    "xhigh": 10240,
    "max": 12288,
}
DEPRECATION_PREFIXES: tuple[str, ...] = (
    "claude-opus-4-6",
    "claude-sonnet-4-6",
    "gemini-3.8-flash",
    "gemini-4-argon",
    "gpt-oss-120b",
)

_STAGE_BASE_SCORES: dict[str, int] = {
    "AUDIT_AND_PLAN": 24,
    "DISCOVERY": 24,
    "TRIAGE": 24,
    "STAGED_IMPLEMENTATION": 54,
    "VERIFICATION_AND_HARDENING": 62,
    "CONTINUOUS_OPTIMIZATION": 62,
    "DESIGN_AND_SPEC": 70,
    "OWNER_PRIORITIZED": 70,
}

_TIER_BASE_SCORES: dict[str, int] = {
    "light": 24,
    "coding": 54,
    "deep": 70,
    "selfrepair": 68,
}

_COMPLEXITY_KEYWORD_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("architecture", ("arquitectura", "architecture", "adr", "subsistema", "subsystem")),
    ("refactor", ("refactor", "modulariz", "redisen", "decoupl")),
    ("migration", ("migracion", "migration", "upgrade", "compatib")),
    ("security", ("seguridad", "security", "cifrado", "encrypt", "tls", "auth", "oauth", "hardening")),
    ("concurrency", ("concurren", "deadlock", "race", "async", "thread", "lock", "multiprocess")),
    ("database", ("sqlite", "wal", "fts5", "schema")),
    ("native_build", ("vulkan", "cmake", "rust", "cargo", "c++", "ffi", "wasm")),
    ("media_perf", ("transcod", "ffmpeg", "benchmark", "latency", "latencia", "throughput", "optimiz")),
    ("multi_file", ("multi-file", "multifile", "integracion", "integration", "end-to-end", "protocol")),
)

_CACHE_LOCK = threading.RLock()


def _is_deprecated_model(model_id: str) -> bool:
    low = (model_id or "").strip().lower()
    if not low:
        return True
    return any(low == pref or low.startswith(pref + "-") for pref in DEPRECATION_PREFIXES)


def _normalize_effort(effort: str | None, default: str = "medium") -> str:
    raw = (effort or "").strip().lower()
    if raw in EFFORT_LEVELS:
        return raw
    if raw == "ultra":
        return "max"
    return default


def _clamp_effort_to_supported(effort: str, supported: tuple[str, ...] | list[str]) -> str:
    sup = [e for e in supported if e in EFFORT_LEVELS]
    if not sup:
        sup = list(EFFORT_LEVELS)
    if effort in sup:
        return effort
    idx = EFFORT_LEVELS.index(effort) if effort in EFFORT_LEVELS else 1
    for offset in range(1, len(EFFORT_LEVELS)):
        if idx - offset >= 0 and EFFORT_LEVELS[idx - offset] in sup:
            return EFFORT_LEVELS[idx - offset]
        if idx + offset < len(EFFORT_LEVELS) and EFFORT_LEVELS[idx + offset] in sup:
            return EFFORT_LEVELS[idx + offset]
    return sup[0]


def load_codex_catalog(cache_path: Path | None = None, *, catalog_override: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Load Codex models and supported reasoning levels from optional JSON cache or built-in defaults."""
    fallback_models: dict[str, dict[str, Any]] = {
        "gpt-6-luna": {"slug": "gpt-6-luna", "priority": 8, "default_effort": "medium", "supported_efforts": ("low", "medium", "high", "xhigh", "max")},
        "gpt-5.6-luna": {"slug": "gpt-5.6-luna", "priority": 11, "default_effort": "medium", "supported_efforts": ("low", "medium", "high", "xhigh", "max")},
        "gpt-6-sol": {"slug": "gpt-6-sol", "priority": 7, "default_effort": "medium", "supported_efforts": ("low", "medium", "high", "xhigh", "max")},
        "gpt-6.1-sol": {"slug": "gpt-6.1-sol", "priority": 5, "default_effort": "low", "supported_efforts": ("low", "medium", "high", "xhigh", "max")},
        "gpt-6.1-terra": {"slug": "gpt-6.1-terra", "priority": 3, "default_effort": "low", "supported_efforts": ("low", "medium", "high", "xhigh", "max")},
        "gpt-6.2-sol": {"slug": "gpt-6.2-sol", "priority": 1, "default_effort": "low", "supported_efforts": ("low", "medium", "high", "xhigh", "max")},
        "gpt-6.2-astra": {"slug": "gpt-6.2-astra", "priority": 2, "default_effort": "low", "supported_efforts": ("low", "medium", "high", "xhigh", "max")},
    }
    discovered: dict[str, dict[str, Any]] = {}
    source = "builtin_defaults"

    items = catalog_override
    if items is None and cache_path is not None and cache_path.is_file():
        try:
            raw = json.loads(cache_path.read_text(encoding="utf-8", errors="replace"))
            items = raw.get("models") if isinstance(raw, dict) else None
            if items is not None:
                source = "models_cache"
        except (OSError, ValueError, TypeError):
            items = None

    if isinstance(items, list):
        if catalog_override is not None:
            source = "override"
        for item in items:
            if not isinstance(item, dict):
                continue
            slug = str(item.get("slug") or "").strip()
            if not slug or slug == "codex-auto-review" or _is_deprecated_model(slug):
                continue
            if str(item.get("visibility") or "list").strip().lower() != "list":
                continue
            effs: list[str] = []
            for e in item.get("supported_reasoning_levels") or []:
                ev = str(e.get("effort") if isinstance(e, dict) else e).strip().lower()
                if ev in EFFORT_LEVELS and ev not in effs:
                    effs.append(ev)
            if not effs:
                effs = ["low", "medium", "high", "xhigh"]
            discovered[slug] = {
                "slug": slug,
                "priority": int(item.get("priority") or 99),
                "default_effort": _normalize_effort(item.get("default_reasoning_level"), "medium"),
                "supported_efforts": tuple(effs),
            }

    models = discovered or fallback_models
    available = set(models.keys())

    def _ordered_existing(prefs: tuple[str, ...]) -> tuple[str, ...]:
        out = [m for m in prefs if m in available]
        for s, _ in sorted(models.items(), key=lambda kv: (kv[1]["priority"], kv[0])):
            if s not in out:
                out.append(s)
        return tuple(out)

    tiers = {
        "economy": _ordered_existing(("gpt-6-luna", "gpt-5.6-luna", "gpt-6-sol", "gpt-6.1-sol")),
        "balanced": _ordered_existing(("gpt-6.1-sol", "gpt-6-sol", "gpt-6.1-terra", "gpt-6-astra")),
        "flagship": _ordered_existing(("gpt-6.2-sol", "gpt-6.2-astra", "gpt-6.1-terra", "gpt-6.1-sol")),
    }
    return {"source": source, "models_count": len(models), "models": models, "tiers": tiers}


def _parse_agy_family_effort(model_id: str) -> tuple[str, str]:
    for suf in ("-xhigh", "-high", "-medium", "-low"):
        if model_id.endswith(suf):
            return model_id[:-len(suf)], suf[1:]
    return model_id, "medium"


def load_antigravity_catalog(discovery_path: Path | None = None, *, models_override: list[str] | None = None) -> dict[str, Any]:
    """Load non-retired Antigravity model variants from optional discovery file or defaults."""
    default_ids = [
        "gemini-4-hydrogen-low",
        "gemini-3.6-flash-low",
        "gemini-3.6-flash-medium",
        "gemini-3.7-flash-low",
        "gemini-3.7-flash-medium",
        "gemini-4-hydrogen-medium",
        "gemini-4-hydrogen-high",
        "gemini-3.6-flash-high",
        "gemini-3.7-flash-high",
        "gemini-4-neon-low",
        "gemini-4-neon-medium",
        "gemini-4-neon-high",
        "gemini-4-neon-xhigh",
        "gemini-4-hydrogen-xhigh",
        "gemini-4-carbon-low",
        "gemini-4-carbon-medium",
        "gemini-4-carbon-high",
        "gemini-3.1-pro-low",
        "gemini-3.1-pro-high",
    ]
    raw_items: list[Any] | None = models_override
    source = "override" if models_override is not None else "builtin_defaults"
    if raw_items is None and discovery_path is not None and discovery_path.is_file():
        try:
            raw = json.loads(discovery_path.read_text(encoding="utf-8", errors="replace"))
            raw_items = raw.get("models") if isinstance(raw, dict) else None
            if raw_items is not None:
                source = "discovery_latest"
        except (OSError, ValueError, TypeError):
            raw_items = None

    valid_ids: list[str] = []
    excluded_deprecated: list[str] = []
    excluded_invalid: list[str] = []
    for item in (raw_items if isinstance(raw_items, list) else default_ids):
        mid = str(item.get("id") if isinstance(item, dict) else item).strip()
        if not mid:
            continue
        if _is_deprecated_model(mid):
            excluded_deprecated.append(mid)
            continue
        if not MODEL_RE.fullmatch(mid):
            excluded_invalid.append(mid)
            continue
        if mid not in valid_ids:
            valid_ids.append(mid)
    if not valid_ids:
        valid_ids = list(default_ids)

    families: dict[str, dict[str, str]] = {}
    for mid in valid_ids:
        fam, eff = _parse_agy_family_effort(mid)
        families.setdefault(fam, {})[eff] = mid

    def _build_family_order(prefs: tuple[str, ...]) -> tuple[str, ...]:
        out = [f for f in prefs if f in families]
        for f in sorted(families):
            if f not in out:
                out.append(f)
        return tuple(out)

    tiers = {
        "economy": _build_family_order(("gemini-3.6-flash", "gemini-3.7-flash", "gemini-4-hydrogen")),
        "balanced": _build_family_order(("gemini-3.7-flash", "gemini-4-hydrogen", "gemini-3.6-flash", "gemini-4-carbon")),
        "flagship": _build_family_order(("gemini-4-hydrogen", "gemini-4-neon", "gemini-4-carbon", "gemini-3.1-pro")),
    }
    return {
        "source": source,
        "models_count": len(valid_ids),
        "valid_ids": tuple(valid_ids),
        "families": families,
        "tiers": tiers,
        "excluded_deprecated": tuple(excluded_deprecated),
        "excluded_invalid": tuple(excluded_invalid),
    }


def load_gemini_catalog() -> dict[str, tuple[str, ...]]:
    return {
        "economy": ("gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash"),
        "balanced": ("gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3-flash-preview"),
        "flagship": ("gemini-3.5-flash", "gemini-3-flash-preview", "gemini-2.5-flash", "gemini-3.5-flash-lite"),
    }


def load_claude_catalog() -> dict[str, tuple[str, ...]]:
    return {
        "economy": ("claude-haiku-4-5",),
        "balanced": ("claude-sonnet-4-5",),
        "flagship": ("claude-opus-4-5", "claude-sonnet-4-5"),
    }


def assess_task_profile(
    *,
    stage: str = "",
    tier: str = "",
    prompt: str = "",
    title: str = "",
    description: str = "",
    task_id: str = "",
    attempt: int = 1,
    prior_error: str = "",
    rca_category: str = "",
    is_agentic: bool = False,
    is_selfrepair: bool = False,
    headroom_ratio: float = 1.0,
    provider_used_ratio: float = 0.0,
) -> dict[str, Any]:
    """Compute deterministic complexity score, variant, effort, escalation, and quota pacing."""
    st = (stage or "").strip().upper()
    tr = (tier or "").strip().lower()
    att = max(1, int(attempt or 1))
    signals: list[str] = []

    if st in _STAGE_BASE_SCORES:
        score = _STAGE_BASE_SCORES[st]
        signals.append(f"stage:{st}")
    elif tr in _TIER_BASE_SCORES:
        score = _TIER_BASE_SCORES[tr]
        signals.append(f"tier:{tr}")
    else:
        score = 48
        signals.append("default_base")

    if tr == "selfrepair" or is_selfrepair or (rca_category or "").strip():
        if score < 68:
            score = 68
        signals.append("repair_or_rca")

    combined = f"{title}\n{description}\n{task_id}\n{prompt}"
    if len(combined) > 9000:
        score += 14
        signals.append("len:>9k")
    elif len(combined) > 4000:
        score += 8
        signals.append("len:>4k")

    low = combined.lower()
    kw_bonus = 0
    for grp_name, kws in _COMPLEXITY_KEYWORD_GROUPS:
        if any(kw in low for kw in kws):
            kw_bonus += 6
            signals.append(f"kw:{grp_name}")
            if kw_bonus >= 18:
                kw_bonus = 18
                break
    score += kw_bonus

    if is_agentic:
        score += 10
        signals.append("agentic_workspace")

    escalation_level = 0
    if att >= 3:
        score += 24
        escalation_level = 2
        signals.append(f"retry:{att}")
    elif att == 2:
        score += 14
        escalation_level = 1
        signals.append("retry:2")

    if (prior_error or "").strip():
        score += 10
        escalation_level = max(escalation_level, 1)
        signals.append("prior_error")
    if (rca_category or "").strip():
        score += 8
        escalation_level = max(escalation_level, 2 if (is_selfrepair or att >= 2) else 1)
        signals.append(f"rca:{rca_category.strip()}")

    score = max(0, min(100, int(score)))

    if score < 35:
        band, variant, effort = "simple", "economy", "low"
    elif score < 65:
        band, variant, effort = "standard", "balanced", "medium"
    elif score < 85:
        band, variant, effort = "complex", "flagship", "high"
    else:
        band, variant, effort = "critical", "flagship", "xhigh"

    hr = max(0.0, min(1.0, float(headroom_ratio)))
    ur = max(0.0, min(1.0, float(provider_used_ratio)))
    pressure = max(1.0 - hr, ur)

    if pressure < 0.55:
        quota_mode = "abundant"
    elif pressure < 0.80:
        quota_mode = "balanced"
        if effort == "xhigh" and att <= 1 and not is_selfrepair:
            effort = "high"
            signals.append("quota:clamp_xhigh")
    else:
        quota_mode = "conserve"
        if att >= 2 or is_selfrepair or bool((rca_category or "").strip()):
            if variant == "economy":
                variant = "balanced"
            if EFFORT_LEVELS.index(effort) < EFFORT_LEVELS.index("high"):
                effort = "high"
            signals.append("quota:conserve_protect_retry")
        else:
            if variant == "flagship":
                variant = "balanced"
            elif variant == "balanced":
                variant = "economy"
            effort = "low" if band == "simple" else "medium"
            signals.append("quota:conserve_stepdown")

    return {
        "complexity_score": score,
        "complexity_band": band,
        "variant": variant,
        "effort": effort,
        "escalation_level": escalation_level,
        "quota_mode": quota_mode,
        "quota_pressure": round(pressure, 4),
        "signals": signals,
    }


def _rank_antigravity_models(cat: dict[str, Any], *, variant: str, effort: str, cooled: set[str]) -> list[str]:
    families = cat["families"]
    tiers = cat["tiers"]
    if effort in ("xhigh", "max"):
        effort_order = ["xhigh", "high", "medium", "low"]
    elif effort == "high":
        effort_order = ["high", "xhigh", "medium", "low"]
    elif effort == "medium":
        effort_order = ["medium", "high", "low", "xhigh"]
    else:
        effort_order = ["low", "medium", "high", "xhigh"]

    if variant == "flagship":
        var_order = ["flagship", "balanced", "economy"]
    elif variant == "balanced":
        var_order = ["balanced", "flagship", "economy"]
    else:
        var_order = ["economy", "balanced", "flagship"]

    fam_order: list[str] = []
    for v in var_order:
        for f in tiers.get(v, ()):
            if f not in fam_order:
                fam_order.append(f)

    ordered: list[str] = []
    for eff in effort_order:
        for fam in fam_order:
            mid = families.get(fam, {}).get(eff)
            if mid and mid not in ordered:
                ordered.append(mid)
    return [m for m in ordered if m not in cooled] + [m for m in ordered if m in cooled]


def select_model_strategy(
    *,
    provider: str,
    stage: str = "",
    tier: str = "",
    prompt: str = "",
    title: str = "",
    description: str = "",
    task_id: str = "",
    attempt: int = 1,
    prior_error: str = "",
    rca_category: str = "",
    is_agentic: bool = False,
    is_selfrepair: bool = False,
    headroom_ratio: float = 1.0,
    provider_used_ratio: float = 0.0,
    effort_override: str | None = None,
    model_override: str | None = None,
    cooled_models: set[str] | None = None,
    codex_cache_path: Path | None = None,
    antigravity_discovery_path: Path | None = None,
    codex_catalog_override: list[dict[str, Any]] | None = None,
    antigravity_models_override: list[str] | None = None,
) -> dict[str, Any]:
    """Select exact (provider, model, variant, effort, thinking_budget, fallback_models, reason)."""
    prov = (provider or "").strip().lower()
    cooled = set(cooled_models or ())
    profile = assess_task_profile(
        stage=stage,
        tier=tier,
        prompt=prompt,
        title=title,
        description=description,
        task_id=task_id,
        attempt=attempt,
        prior_error=prior_error,
        rca_category=rca_category,
        is_agentic=is_agentic,
        is_selfrepair=is_selfrepair,
        headroom_ratio=headroom_ratio,
        provider_used_ratio=provider_used_ratio,
    )

    if prov == "local_fallback":
        return {
            "provider": prov,
            "model": "local-deterministic-v1",
            "variant": "deterministic",
            "effort": "none",
            "thinking_budget": 0,
            "fallback_models": ["local-deterministic-v1"],
            "complexity_score": profile["complexity_score"],
            "complexity_band": profile["complexity_band"],
            "escalation_level": profile["escalation_level"],
            "quota_mode": profile["quota_mode"],
            "reason": f"Fallback determinista local · complejidad {profile['complexity_score']}/100 ({profile['complexity_band']})",
            "signals": profile["signals"],
        }

    variant = profile["variant"]
    target_effort = _normalize_effort(effort_override, profile["effort"]) if effort_override else profile["effort"]

    if prov == "codex_cli":
        cat = load_codex_catalog(codex_cache_path, catalog_override=codex_catalog_override)
        tier_models = list(cat["tiers"].get(variant) or cat["tiers"]["balanced"])
        candidates = [m for m in tier_models if m not in cooled] + [m for m in tier_models if m in cooled]
        chosen = candidates[0] if candidates else "gpt-6.1-sol"
        if model_override and not _is_deprecated_model(model_override):
            chosen = model_override.strip()
            if chosen not in candidates:
                candidates.insert(0, chosen)
        sup_eff = (cat["models"].get(chosen) or {}).get("supported_efforts") or ("low", "medium", "high", "xhigh")
        eff = _clamp_effort_to_supported(target_effort, sup_eff)
        thinking_budget = THINKING_BUDGETS.get(eff, 2048)
        fallbacks = candidates
    elif prov == "antigravity_cli":
        cat = load_antigravity_catalog(antigravity_discovery_path, models_override=antigravity_models_override)
        eff = _clamp_effort_to_supported(target_effort, EFFORT_LEVELS)
        ranked = _rank_antigravity_models(cat, variant=variant, effort=eff, cooled=cooled)
        if model_override and model_override not in ("auto", "default") and not _is_deprecated_model(model_override) and MODEL_RE.fullmatch(model_override.strip()):
            chosen = model_override.strip()
            fallbacks = [chosen] + [m for m in ranked if m != chosen]
        else:
            chosen = ranked[0] if ranked else "gemini-4-hydrogen-low"
            fallbacks = ranked or [chosen]
        thinking_budget = THINKING_BUDGETS.get(eff, 2048)
    elif prov in ("gemini_cli", "gemini_free"):
        cat = load_gemini_catalog()
        base_order = list(cat.get(variant) or cat["balanced"])
        for b in cat["balanced"]:
            if b not in base_order:
                base_order.append(b)
        candidates = [m for m in base_order if m not in cooled] + [m for m in base_order if m in cooled]
        chosen = candidates[0]
        if model_override and not _is_deprecated_model(model_override):
            chosen = model_override.strip()
            candidates = [chosen] + [m for m in candidates if m != chosen]
        eff = _clamp_effort_to_supported(target_effort, ("low", "medium", "high", "xhigh"))
        thinking_budget = THINKING_BUDGETS.get(eff, 2048)
        fallbacks = candidates
    elif prov == "claude_cli":
        cat = load_claude_catalog()
        candidates = list(cat.get(variant) or cat["balanced"])
        for b in cat["balanced"]:
            if b not in candidates:
                candidates.append(b)
        chosen = model_override.strip() if (model_override and not _is_deprecated_model(model_override)) else candidates[0]
        eff = _clamp_effort_to_supported(target_effort, ("low", "medium", "high", "max"))
        thinking_budget = THINKING_BUDGETS.get(eff, 2048)
        fallbacks = candidates
    else:
        chosen = model_override.strip() if model_override else "auto"
        eff = target_effort
        thinking_budget = THINKING_BUDGETS.get(eff, 2048)
        fallbacks = [chosen]

    att = max(1, int(attempt or 1))
    esc_tag = f"escalado n{profile['escalation_level']}" if profile["escalation_level"] > 0 else "normal"
    reason = (
        f"Complejidad {profile['complexity_score']}/100 ({profile['complexity_band']}) · "
        f"intento {att}/{esc_tag} · variante {variant} · esfuerzo {eff} · cuota {profile['quota_mode']}"
    )

    return {
        "provider": prov,
        "model": chosen,
        "variant": variant,
        "effort": eff,
        "thinking_budget": thinking_budget,
        "fallback_models": fallbacks[:8],
        "complexity_score": profile["complexity_score"],
        "complexity_band": profile["complexity_band"],
        "escalation_level": profile["escalation_level"],
        "quota_mode": profile["quota_mode"],
        "reason": reason,
        "signals": profile["signals"],
    }


def get_selection_policy_snapshot(
    *,
    codex_cache_path: Path | None = None,
    antigravity_discovery_path: Path | None = None,
) -> dict[str, Any]:
    """Return catalog and dynamic selection policy summary."""
    codex_cat = load_codex_catalog(codex_cache_path)
    agy_cat = load_antigravity_catalog(antigravity_discovery_path)
    gem_cat = load_gemini_catalog()
    claude_cat = load_claude_catalog()
    return {
        "dynamic_selection_enabled": True,
        "cost_usd": 0.0,
        "codex_source": codex_cat["source"],
        "codex_models_count": codex_cat["models_count"],
        "codex_tiers": {k: list(v) for k, v in codex_cat["tiers"].items()},
        "antigravity_source": agy_cat["source"],
        "antigravity_models_count": agy_cat["models_count"],
        "antigravity_excluded_deprecated": list(agy_cat["excluded_deprecated"]),
        "antigravity_tiers": {k: list(v) for k, v in agy_cat["tiers"].items()},
        "gemini_tiers": {k: list(v) for k, v in gem_cat.items()},
        "claude_tiers": {k: list(v) for k, v in claude_cat.items()},
        "bands": {
            "simple": {"score_range": "0-34", "variant": "economy", "effort": "low"},
            "standard": {"score_range": "35-64", "variant": "balanced", "effort": "medium"},
            "complex": {"score_range": "65-84", "variant": "flagship", "effort": "high"},
            "critical": {"score_range": "85-100", "variant": "flagship", "effort": "xhigh"},
        },
        "quota_pacing_rules": {
            "abundant": "pressure < 55%: full variant & effort",
            "balanced": "pressure 55%-79%: clamp first-try xhigh to high",
            "conserve": "pressure >= 80%: step down variant/effort except retries or self-repair",
        },
        "thinking_budgets": dict(THINKING_BUDGETS),
    }
