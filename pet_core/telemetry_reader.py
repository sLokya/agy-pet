"""Three-tier telemetry reader: standalone Agy-Pet snapshot -> optional agy-telemetry fallback -> offline mode."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import config
from pet_core.schema import ParallelTaskItem, QuotaPoolSnapshot, TelemetrySnapshot


def _read_json_if_changed(
    path: Path,
    last_mtime_ns: int,
    cached: dict[str, Any] | None,
) -> tuple[int, dict[str, Any] | None]:
    """Read JSON only when file mtime changes; preserve last good snapshot on mid-write errors."""
    try:
        st = path.stat()
    except OSError:
        return last_mtime_ns, cached

    if st.st_mtime_ns == last_mtime_ns and cached is not None:
        return last_mtime_ns, cached

    try:
        raw = path.read_text(encoding="utf-8")
        if not raw.strip():
            return last_mtime_ns, cached
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return st.st_mtime_ns, parsed
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        pass
    return last_mtime_ns, cached


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        return int(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _safe_opt_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _shorten_model(label: str) -> str:
    low = (label or "").lower()
    if "neon" in low:
        return "Neon"
    if "hydrogen" in low:
        return "Hydro"
    if "carbon" in low:
        return "Carbon"
    if "argon" in low:
        return "Argon"
    if "flash" in low:
        return "Flash"
    if "opus" in low:
        return "Opus"
    if "sonnet" in low:
        return "Sonnet"
    if "codex" in low or "gpt" in low:
        return "Codex"
    return (label or "--")[:10]


class TelemetryReader:
    """Reads standalone Agy-Pet snapshot first; gracefully falls back to agy-telemetry or offline mode."""

    def __init__(self) -> None:
        # Tier 1: Standalone Agy-Pet native files
        self._pet_live_mtime = -1
        self._pet_live_cache: dict[str, Any] | None = None
        self._pet_snap_mtime = -1
        self._pet_snap_cache: dict[str, Any] | None = None

        # Tier 2: Optional fallback if agy-telemetry is present
        self._fb_live_mtime = -1
        self._fb_live_cache: dict[str, Any] | None = None
        self._fb_quota_mtime = -1
        self._fb_quota_cache: dict[str, Any] | None = None
        self._fb_history_mtime = -1
        self._fb_history_summary: dict[str, Any] | None = None
        self._fb_fp_mtime = -1
        self._fb_fp_cache: dict[str, Any] | None = None

    def poll(self, now_ms: int | None = None, include_slow: bool = True) -> TelemetrySnapshot:
        now = now_ms if now_ms is not None else int(time.time() * 1000)

        self._pet_live_mtime, self._pet_live_cache = _read_json_if_changed(
            config.PET_LIVE_STATE_FILE, self._pet_live_mtime, self._pet_live_cache
        )
        self._fb_live_mtime, self._fb_live_cache = _read_json_if_changed(
            config.LIVE_STATE_FILE, self._fb_live_mtime, self._fb_live_cache
        )

        if include_slow:
            self._pet_snap_mtime, self._pet_snap_cache = _read_json_if_changed(
                config.PET_SNAPSHOT_FILE, self._pet_snap_mtime, self._pet_snap_cache
            )

        live = _pick_freshest_live(self._pet_live_cache, self._fb_live_cache)

        # Tier 1: Prefer standalone Agy-Pet snapshot when fresh (< 90s)
        pet_snap = self._pet_snap_cache
        pet_snap_ts = _safe_int((pet_snap or {}).get("timestampMs"), 0)
        if pet_snap is not None and (now - pet_snap_ts) < 90_000:
            return _assemble_from_standalone(pet_snap, live, now)

        # Tier 2: Optional fallback to agy-telemetry scratch files if present
        if include_slow:
            self._fb_quota_mtime, self._fb_quota_cache = _read_json_if_changed(
                config.QUOTA_CALIBRATION_FILE, self._fb_quota_mtime, self._fb_quota_cache
            )
            self._fb_fp_mtime, self._fb_fp_cache = _read_json_if_changed(
                config.FINGERPRINTS_FILE, self._fb_fp_mtime, self._fb_fp_cache
            )
            self._refresh_fallback_history()

        return self._assemble_from_fallback(live, now)

    def _refresh_fallback_history(self) -> None:
        try:
            st = config.TASK_HISTORY_FILE.stat()
        except OSError:
            return
        if st.st_mtime_ns == self._fb_history_mtime and self._fb_history_summary is not None:
            return
        try:
            raw = config.TASK_HISTORY_FILE.read_text(encoding="utf-8")
            if not raw.strip():
                return
            data = json.loads(raw)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return
        convs = data.get("conversations")
        if not isinstance(convs, dict):
            return

        compact: dict[str, dict[str, Any]] = {}
        for cid, conv in convs.items():
            if not isinstance(conv, dict):
                continue
            turns = conv.get("turns") or []
            lt = turns[-1] if isinstance(turns, list) and turns else None
            compact[cid] = {
                "conversationId": cid,
                "title": str(conv.get("title") or cid[:8]),
                "engine": str(conv.get("engine") or "AGY").upper(),
                "workspaceLabel": str(conv.get("workspaceLabel") or ""),
                "parentConversationId": str(conv.get("parentConversationId") or ""),
                "subagentRole": str(conv.get("subagentRole") or ""),
                "updatedAtMs": _safe_int(conv.get("updatedAtMs"), 0),
                "lastTurn": _extract_compact_turn(lt) if isinstance(lt, dict) else None,
            }

        self._fb_history_mtime = st.st_mtime_ns
        self._fb_history_summary = {
            "updatedAtMs": _safe_int(data.get("updatedAtMs"), 0),
            "conversations": compact,
        }

    def _assemble_from_fallback(
        self, live: dict[str, Any] | None, now_ms: int
    ) -> TelemetrySnapshot:
        snap = TelemetrySnapshot(timestamp_ms=now_ms)
        _apply_live_hook(snap, live)
        snap.quotas = _parse_fallback_quotas(self._fb_quota_cache)
        snap.unacked_fingerprints = _count_unacked_fingerprints(self._fb_fp_cache)

        history = self._fb_history_summary
        if history:
            convs = history.get("conversations") or {}
            _populate_fallback_parallel(snap, convs, now_ms)
            target = _select_target_conversation(
                convs, snap.hook_conversation_id, snap.hook_timestamp_ms, now_ms
            )
            if target:
                _apply_fallback_conversation(snap, target)

        if (not snap.model_label or snap.model_label == "--") and snap.hook_model_name:
            snap.model_label = snap.hook_model_name
            snap.exact_model_id = snap.hook_model_name

        latest_ms = max(
            snap.hook_timestamp_ms,
            _safe_int((self._fb_quota_cache or {}).get("updatedAtMs"), 0),
            _safe_int((history or {}).get("updatedAtMs"), 0),
        )
        snap.source_available = latest_ms > 0 and (
            now_ms - latest_ms < int(config.STALE_TELEMETRY_SEC * 1000) * 15
        )
        return snap


def _pick_freshest_live(
    a: dict[str, Any] | None, b: dict[str, Any] | None
) -> dict[str, Any] | None:
    if a is None:
        return b
    if b is None:
        return a
    return a if _safe_int(a.get("timestampMs"), 0) >= _safe_int(b.get("timestampMs"), 0) else b


def _apply_live_hook(snap: TelemetrySnapshot, live: dict[str, Any] | None) -> None:
    if not live:
        return
    snap.hook_event = str(live.get("eventType") or "")
    snap.hook_timestamp_ms = _safe_int(live.get("timestampMs"), 0)
    snap.hook_conversation_id = str(live.get("conversationId") or "")
    snap.hook_model_name = str(live.get("modelName") or "")
    snap.hook_tool_name = str(live.get("toolName") or "")
    snap.hook_fully_idle = live.get("fullyIdle") if isinstance(live.get("fullyIdle"), bool) else None


def _assemble_from_standalone(
    data: dict[str, Any], live: dict[str, Any] | None, now_ms: int
) -> TelemetrySnapshot:
    snap = TelemetrySnapshot(timestamp_ms=now_ms, source_available=True)
    _apply_live_hook(snap, live)

    snap.active_conversation_id = str(data.get("activeConversationId") or snap.hook_conversation_id)
    snap.active_title = str(data.get("activeTitle") or "等待会话")
    snap.workspace_label = str(data.get("workspaceLabel") or "")
    snap.is_running = bool(data.get("isRunning"))

    m = data.get("activeMetrics") if isinstance(data.get("activeMetrics"), dict) else {}
    snap.model_label = str(m.get("modelLabel") or snap.hook_model_name or "--")
    snap.exact_model_id = str(m.get("exactModelId") or snap.hook_model_name or "")
    snap.response_model = str(m.get("responseModel") or "")
    snap.turn_id = str(m.get("turnId") or "")
    snap.streaming_tps = _safe_float(m.get("streamingTps"), 0.0)
    snap.effective_tps = _safe_float(m.get("effectiveTps"), 0.0)
    snap.ttft_sec = _safe_float(m.get("ttftSec"), 0.0)
    snap.total_sec = _safe_float(m.get("totalSec"), 0.0)
    snap.cache_hit_rate = _safe_float(m.get("cacheHitRate"), 0.0)
    snap.context_used = _safe_int(m.get("contextUsed"), 0)
    snap.max_context = _safe_int(m.get("maxContext"), 0)
    snap.output_tokens = _safe_int(m.get("outputTokens"), 0)
    snap.total_tokens = _safe_int(m.get("totalTokens"), 0)
    snap.retries = _safe_int(m.get("retries"), 0)
    snap.rate_limit_retries = _safe_int(m.get("rateLimitRetries"), 0)
    snap.has_route_mismatch = bool(m.get("hasRouteMismatch"))

    # Gemini 5h & weekly quota from native RetrieveUserQuotaSummary
    q = (data.get("quotas") or {}).get("gemini")
    if isinstance(q, dict):
        snap.quotas["gemini"] = QuotaPoolSnapshot(
            pool_key="gemini",
            label="Gemini",
            five_hour_pct=_safe_opt_float(q.get("fiveHourPct")),
            five_hour_reset=q.get("fiveHourReset"),
            weekly_pct=_safe_opt_float(q.get("weeklyPct")),
            weekly_reset=q.get("weeklyReset"),
        )

    # Reconcile parallel tasks with real-time hook state
    hook_age_sec = (now_ms - snap.hook_timestamp_ms) / 1000.0 if snap.hook_timestamp_ms > 0 else 9999.0
    raw_tasks = data.get("parallelTasks") if isinstance(data.get("parallelTasks"), list) else []
    running_roots = 0
    running_subs = 0
    items: list[ParallelTaskItem] = []

    for row in raw_tasks:
        if not isinstance(row, dict):
            continue
        cid = str(row.get("conversationId") or "")
        is_run = bool(row.get("isRunning"))
        if cid and cid == snap.hook_conversation_id and hook_age_sec < 20.0:
            if snap.hook_event == "Stop":
                is_run = False
            elif snap.hook_event in ("PreInvocation", "PostToolUse"):
                is_run = True
        is_sub = bool(row.get("isSubagent"))
        if is_run:
            if is_sub:
                running_subs += 1
            else:
                running_roots += 1
        items.append(
            ParallelTaskItem(
                conversation_id=cid,
                title=str(row.get("title") or cid[:8]),
                engine=str(row.get("engine") or "AGY"),
                is_subagent=is_sub,
                subagent_role=str(row.get("subagentRole") or ""),
                is_running=is_run,
                status="RUNNING" if is_run else "DONE",
                model_short=_shorten_model(str(row.get("modelLabel") or "Gemini")),
                age_sec=_safe_int(row.get("ageSec"), 0),
                elapsed_sec=_safe_float(row.get("elapsedSec"), 0.0),
                step_count=_safe_int(row.get("stepCount"), 1),
            )
        )

    snap.active_sessions_count = running_roots
    snap.active_subagents_count = running_subs
    snap.parallel_tasks = items[: config.MAX_PARALLEL_DISPLAY]
    return snap


def _populate_fallback_parallel(
    snap: TelemetrySnapshot, convs: dict[str, dict[str, Any]], now_ms: int
) -> None:
    hook_age_sec = (now_ms - snap.hook_timestamp_ms) / 1000.0 if snap.hook_timestamp_ms > 0 else 9999.0
    hook_cid = snap.hook_conversation_id
    running_roots = 0
    running_subs = 0
    running_codex = 0
    items: list[ParallelTaskItem] = []

    for conv_id, conv in convs.items():
        updated_ms = conv.get("updatedAtMs", 0)
        age_sec = max(0, int((now_ms - updated_ms) / 1000)) if updated_ms > 0 else 999_999
        lt = conv.get("lastTurn") or {}
        is_running = bool(lt.get("isRunning")) and age_sec <= config.ACTIVE_TASK_RECENT_SEC
        if conv_id == hook_cid and hook_age_sec < 25.0:
            if snap.hook_event == "Stop":
                is_running = False
            elif snap.hook_event in ("PreInvocation", "PostToolUse"):
                is_running = True
                age_sec = min(age_sec, int(hook_age_sec))
        engine = conv.get("engine", "AGY")
        is_sub = bool(conv.get("parentConversationId"))
        if is_running:
            if engine == "CODEX":
                running_codex += 1
            elif is_sub:
                running_subs += 1
            else:
                running_roots += 1
        if is_running or age_sec <= config.RECENT_TASK_WINDOW_SEC:
            role = conv.get("subagentRole", "")
            items.append(
                ParallelTaskItem(
                    conversation_id=conv_id,
                    title=role if (is_sub and role) else conv.get("title", conv_id[:8]),
                    engine=engine,
                    is_subagent=is_sub,
                    subagent_role=role,
                    is_running=is_running,
                    status="RUNNING" if is_running else str(lt.get("status") or "DONE"),
                    model_short=_shorten_model(str(lt.get("modelLabel") or "")),
                    age_sec=age_sec,
                    elapsed_sec=_safe_float(lt.get("totalSec"), 0.0),
                    step_count=_safe_int(lt.get("stepCount"), 1),
                )
            )

    items.sort(key=lambda x: (0 if x.is_running else 1, 1 if x.is_subagent else 0, x.age_sec))
    snap.active_sessions_count = running_roots
    snap.active_subagents_count = running_subs
    snap.running_codex_count = running_codex
    snap.parallel_tasks = items[: config.MAX_PARALLEL_DISPLAY]


def _extract_compact_turn(turn: dict[str, Any]) -> dict[str, Any]:
    return {
        "turnId": str(turn.get("turnId") or ""),
        "stepCount": _safe_int(turn.get("stepCount"), 1),
        "isRunning": bool(turn.get("isRunning")),
        "status": str(turn.get("status") or ""),
        "modelLabel": str(turn.get("modelLabel") or turn.get("exactModelId") or "--"),
        "exactModelId": str(turn.get("exactModelId") or ""),
        "responseModel": str(turn.get("responseModel") or ""),
        "quotaGroupKey": str(turn.get("quotaGroupKey") or "gemini"),
        "streamingTps": _safe_float(turn.get("streamingTps"), 0.0),
        "effectiveTps": _safe_float(turn.get("effectiveTps"), 0.0),
        "ttftSec": _safe_float(turn.get("ttftSec"), 0.0),
        "totalSec": _safe_float(turn.get("totalSec"), 0.0),
        "cacheHitRate": _safe_float(turn.get("cacheHitRate"), 0.0),
        "contextUsed": _safe_int(turn.get("contextUsed"), 0),
        "maxContext": _safe_int(turn.get("maxContext"), 0),
        "outputTokens": _safe_int(turn.get("outputTokens"), 0),
        "totalTokens": _safe_int(turn.get("totalTokens"), 0),
        "retries": _safe_int(turn.get("retries"), 0),
        "rateLimitRetries": _safe_int(turn.get("rateLimitRetries"), 0),
        "hasRouteMismatch": bool(turn.get("hasRouteMismatch")),
    }


def _select_target_conversation(
    conversations: dict[str, dict[str, Any]], hook_conv_id: str, hook_ts_ms: int, now_ms: int
) -> dict[str, Any] | None:
    if not conversations:
        return None
    if hook_conv_id and hook_conv_id in conversations and (now_ms - hook_ts_ms) < 300_000:
        return conversations[hook_conv_id]
    cutoff = now_ms - int(config.ACTIVE_TASK_RECENT_SEC * 1000)
    running_roots = [
        c for c in conversations.values()
        if not c.get("parentConversationId") and (c.get("lastTurn") or {}).get("isRunning") and c.get("updatedAtMs", 0) >= cutoff
    ]
    if running_roots:
        return max(running_roots, key=lambda c: c.get("updatedAtMs", 0))
    roots = [c for c in conversations.values() if not c.get("parentConversationId")]
    pool = roots if roots else list(conversations.values())
    return max(pool, key=lambda c: c.get("updatedAtMs", 0))


def _apply_fallback_conversation(snap: TelemetrySnapshot, conv: dict[str, Any]) -> None:
    snap.active_conversation_id = conv.get("conversationId", "")
    snap.active_title = conv.get("title", "等待会话")
    snap.workspace_label = conv.get("workspaceLabel", "")
    lt = conv.get("lastTurn")
    if not isinstance(lt, dict):
        return
    snap.turn_id = lt["turnId"]
    snap.is_running = lt["isRunning"]
    snap.turn_status = lt["status"]
    snap.model_label = lt["modelLabel"]
    snap.exact_model_id = lt["exactModelId"]
    snap.response_model = lt["responseModel"]
    snap.quota_group_key = lt["quotaGroupKey"]
    snap.streaming_tps = lt["streamingTps"]
    snap.effective_tps = lt["effectiveTps"]
    snap.ttft_sec = lt["ttftSec"]
    snap.total_sec = lt["totalSec"]
    snap.cache_hit_rate = lt["cacheHitRate"]
    snap.context_used = lt["contextUsed"]
    snap.max_context = lt["maxContext"]
    snap.output_tokens = lt["outputTokens"]
    snap.total_tokens = lt["totalTokens"]
    snap.retries = lt["retries"]
    snap.rate_limit_retries = lt["rateLimitRetries"]
    snap.has_route_mismatch = lt["hasRouteMismatch"]


def _parse_fallback_quotas(quota_data: dict[str, Any] | None) -> dict[str, QuotaPoolSnapshot]:
    result: dict[str, QuotaPoolSnapshot] = {}
    pools = (quota_data or {}).get("pools")
    if not isinstance(pools, dict):
        return result
    for key, label in config.QUOTA_POOL_LABELS.items():
        p = pools.get(key)
        if not isinstance(p, dict):
            continue
        five = p.get("fiveHour") or {}
        weekly = p.get("weekly") or {}
        result[key] = QuotaPoolSnapshot(
            pool_key=key,
            label=label,
            five_hour_pct=_safe_opt_float(five.get("lastRemainingPct")),
            five_hour_reset=five.get("resetTime"),
            weekly_pct=_safe_opt_float(weekly.get("lastRemainingPct")),
            weekly_reset=weekly.get("resetTime"),
        )
    return result


def _count_unacked_fingerprints(fp_data: dict[str, Any] | None) -> int:
    events = (fp_data or {}).get("events")
    if not isinstance(events, list):
        return 0
    return sum(1 for e in events if isinstance(e, dict) and not e.get("acknowledged"))
