"""Centralized configuration for Agy-Pet desktop telemetry companion."""

from pathlib import Path

APP_NAME = "Agy-Pet"
APP_ROOT = Path(__file__).resolve().parent
SKINS_DIR = APP_ROOT / "skins"
DEFAULT_SKIN = "gemini-catgirl"

# Native Agy-Pet standalone telemetry files (written by bundled hooks & sidecar sampler)
AGY_SCRATCH_DIR = Path.home() / ".gemini" / "antigravity" / "scratch"
PET_LIVE_STATE_FILE = AGY_SCRATCH_DIR / "agy_pet_live_state.json"
PET_SNAPSHOT_FILE = AGY_SCRATCH_DIR / "agy_pet_snapshot.json"

# Optional fallback files when running without the bundled sidecar (if agy-telemetry is present)
LIVE_STATE_FILE = AGY_SCRATCH_DIR / "telemetry_live_state.json"
QUOTA_CALIBRATION_FILE = AGY_SCRATCH_DIR / "telemetry_quota_calibration.json"
TASK_HISTORY_FILE = AGY_SCRATCH_DIR / "telemetry_task_history.json"
FINGERPRINTS_FILE = AGY_SCRATCH_DIR / "telemetry_fingerprints.json"

# Pet local persistence & single-instance lock
PET_PREFS_FILE = AGY_SCRATCH_DIR / "agy_pet_prefs.json"
PET_LOCK_NAME = "agy_pet_single_instance_v1"

# Polling intervals (milliseconds)
FAST_POLL_MS = 350
SLOW_POLL_MS = 2000
ANIMATION_TICK_MS = 45
PARENT_CHECK_MS = 2000
SINGLE_CLICK_DELAY_MS = 220

# State machine thresholds (seconds / percent)
HOOK_RUNNING_TTL_SEC = 90.0
HOOK_POST_TOOL_TTL_SEC = 18.0
DONE_CELEBRATE_SEC = 8.0
DONE_PARALLEL_CHEER_SEC = 3.5
TASK_NOTIFY_MIN_SEC = 15.0
TASK_NOTIFY_MIN_STEPS = 3
BUBBLE_DISMISS_OPTIONS = (0, 5, 10, 20)  # 0 = click-to-dismiss only
DEFAULT_BUBBLE_AUTO_HIDE_SEC = 10
SLEEP_AFTER_IDLE_SEC = 600.0
LOW_QUOTA_THRESHOLD_PCT = 20.0
ACTIVE_TASK_RECENT_SEC = 180.0
RECENT_TASK_WINDOW_SEC = 600.0
MAX_PARALLEL_DISPLAY = 5
STALE_TELEMETRY_SEC = 120.0

# UI sizing & layout (ultra-slim 10px bottom dock + split hover delay)
SPRITE_CANVAS_SIZE = 128
TOP_FX_HEADROOM = 28
PILL_WIDTH = 104
PILL_HEIGHT = 10
WINDOW_PADDING = 8
EDGE_SNAP_DISTANCE = 18
HOVER_OPEN_BODY_DELAY_MS = 500
HOVER_CLOSE_DELAY_MS = 280

# Windows window focus matching
ANTIGRAVITY_EXE_NAMES = ("antigravity.exe",)
ANTIGRAVITY_WINDOW_KEYWORDS = ("Antigravity",)

# Gemini-chan dreamy pastel midnight palette
COLORS = {
    "bg_dark": "#151328",
    "bg_card": "#1B1833",
    "bg_subtle": "#252145",
    "border_primary": "#8B9CF7",
    "border_gold": "#F4D078",
    "text_primary": "#F3F1FF",
    "text_muted": "#A9A4CC",
    "accent_periwinkle": "#8B9CF7",
    "accent_lavender": "#C49BFF",
    "accent_pink": "#F48FB1",
    "accent_gold": "#FBBF24",
    "accent_cyan": "#67E8F9",
    "accent_codex": "#4ADE80",
    "status_ok": "#7DD3FC",
    "status_warn": "#FBBF24",
    "status_error": "#FB7185",
}

QUOTA_POOL_LABELS = {
    "gemini": "Gemini",
    "3p": "Claude/GPT",
    "codex": "Codex",
}
