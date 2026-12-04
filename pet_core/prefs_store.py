"""Load and atomically persist user preferences for Agy-Pet."""

from __future__ import annotations

import json
from dataclasses import asdict

import config
from pet_core.schema import PetPrefs


def load_prefs() -> PetPrefs:
    """Read PetPrefs from disk, falling back to safe defaults on missing/corrupt file."""
    path = config.PET_PREFS_FILE
    if not path.exists():
        return PetPrefs(skin=config.DEFAULT_SKIN)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return PetPrefs(skin=config.DEFAULT_SKIN)
        raw_hide = data.get("bubble_auto_hide_sec", config.DEFAULT_BUBBLE_AUTO_HIDE_SEC)
        hide_sec = int(raw_hide) if isinstance(raw_hide, (int, float)) and raw_hide >= 0 else config.DEFAULT_BUBBLE_AUTO_HIDE_SEC
        return PetPrefs(
            x=data.get("x") if isinstance(data.get("x"), int) else None,
            y=data.get("y") if isinstance(data.get("y"), int) else None,
            always_on_top=bool(data.get("always_on_top", True)),
            locked=bool(data.get("locked", False)),
            dnd=bool(data.get("dnd", False)),
            skin=str(data.get("skin") or config.DEFAULT_SKIN),
            follow_antigravity_exit=bool(data.get("follow_antigravity_exit", True)),
            bubble_auto_hide_sec=hide_sec,
            allow_wander=bool(data.get("allow_wander", True)),
        )
    except (OSError, json.JSONDecodeError):
        return PetPrefs(skin=config.DEFAULT_SKIN)


def save_prefs(prefs: PetPrefs) -> None:
    """Atomically write PetPrefs JSON."""
    path = config.PET_PREFS_FILE
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(prefs), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass
