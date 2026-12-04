"""Pure data contracts for Agy-Pet core & UI layers (no Qt, no I/O)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class PetState(str, Enum):
    IDLE = "idle"
    THINKING = "thinking"
    TOOL_RUNNING = "tool_running"
    DONE = "done"
    ALERT = "alert"
    SLEEPING = "sleeping"


@dataclass(frozen=True)
class QuotaPoolSnapshot:
    pool_key: str
    label: str
    five_hour_pct: float | None = None
    five_hour_reset: str | None = None
    weekly_pct: float | None = None
    weekly_reset: str | None = None


@dataclass(frozen=True)
class ParallelTaskItem:
    conversation_id: str
    title: str
    engine: str  # "AGY" | "CODEX"
    is_subagent: bool
    subagent_role: str
    is_running: bool
    status: str
    model_short: str
    age_sec: int
    elapsed_sec: float
    step_count: int = 1


@dataclass(frozen=True)
class AlertItem:
    alert_id: str
    severity: str  # "warn" | "error"
    title: str
    detail: str


@dataclass(frozen=True)
class CompletionEvent:
    event_id: str
    conversation_id: str
    title: str
    model_label: str
    elapsed_sec: float
    output_tokens: int
    streaming_tps: float
    summary_text: str


@dataclass
class TelemetrySnapshot:
    timestamp_ms: int = 0
    source_available: bool = False

    # Real-time hook signals (millisecond latency)
    hook_event: str = ""
    hook_timestamp_ms: int = 0
    hook_conversation_id: str = ""
    hook_model_name: str = ""
    hook_tool_name: str = ""
    hook_fully_idle: bool | None = None

    # Active conversation & latest turn metrics
    active_conversation_id: str = ""
    active_title: str = "等待会话"
    workspace_label: str = ""
    model_label: str = "--"
    exact_model_id: str = ""
    response_model: str = ""
    quota_group_key: str = "gemini"

    is_running: bool = False
    turn_status: str = ""
    turn_id: str = ""
    streaming_tps: float = 0.0
    effective_tps: float = 0.0
    ttft_sec: float = 0.0
    total_sec: float = 0.0
    cache_hit_rate: float = 0.0
    context_used: int = 0
    max_context: int = 0
    output_tokens: int = 0
    total_tokens: int = 0

    # Anomaly flags
    retries: int = 0
    rate_limit_retries: int = 0
    has_route_mismatch: bool = False
    has_cache_shock: bool = False
    has_cot_collapsed: bool = False

    # Parallel fleet & fingerprint summary
    active_sessions_count: int = 0
    active_subagents_count: int = 0
    running_codex_count: int = 0
    parallel_tasks: list[ParallelTaskItem] = field(default_factory=list)
    unacked_fingerprints: int = 0

    # Quota pools: "gemini", "3p", "codex"
    quotas: dict[str, QuotaPoolSnapshot] = field(default_factory=dict)


@dataclass
class PetViewModel:
    state: PetState = PetState.IDLE
    status_short: str = "待命"
    status_detail: str = "空闲就绪"

    # Compact single-row dock fields (status dots + framed Gemini 5h/weekly bars)
    running_total: int = 0
    parallel_summary: str = "待命"
    parallel_dots: list[str] = field(default_factory=list)  # "thinking"|"tool"|"subagent"|"codex"|"done"|"alert"|"idle"
    primary_quota_label: str = "5h"
    primary_quota_pct: float | None = None
    secondary_quota_label: str = "周"
    secondary_quota_pct: float | None = None

    pill_tps_text: str = "--"
    pill_quota_text: str = "5h --"
    pill_quota_pct: float | None = None
    unread_alerts: list[AlertItem] = field(default_factory=list)
    active_completion: CompletionEvent | None = None
    telemetry: TelemetrySnapshot = field(default_factory=TelemetrySnapshot)


@dataclass
class PixelParticle:
    kind: str  # "heart" | "star" | "spark" | "bang" | "anger"
    x: float
    y: float
    vx: float
    vy: float
    color_hex: str
    born_t: float
    life_sec: float
    size: int = 2


@dataclass
class FloatingCaption:
    text: str
    color_hex: str
    born_t: float
    life_sec: float = 1.55


@dataclass
class PetPrefs:
    x: int | None = None
    y: int | None = None
    always_on_top: bool = True
    locked: bool = False
    dnd: bool = False
    skin: str = "gemini-catgirl"
    follow_antigravity_exit: bool = True
    bubble_auto_hide_sec: int = 10  # 0 = click-to-dismiss only
    allow_wander: bool = True
