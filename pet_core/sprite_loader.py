"""Swappable skin discovery and multi-frame sprite path resolver (framework-agnostic)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import config
from pet_core.schema import PetState


@dataclass(frozen=True)
class SkinPack:
    skin_id: str
    display_name: str
    root_dir: Path
    sprite_paths: dict[PetState, Path]
    sprite_frames: dict[PetState, list[Path]] = field(default_factory=dict)
    frame_intervals_ms: dict[PetState, int] = field(default_factory=dict)
    reactions: dict[str, Path] = field(default_factory=dict)
    idle_actions: dict[str, Path] = field(default_factory=dict)
    idle_action_frames: dict[str, list[Path]] = field(default_factory=dict)
    transitions: dict[str, Path] = field(default_factory=dict)


def list_available_skins(skins_root: Path | None = None) -> list[SkinPack]:
    """Scan skins directory for valid skin.json packs."""
    root = skins_root or config.SKINS_DIR
    if not root.exists():
        return []

    packs: list[SkinPack] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        pack = load_skin_pack(child.name, root)
        if pack is not None:
            packs.append(pack)
    return packs


def load_skin_pack(skin_id: str, skins_root: Path | None = None) -> SkinPack | None:
    """Load a single skin pack by folder id; supports single PNG or frame list per state."""
    root = skins_root or config.SKINS_DIR
    skin_dir = root / skin_id
    meta_path = skin_dir / "skin.json"
    if not meta_path.exists():
        return None

    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    states_map = meta.get("states") if isinstance(meta.get("states"), dict) else {}
    raw_intervals = meta.get("frameIntervalMs") if isinstance(meta.get("frameIntervalMs"), dict) else {}

    idle_raw = states_map.get("idle") or "idle.png"
    idle_first = idle_raw[0] if isinstance(idle_raw, list) and idle_raw else str(idle_raw)
    idle_path = skin_dir / idle_first
    if not idle_path.exists():
        return None

    resolved_primary: dict[PetState, Path] = {}
    resolved_frames: dict[PetState, list[Path]] = {}
    intervals: dict[PetState, int] = {}

    for st in PetState:
        entry = states_map.get(st.value)
        frame_paths: list[Path] = []
        if isinstance(entry, list):
            for fname in entry:
                p = skin_dir / str(fname)
                if p.exists():
                    frame_paths.append(p)
        elif isinstance(entry, str):
            p = skin_dir / entry
            if p.exists():
                frame_paths.append(p)
        else:
            p = skin_dir / f"{st.value}.png"
            if p.exists():
                frame_paths.append(p)

        if not frame_paths:
            frame_paths = [idle_path]

        resolved_frames[st] = frame_paths
        resolved_primary[st] = frame_paths[0]

        iv = raw_intervals.get(st.value)
        intervals[st] = int(iv) if isinstance(iv, (int, float)) and iv >= 50 else 180

    raw_reactions = meta.get("reactions") if isinstance(meta.get("reactions"), dict) else {}
    reactions: dict[str, Path] = {}
    for rkey, rfile in raw_reactions.items():
        rp = skin_dir / str(rfile)
        if rp.exists():
            reactions[str(rkey)] = rp

    raw_idle = meta.get("idleActions") if isinstance(meta.get("idleActions"), dict) else {}
    idle_actions: dict[str, Path] = {}
    idle_action_frames: dict[str, list[Path]] = {}
    for ikey, ifile in raw_idle.items():
        frames_list: list[Path] = []
        if isinstance(ifile, list):
            for fname in ifile:
                ip = skin_dir / str(fname)
                if ip.exists():
                    frames_list.append(ip)
        elif isinstance(ifile, str):
            ip = skin_dir / ifile
            if ip.exists():
                frames_list.append(ip)
        if frames_list:
            idle_actions[str(ikey)] = frames_list[0]
            idle_action_frames[str(ikey)] = frames_list

    raw_trans = meta.get("transitions") if isinstance(meta.get("transitions"), dict) else {}
    transitions: dict[str, Path] = {}
    for tkey, tfile in raw_trans.items():
        tp = skin_dir / str(tfile)
        if tp.exists():
            transitions[str(tkey)] = tp

    return SkinPack(
        skin_id=skin_id,
        display_name=str(meta.get("name") or skin_id),
        root_dir=skin_dir,
        sprite_paths=resolved_primary,
        sprite_frames=resolved_frames,
        frame_intervals_ms=intervals,
        reactions=reactions,
        idle_actions=idle_actions,
        idle_action_frames=idle_action_frames,
        transitions=transitions,
    )
