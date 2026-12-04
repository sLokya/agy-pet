"""Generate rich 6-12 frame local pixel animations for all states, idle actions, and transitions."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw

from pixel_anim_ops import (
    TOOL_LEFT_HAND,
    TOOL_RIGHT_HAND,
    draw_blink_eyes,
    draw_pixel_fx,
    extract_hand_mask,
    glance_eyes,
    recoil_keyboard,
    shear_tail,
    shift_isolated_box,
    shift_masked_region,
    twitch_ear_tip,
)


def _build_stand_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "idle.png").convert("RGBA")
    tail_box = (42, 178, 96, 234)
    ahoge_box = (118, 6, 152, 34)
    left_ear = (82, 18, 114, 52)
    right_ear = (154, 16, 186, 48)

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx in range(12):
        fr = base.copy()
        phase = idx / 12.0 * math.tau
        shear_tail(base, fr, tail_box, "left", math.sin(phase) * 5.0)
        ahx = int(round(math.sin(phase) * 2.0))
        if ahx:
            shift_isolated_box(base, fr, ahoge_box, ahx, 0)
        if idx == 3:
            twitch_ear_tip(base, fr, left_ear, -2.0, 3.0)
        elif idx == 9:
            twitch_ear_tip(base, fr, right_ear, 2.0, 3.0)
        if idx == 6:
            draw_blink_eyes(fr)
        if idx in (2, 3):
            draw_pixel_fx(fr, sparks=[(174 + (idx - 2) * 3, 50 - (idx - 2) * 2, (103, 232, 249, 225))])
        name = f"stand_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_ponder_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "thinking.png").convert("RGBA")
    tail_box = (40, 176, 88, 244)
    ahoge_box = (102, 8, 134, 34)
    chin_hand_box = (136, 98, 158, 128)
    star_box = (186, 46, 218, 78)
    right_ear = (136, 14, 166, 46)
    eye_boxes = ((98, 79, 121, 93), (138, 76, 156, 90))
    hand_mask = extract_hand_mask(base, chin_hand_box)

    hand_dys = (0, -2, 0, -2, 0, 1, 2, 1)
    star_dys = (-3, -2, 0, 2, 3, 2, 0, -2)

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx in range(8):
        fr = base.copy()
        phase = idx / 8.0 * math.tau
        shear_tail(base, fr, tail_box, "left", math.sin(phase) * 4.5)
        ahx = int(round(math.sin(phase) * 2.0))
        if ahx:
            shift_isolated_box(base, fr, ahoge_box, ahx, 0)
        if hand_dys[idx]:
            shift_masked_region(base, fr, chin_hand_box, hand_mask, 0, hand_dys[idx])
        if star_dys[idx]:
            shift_isolated_box(base, fr, star_box, 0, star_dys[idx])
        if idx in (2, 3, 4, 5):
            glance_eyes(base, fr, eye_boxes, dx=2, dy=-1)
        if idx == 4:
            twitch_ear_tip(base, fr, right_ear, 2.0, 2.5)
        name = f"ponder_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_sit_chill_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    """Permanent IDLE rest animation (12f awake seated breathing, blinking, tail tip wag, ear twitch)."""
    base = Image.open(skin_dir / "sit_chill.png").convert("RGBA")
    tail_tip = (106, 196, 148, 244)
    ahoge_box = (116, 8, 150, 34)
    left_ear = (68, 22, 102, 56)
    right_ear = (158, 22, 190, 56)

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx in range(12):
        fr = base.copy()
        phase = idx / 12.0 * math.tau
        dy = 1 if math.sin(phase) > 0.35 else 0
        if dy:
            upper = base.crop((0, 0, 256, 150))
            fr.paste(Image.new("RGBA", (256, 150), (0, 0, 0, 0)), (0, 0))
            fr.alpha_composite(upper, (0, dy))
        shear_tail(base, fr, tail_tip, "right", math.sin(phase) * 3.5)
        ahx = int(round(math.sin(phase) * 1.5))
        if ahx:
            shift_isolated_box(base, fr, ahoge_box, ahx, dy)
        if idx == 3:
            twitch_ear_tip(base, fr, left_ear, -2.0, 2.5)
        elif idx == 9:
            twitch_ear_tip(base, fr, right_ear, 2.0, 2.5)
        if idx == 6:
            draw_blink_eyes(fr, eye_ranges=((100, 124), (142, 164)), y_top=86 + dy, y_bot=108 + dy, y_arc=97 + dy)
        if idx in (2, 3):
            draw_pixel_fx(fr, sparks=[(174 + (idx - 2) * 3, 58 - (idx - 2) * 2 + dy, (103, 232, 249, 220))])
        name = f"sit_chill_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)

    drowsy = base.copy()
    draw_blink_eyes(
        drowsy,
        eye_ranges=((100, 124), (142, 164)),
        y_top=86,
        y_bot=108,
        y_arc=96,
        half_closed=True,
    )
    drowsy.save(skin_dir / "trans_drowsy.png")
    return names, frames


def _build_tool_thinking_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    """Calm occasional keyboard tap for THINKING state (same pose as TOOL_RUNNING; pairs with ? halo)."""
    base = Image.open(skin_dir / "tool_running.png").convert("RGBA")
    left_mask = extract_hand_mask(base, TOOL_LEFT_HAND)
    right_mask = extract_hand_mask(base, TOOL_RIGHT_HAND)
    tail_box = (182, 174, 236, 234)
    right_ear = (144, 16, 172, 48)

    specs = [
        ((0, -1), (0, -1), 0, -2.5, []),
        ((0, 0), (0, -1), 0, -1.5, []),
        ((0, 4), (0, -1), 1, 0.5, [(58, 152, (103, 232, 249, 195))]),
        ((0, -1), (0, 0), 0, 2.5, []),
        ((0, -1), (0, -1), 0, 3.0, []),
        ((0, 0), (0, 0), 0, 1.5, []),
        ((0, -1), (-1, 3), 1, -0.5, [(78, 158, (196, 155, 255, 195))]),
        ((0, -1), (0, -1), 0, -2.0, []),
    ]
    names: list[str] = []
    frames: list[Image.Image] = []
    for idx, ((ldx, ldy), (rdx, rdy), krec, wag, keys) in enumerate(specs):
        fr = base.copy()
        shear_tail(base, fr, tail_box, "right", wag)
        recoil_keyboard(base, fr, krec)
        shift_masked_region(base, fr, TOOL_LEFT_HAND, left_mask, ldx, ldy)
        shift_masked_region(base, fr, TOOL_RIGHT_HAND, right_mask, rdx, rdy)
        if idx == 5:
            twitch_ear_tip(base, fr, right_ear, 1.5, 2.0)
        if keys:
            draw_pixel_fx(fr, keys=keys)
        name = f"tool_thinking_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_tool_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "tool_running.png").convert("RGBA")
    left_mask = extract_hand_mask(base, TOOL_LEFT_HAND)
    right_mask = extract_hand_mask(base, TOOL_RIGHT_HAND)
    tail_box = (182, 174, 236, 234)
    right_ear = (144, 16, 172, 48)

    specs = [
        ((0, 6), (0, -3), 2, -4.5, [(58, 152, (103, 232, 249, 225))], [(56, 134, (103, 232, 249, 240))], [(44, 128, (103, 232, 249, 210))]),
        ((0, -3), (0, 2), 0, -2.0, [(68, 156, (167, 139, 250, 180))], [], [(46, 120, (196, 155, 255, 200))]),
        ((0, -3), (-1, 5), 2, 2.5, [(82, 160, (196, 155, 255, 230))], [(86, 130, (244, 208, 120, 240))], [(62, 126, (244, 208, 120, 220))]),
        ((0, 4), (0, -2), 1, 4.5, [(52, 150, (103, 232, 249, 220))], [], [(64, 118, (103, 232, 249, 185))]),
        ((0, -2), (-1, 5), 1, 3.0, [(76, 158, (244, 143, 177, 215))], [(52, 136, (244, 143, 177, 220))], [(72, 124, (196, 155, 255, 215))]),
        ((0, 6), (-1, 4), 2, -1.0, [(58, 152, (103, 232, 249, 235)), (80, 160, (244, 208, 120, 220))], [(70, 126, (244, 208, 120, 240))], [(50, 122, (103, 232, 249, 230))]),
        ((0, -3), (0, -2), 0, -4.0, [(64, 154, (103, 232, 249, 150))], [], [(52, 114, (244, 143, 177, 175))]),
        ((0, 3), (0, 1), 1, -2.5, [(72, 156, (167, 139, 250, 195))], [(82, 134, (103, 232, 249, 215))], [(68, 120, (244, 208, 120, 185))]),
    ]

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx, ((ldx, ldy), (rdx, rdy), krec, wag, keys, sparks, bits) in enumerate(specs):
        fr = base.copy()
        shear_tail(base, fr, tail_box, "right", wag)
        recoil_keyboard(base, fr, krec)
        shift_masked_region(base, fr, TOOL_LEFT_HAND, left_mask, ldx, ldy)
        shift_masked_region(base, fr, TOOL_RIGHT_HAND, right_mask, rdx, rdy)
        if idx == 4:
            twitch_ear_tip(base, fr, right_ear, 1.5, 2.5)
        draw_pixel_fx(fr, sparks=sparks, keys=keys, bits=bits)
        name = f"tool_running_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_done_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "done.png").convert("RGBA")
    tail_box = (44, 174, 92, 238)
    peace_hand = (170, 90, 196, 130)
    left_hand = (64, 126, 92, 148)
    left_spark = (34, 46, 62, 86)
    right_spark = (194, 38, 226, 80)
    left_ear = (76, 18, 108, 52)
    peace_mask = extract_hand_mask(base, peace_hand)
    left_mask = extract_hand_mask(base, left_hand)

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx in range(8):
        fr = base.copy()
        phase = idx / 8.0 * math.tau
        shear_tail(base, fr, tail_box, "left", math.sin(phase * 2) * 6.0)
        px = int(round(math.sin(phase) * 3.5))
        py = int(round(-abs(math.cos(phase)) * 4.5))
        ly = int(round(math.sin(phase) * 3.0))
        shift_masked_region(base, fr, peace_hand, peace_mask, px, py)
        shift_masked_region(base, fr, left_hand, left_mask, 0, ly)
        shift_isolated_box(base, fr, left_spark, 0, int(round(math.sin(phase) * 3.0)))
        shift_isolated_box(base, fr, right_spark, 0, int(round(-math.sin(phase) * 3.0)))
        if idx in (1, 5):
            twitch_ear_tip(base, fr, left_ear, -2.0, 2.5)
        name = f"done_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_alert_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "alert.png").convert("RGBA")
    tail_box = (48, 176, 90, 236)
    left_hand = (70, 102, 100, 132)
    right_hand = (164, 102, 194, 132)
    sweat_box = (38, 40, 64, 80)
    bang_box = (190, 34, 218, 76)
    left_ear = (66, 30, 104, 60)
    right_ear = (158, 30, 198, 60)
    left_mask = extract_hand_mask(base, left_hand)
    right_mask = extract_hand_mask(base, right_hand)

    specs = [
        (-3.5, (-2, -3), (2, 2), 0, 0, True),
        (3.5, (2, 2), (-2, -3), 3, -4, False),
        (-3.5, (-3, -2), (3, 1), 6, -1, False),
        (3.5, (1, 3), (-1, -4), 9, -5, True),
        (-3.0, (-2, -3), (2, 2), 12, -2, False),
        (3.0, (2, 1), (-2, -2), 14, -4, False),
    ]
    names: list[str] = []
    frames: list[Image.Image] = []
    for idx, (wag, (lx, ly), (rx, ry), swy, bgy, ear_twitch) in enumerate(specs):
        fr = base.copy()
        shear_tail(base, fr, tail_box, "left", wag)
        shift_masked_region(base, fr, left_hand, left_mask, lx, ly)
        shift_masked_region(base, fr, right_hand, right_mask, rx, ry)
        shift_isolated_box(base, fr, sweat_box, 0, swy)
        shift_isolated_box(base, fr, bang_box, 0, bgy)
        if ear_twitch:
            twitch_ear_tip(base, fr, left_ear, -2.0, 2.5)
            twitch_ear_tip(base, fr, right_ear, 2.0, 2.5)
        name = f"alert_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def _build_sleeping_frames(skin_dir: Path) -> tuple[list[str], list[Image.Image]]:
    base = Image.open(skin_dir / "sleeping.png").convert("RGBA")
    tail_box = (46, 180, 106, 244)
    right_ear = (150, 22, 184, 58)

    names: list[str] = []
    frames: list[Image.Image] = []
    for idx in range(8):
        fr = base.copy()
        phase = idx / 8.0 * math.tau
        dy = int(round((1.0 - math.cos(phase)) * 1.2))
        if dy > 0:
            upper = base.crop((0, 0, 256, 152))
            fr.paste(Image.new("RGBA", (256, 152), (0, 0, 0, 0)), (0, 0))
            fr.alpha_composite(upper, (0, dy))
        shear_tail(base, fr, tail_box, "left", math.sin(phase) * 3.0)
        if idx == 5:
            twitch_ear_tip(base, fr, right_ear, 1.5, 2.5)
        name = f"sleeping_{idx}.png"
        fr.save(skin_dir / name)
        names.append(name)
        frames.append(fr)
    return names, frames


def build_all_animations(skin_dir: Path, qa_preview_path: Path | None = None) -> None:
    for prefix in (
        "idle_",
        "sit_chill_",
        "stand_",
        "thinking_",
        "ponder_",
        "tool_thinking_",
        "tool_running_",
        "done_",
        "alert_",
        "sleeping_",
    ):
        for old in skin_dir.glob(f"{prefix}[0-9]*.png"):
            old.unlink(missing_ok=True)

    stand_names, _ = _build_stand_frames(skin_dir)
    ponder_names, _ = _build_ponder_frames(skin_dir)
    builders = {
        "idle": (_build_sit_chill_frames, 260),
        "thinking": (_build_tool_thinking_frames, 240),
        "tool_running": (_build_tool_frames, 155),
        "done": (_build_done_frames, 175),
        "alert": (_build_alert_frames, 145),
        "sleeping": (_build_sleeping_frames, 420),
    }

    meta_path = skin_dir / "skin.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.setdefault("states", {})
    meta.setdefault("frameIntervalMs", {})

    qa_rows: list[tuple[str, list[Image.Image]]] = []
    for state, (fn, interval_ms) in builders.items():
        names, frames = fn(skin_dir)
        meta["states"][state] = names
        meta["frameIntervalMs"][state] = interval_ms
        n = len(frames)
        sample = [frames[0], frames[n // 3], frames[(2 * n) // 3], frames[-1]]
        qa_rows.append((state, sample))

    meta["idleActions"] = {
        "walk_0": "idle_act_walk_0.png",
        "walk_1": "idle_act_walk_1.png",
        "walk_2": "idle_act_walk_2.png",
        "walk_3": "idle_act_walk_3.png",
        "look_around": "idle_act_look_around.png",
        "stretch": "idle_act_stretch.png",
        "play_star": "idle_act_play_star.png",
        "ponder": ponder_names,
        "stand": stand_names,
    }
    meta["transitions"] = {
        "stand_up": "trans_stand_up.png",
        "summon_kb": "trans_summon_kb.png",
        "drowsy": "trans_drowsy.png",
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if qa_preview_path is not None:
        cell = 160
        sheet = Image.new("RGBA", (cell * 4, cell * len(qa_rows)), (24, 22, 42, 255))
        d = ImageDraw.Draw(sheet)
        for r_idx, (st_name, sample) in enumerate(qa_rows):
            for c_idx, fr in enumerate(sample):
                small = fr.resize((cell, cell), Image.Resampling.NEAREST)
                sheet.alpha_composite(small, (c_idx * cell, r_idx * cell))
            d.text((6, r_idx * cell + 4), f"{st_name.upper()} ({len(meta['states'][st_name])}f)", fill=(244, 208, 120, 255))
        sheet.save(qa_preview_path)


if __name__ == "__main__":
    sdir = (
        Path(sys.argv[1])
        if len(sys.argv) >= 2
        else Path(__file__).resolve().parent.parent / "skins" / "gemini-catgirl"
    )
    prv = Path(sys.argv[2]) if len(sys.argv) >= 3 else None
    build_all_animations(sdir, prv)
    print(f"Built rich 6-12 frame animations for all 6 states in {sdir}")
