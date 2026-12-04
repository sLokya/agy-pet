"""Public facade map for pet_core."""

from pet_core.prefs_store import load_prefs, save_prefs
from pet_core.schema import (
    AlertItem,
    CompletionEvent,
    FloatingCaption,
    ParallelTaskItem,
    PetPrefs,
    PetState,
    PetViewModel,
    PixelParticle,
    QuotaPoolSnapshot,
    TelemetrySnapshot,
)
from pet_core.sprite_loader import SkinPack, list_available_skins, load_skin_pack
from pet_core.state_machine import PetStateMachine
from pet_core.telemetry_reader import TelemetryReader
from pet_core.win_focus import focus_antigravity_window, is_pid_alive

__all__ = [
    "AlertItem",
    "CompletionEvent",
    "FloatingCaption",
    "ParallelTaskItem",
    "PetPrefs",
    "PetState",
    "PetStateMachine",
    "PetViewModel",
    "PixelParticle",
    "QuotaPoolSnapshot",
    "SkinPack",
    "TelemetryReader",
    "TelemetrySnapshot",
    "focus_antigravity_window",
    "is_pid_alive",
    "list_available_skins",
    "load_prefs",
    "load_skin_pack",
    "save_prefs",
]
