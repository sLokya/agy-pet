"""Bespoke 2-stage reaction sequence engine (head-pat, belly-poke, tail-pinch) + tactile spring physics."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass

from PySide6.QtCore import QRect

import config
from pet_core import FloatingCaption, PetState, PixelParticle


@dataclass(frozen=True)
class ClickReactionResult:
    zone: str
    open_panel_pin: bool = False
    open_alert_panel: bool = False
    wake_requested: bool = False


class InteractionEngine:
    """Drives true multi-stage bespoke reaction sprite sequences (head/belly/tail) + particles."""

    def __init__(self) -> None:
        self._particles: list[PixelParticle] = []
        self._caption: FloatingCaption | None = None

        self._head_combo_ts: list[float] = []
        self._tail_combo_ts: list[float] = []

        # Timed physics accents (gentle accompaniment to bespoke reaction poses!)
        self._squish_start = -10.0
        self._squish_strength = 0.0
        self._jump_start = -10.0
        self._jump_height = 0.0
        self._jump_dur = 0.30
        self._tilt_start = -10.0
        self._tilt_deg = 0.0
        self._shake_until = 0.0

        # Active multi-stage bespoke reaction timeline: list of (end_t, reaction_key, optional_caption)
        self._reaction_stages: list[tuple[float, str, str | None, str]] = []
        self._emitted_stage_caps: set[float] = set()

        # Fallback telemetry-pose override (e.g. wink DONE on hairclip tap)
        self._pose_override_state: PetState | None = None
        self._pose_override_until = 0.0

        self._turbo_until = 0.0
        self._spin_boost_until = 0.0
        self._line_idx = 0

    def _pick(self, lines: tuple[str, ...]) -> str:
        self._line_idx = (self._line_idx + 1) % 997
        return lines[self._line_idx % len(lines)]

    def trigger_press_squish(self, now_t: float | None = None) -> None:
        t = now_t if now_t is not None else time.monotonic()
        self._squish_start = t
        self._squish_strength = 0.07

    def trigger_landing_squish(self, now_t: float | None = None) -> None:
        t = now_t if now_t is not None else time.monotonic()
        self._squish_start = t
        self._squish_strength = 0.13

    def hit_test(
        self,
        px: int,
        py: int,
        state: PetState,
        sprite_x: int,
        sprite_y: int,
        dock_rect: QRect,
        alert_badge_rect: QRect | None,
        is_seated: bool = False,
    ) -> str:
        if dock_rect.adjusted(-4, -4, 4, 4).contains(px, py):
            return "dock"

        if alert_badge_rect is not None and alert_badge_rect.adjusted(-3, -3, 3, 3).contains(px, py):
            return "alert_badge"

        if state == PetState.THINKING and py < sprite_y + 10:
            return "question"

        rx = px - sprite_x
        ry = py - sprite_y
        size = config.SPRITE_CANVAS_SIZE
        if rx < -6 or rx > size + 6 or ry < -4 or ry > size + 4:
            return "none"

        if state == PetState.SLEEPING:
            return "sleeping_body" if ry >= 24 else "none"

        # Generous fluffy tail hit zone (right in WORKING keyboard pose, bottom-left when seated/standing)
        if state in (PetState.TOOL_RUNNING, PetState.THINKING):
            if rx >= 82 and ry >= 82:
                return "tail"
        elif is_seated:
            if rx <= 60 and ry >= 88:
                return "tail"
        else:
            if rx <= 50 and ry >= 82:
                return "tail"

        # Star hairclip / upper-right cheek (shifted down ~12px while seated)
        clip_y0, clip_y1 = (30, 62) if is_seated else (18, 50)
        if 74 <= rx <= 104 and clip_y0 <= ry <= clip_y1:
            return "clip"

        # Head / cat ears / ahoge (shifted down ~14px while seated)
        head_max_y = 72 if is_seated else 58
        if ry <= head_max_y:
            return "head"

        # Belly / torso / skirt
        return "body"

    def handle_click(
        self,
        zone: str,
        px: int,
        py: int,
        state: PetState,
        dnd: bool,
        now_t: float | None = None,
    ) -> ClickReactionResult:
        t = now_t if now_t is not None else time.monotonic()

        if zone == "dock":
            return ClickReactionResult(zone=zone, open_panel_pin=True)
        if zone == "alert_badge":
            return ClickReactionResult(zone=zone, open_alert_panel=True)
        if zone == "none":
            return ClickReactionResult(zone=zone)

        # SLEEPING: 1 click wakes her straight back to IDLE with affectionate rub pose!
        if state == PetState.SLEEPING:
            self._set_reaction_sequence(
                [(t + 1.1, "head_1", None, config.COLORS["border_gold"])],
                dnd=dnd,
            )
            self._trigger_hop(8.0, 0.28, t)
            self._spawn_burst("star", px, py - 12, 8, (config.COLORS["border_gold"], config.COLORS["accent_cyan"]), t)
            self._set_caption(self._pick(("醒啦醒啦!", "唔…来活了吗?", "猫娘上线!")), config.COLORS["border_gold"], dnd, t)
            return ClickReactionResult(zone=zone, wake_requested=True)

        # DONE: joyful cheer + fireworks
        if state == PetState.DONE:
            self._set_reaction_sequence([(t + 1.1, "head_0", None, config.COLORS["border_gold"])], dnd=dnd)
            self._trigger_hop(9.0, 0.30, t)
            self._spawn_burst(
                "star",
                px,
                py - 10,
                9,
                (config.COLORS["border_gold"], config.COLORS["accent_cyan"], config.COLORS["accent_pink"]),
                t,
            )
            self._set_caption(self._pick(("夸我夸我~", "大功告成!", "超能干的!")), config.COLORS["border_gold"], dnd, t)
            return ClickReactionResult(zone=zone)

        # THINKING question halo tap
        if state == PetState.THINKING and zone == "question":
            self._spin_boost_until = t + 2.0
            self._trigger_squish(0.11, t)
            self._spawn_burst(
                "star",
                px,
                max(14, py - 8),
                7,
                (config.COLORS["accent_cyan"], config.COLORS["border_gold"], config.COLORS["accent_lavender"]),
                t,
            )
            self._set_caption(self._pick(("在想大招!", "灵感来了!", "别急思考中~")), config.COLORS["accent_cyan"], dnd, t)
            return ClickReactionResult(zone=zone)

        # ---- BESPOKE 2-STAGE ZONE REACTIONS ----

        # 1. HEAD PAT: head_0 (贴耳眯眼捧手享受) -> head_1 (双手捧脸 :3 撒娇回味)
        if zone == "head":
            self._head_combo_ts = [ts for ts in self._head_combo_ts if t - ts <= 3.5]
            self._head_combo_ts.append(t)
            self._trigger_squish(0.11, t)
            self._trigger_tilt(4.0 if len(self._head_combo_ts) % 2 else -4.0, t)
            if len(self._head_combo_ts) >= 3:
                self._head_combo_ts.clear()
                self._set_reaction_sequence(
                    [
                        (t + 1.0, "head_0", None, config.COLORS["accent_pink"]),
                        (t + 2.8, "head_1", "最喜欢摸头了~", config.COLORS["accent_pink"]),
                    ],
                    dnd=dnd,
                )
                self._spawn_burst("heart", px, py - 12, 8, (config.COLORS["accent_pink"], config.COLORS["border_gold"]), t)
                self._set_caption("呼噜呼噜~", config.COLORS["accent_pink"], dnd, t)
            else:
                stage2_line = "马上干完给你看~" if state == PetState.TOOL_RUNNING else "还想再摸摸~"
                self._set_reaction_sequence(
                    [
                        (t + 0.85, "head_0", None, config.COLORS["accent_pink"]),
                        (t + 2.15, "head_1", stage2_line, config.COLORS["accent_pink"]),
                    ],
                    dnd=dnd,
                )
                self._spawn_burst("heart", px, py - 10, 4, (config.COLORS["accent_pink"],), t)
                self._set_caption(self._pick(("呼噜~", "嗯哼~", "好舒服~")), config.COLORS["accent_pink"], dnd, t)
            return ClickReactionResult(zone=zone)

        # 2. TAIL PINCH: tail_0 (瞬间大尾巴炸毛猫爪哈气!) -> tail_1 (坐下抱紧尾巴委屈护尾)
        if zone == "tail":
            self._tail_combo_ts = [ts for ts in self._tail_combo_ts if t - ts <= 4.0]
            self._tail_combo_ts.append(t)
            self._trigger_hop(10.0, 0.28, t)
            self._shake_until = t + 0.28
            self._set_reaction_sequence(
                [
                    (t + 0.95, "tail_0", None, config.COLORS["status_error"]),
                    (t + 2.65, "tail_1", "尾巴不给碰…", config.COLORS["accent_lavender"]),
                ],
                dnd=dnd,
            )
            if len(self._tail_combo_ts) >= 3:
                self._tail_combo_ts.clear()
                self._spawn_burst("anger", px, py - 16, 4, (config.COLORS["status_error"],), t)
                self._set_caption("真的要哈气了!", config.COLORS["status_error"], dnd, t)
            else:
                self._spawn_single("bang", px, py - 16, config.COLORS["status_error"], t)
                self._set_caption(self._pick(("喵哈!别捏!", "尾巴敏感!", "吓一跳!")), config.COLORS["status_error"], dnd, t)
            return ClickReactionResult(zone=zone)

        # 3. BELLY POKE (body): belly_0 (> < 怕痒捂肚缩肩) -> belly_1 (傲娇叉腰鼓腮瞪眼)
        if zone == "body":
            self._trigger_squish(0.10, t)
            self._trigger_tilt(-5.0, t)
            if state == PetState.TOOL_RUNNING:
                # Brief shy belly protest then straight back to 3s Turbo typing!
                self._turbo_until = t + 3.5
                self._set_reaction_sequence(
                    [(t + 0.70, "belly_0", None, config.COLORS["accent_pink"])],
                    dnd=dnd,
                )
                self._spawn_burst(
                    "spark",
                    px,
                    py - 6,
                    9,
                    (config.COLORS["accent_cyan"], config.COLORS["border_gold"], config.COLORS["accent_pink"]),
                    t,
                )
                self._set_caption(self._pick(("别戳!干活呢!", "好痒!冲鸭!")), config.COLORS["accent_cyan"], dnd, t)
            else:
                self._set_reaction_sequence(
                    [
                        (t + 0.85, "belly_0", None, config.COLORS["accent_pink"]),
                        (t + 2.25, "belly_1", "哼，不许乱戳!", config.COLORS["accent_lavender"]),
                    ],
                    dnd=dnd,
                )
                self._spawn_burst("star", px, py - 6, 5, (config.COLORS["accent_pink"], config.COLORS["accent_lavender"]), t)
                self._set_caption(self._pick(("好痒呀!", "呀!别戳肚子!", "住手啦~")), config.COLORS["accent_pink"], dnd, t)
            return ClickReactionResult(zone=zone)

        # 4. STAR HAIRCLIP / CHEEK: cheeky wink + Gemini 4-color star burst
        self._trigger_squish(0.09, t)
        self._trigger_tilt(6.0, t)
        self._reaction_stages.clear()
        self._pose_override_state = PetState.DONE
        self._pose_override_until = t + 1.0
        if state == PetState.TOOL_RUNNING:
            self._turbo_until = max(self._turbo_until, t + 2.2)
        self._spawn_burst(
            "star",
            px,
            py - 4,
            8,
            (
                config.COLORS["accent_periwinkle"],
                config.COLORS["accent_lavender"],
                config.COLORS["accent_pink"],
                config.COLORS["border_gold"],
            ),
            t,
        )
        self._set_caption(self._pick(("星光充能!", "Gemini闪耀!", "别戳发饰啦!")), config.COLORS["border_gold"], dnd, t)
        return ClickReactionResult(zone=zone)

    def _set_reaction_sequence(
        self, stages: list[tuple[float, str, str | None, str]], dnd: bool
    ) -> None:
        self._pose_override_until = 0.0
        self._emitted_stage_caps.clear()
        self._reaction_stages = stages
        self._seq_dnd = dnd

    def _trigger_squish(self, strength: float, now_t: float) -> None:
        self._squish_start = now_t
        self._squish_strength = strength

    def _trigger_hop(self, height: float, duration: float, now_t: float) -> None:
        self._jump_start = now_t
        self._jump_height = height
        self._jump_dur = duration
        self._squish_start = now_t + duration * 0.82
        self._squish_strength = 0.09

    def _trigger_tilt(self, deg: float, now_t: float) -> None:
        self._tilt_start = now_t
        self._tilt_deg = deg

    def _set_caption(self, text: str, color_hex: str, dnd: bool, now_t: float) -> None:
        if dnd:
            return
        self._caption = FloatingCaption(text=text, color_hex=color_hex, born_t=now_t, life_sec=1.35)

    def _spawn_single(self, kind: str, x: float, y: float, color_hex: str, now_t: float) -> None:
        self._particles.append(
            PixelParticle(kind=kind, x=x, y=y, vx=0.0, vy=-34.0, color_hex=color_hex, born_t=now_t, life_sec=0.95)
        )

    def _spawn_burst(
        self, kind: str, x: float, y: float, count: int, colors: tuple[str, ...], now_t: float
    ) -> None:
        for i in range(count):
            ang = -math.pi * 0.88 + (math.pi * 0.76) * (i / max(1, count - 1)) + random.uniform(-0.18, 0.18)
            spd = random.uniform(28.0, 56.0)
            self._particles.append(
                PixelParticle(
                    kind=kind,
                    x=x + random.uniform(-8, 8),
                    y=y + random.uniform(-5, 5),
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd - 18.0,
                    color_hex=colors[i % len(colors)],
                    born_t=now_t,
                    life_sec=random.uniform(0.85, 1.25),
                )
            )
        if len(self._particles) > 48:
            self._particles = self._particles[-48:]

    def active_reaction_key(self, now_t: float) -> str | None:
        """Return current bespoke reaction sprite key (e.g. 'head_0', 'tail_1') and trigger stage-2 captions."""
        for end_t, rkey, cap_text, cap_col in self._reaction_stages:
            if now_t < end_t:
                if cap_text and end_t not in self._emitted_stage_caps:
                    self._emitted_stage_caps.add(end_t)
                    self._set_caption(cap_text, cap_col, getattr(self, "_seq_dnd", False), now_t)
                return rkey
        if self._reaction_stages:
            self._reaction_stages.clear()
        return None

    def pose_override(self, now_t: float) -> PetState | None:
        if now_t < self._pose_override_until:
            return self._pose_override_state
        return None

    def active_particles(self, now_t: float) -> list[tuple[PixelParticle, float]]:
        alive: list[PixelParticle] = []
        out: list[tuple[PixelParticle, float]] = []
        for p in self._particles:
            age = now_t - p.born_t
            if 0.0 <= age < p.life_sec:
                alive.append(p)
                out.append((p, age / p.life_sec))
        self._particles = alive
        return out

    def active_caption(self, now_t: float) -> tuple[FloatingCaption, float] | None:
        if self._caption is None:
            return None
        age = now_t - self._caption.born_t
        if age < 0.0 or age >= self._caption.life_sec:
            self._caption = None
            return None
        return self._caption, age / self._caption.life_sec

    def squash_scale(self, now_t: float) -> tuple[float, float]:
        age = now_t - self._squish_start
        if age < 0.0 or age > 0.45:
            return 1.0, 1.0
        wave = -math.sin(age * 16.0) * math.exp(-age * 7.8)
        dy = self._squish_strength * wave
        sy = max(0.84, min(1.10, 1.0 + dy))
        sx = max(0.92, min(1.14, 1.0 - dy * 0.70))
        return sx, sy

    def jump_offset_y(self, now_t: float) -> float:
        age = now_t - self._jump_start
        if age < 0.0 or age >= self._jump_dur:
            return 0.0
        u = age / self._jump_dur
        return -self._jump_height * (4.0 * u * (1.0 - u))

    def tilt_angle_deg(self, now_t: float, drag_vx: float = 0.0) -> float:
        tilt = max(-14.0, min(14.0, drag_vx * 0.65))
        age = now_t - self._tilt_start
        if 0.0 <= age < 0.50:
            tilt += self._tilt_deg * math.sin(age * 13.0) * math.exp(-age * 6.5)
        return tilt

    def is_turbo(self, now_t: float) -> bool:
        return now_t < self._turbo_until

    def is_spin_boosted(self, now_t: float) -> bool:
        return now_t < self._spin_boost_until

    def shake_offset_x(self, now_t: float) -> int:
        if now_t >= self._shake_until:
            return 0
        return int(round(math.sin(now_t * 52.0) * 2.0))
