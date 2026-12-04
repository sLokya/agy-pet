"""Autonomous IDLE behavior director: chained continuous mini-routines + 4-frame side-profile walk."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class IdleDecision:
    is_standing: bool = False
    action_key: str | None = None  # "walk_0..3" | "look_around" | "stretch" | "play_star" | "ponder" | "stand"
    flip_x: bool = False
    move_dx: int = 0
    extra_scale_y: float = 1.0
    extra_offset_y: float = 0.0
    play_star_fx: bool = False


@dataclass
class _RoutineStep:
    kind: str  # "walk" | "look_around" | "stretch" | "play_star" | "ponder" | "stand"
    duration: float
    target_x: float = 0.0
    facing_left: bool = False


class IdleDirector:
    """Schedules chained standing mini-routines around the default seated rest anchor."""

    WANDER_RADIUS_PX = 160
    WALK_SPEED_PX_PER_SEC = 38.0
    WALK_FRAME_SEC = 0.165

    def __init__(self) -> None:
        self._home_x: int | None = None
        self._steps: list[_RoutineStep] = []
        self._step_start = 0.0
        self._step_started = False
        self._next_trigger_t = time.monotonic() + random.uniform(4.5, 8.0)
        self._last_routine: str = ""

        self._walk_accum: float = 0.0
        self._last_tick_t = time.monotonic()

    @property
    def is_standing(self) -> bool:
        return bool(self._steps)

    def set_home_x(self, x: int) -> None:
        self._home_x = x

    def interrupt(self, now_t: float | None = None) -> None:
        """Immediately stop any autonomous routine when work, hover, or click arrives."""
        t = now_t if now_t is not None else time.monotonic()
        self._steps.clear()
        self._step_started = False
        self._walk_accum = 0.0
        self._next_trigger_t = t + random.uniform(5.5, 10.5)
        self._last_tick_t = t

    def tick(
        self,
        now_t: float,
        can_act: bool,
        allow_walk: bool,
        transition_busy: bool,
        cur_x: int,
        min_x: int,
        max_x: int,
        available_keys: set[str],
    ) -> IdleDecision:
        dt = max(0.0, min(0.12, now_t - self._last_tick_t))
        self._last_tick_t = now_t

        if self._home_x is None:
            self._home_x = cur_x

        if not can_act or not available_keys:
            if self._steps:
                self.interrupt(now_t)
            return IdleDecision(is_standing=False)

        # Start a new choreographed standing routine when rest cooldown expires
        if not self._steps:
            if now_t >= self._next_trigger_t:
                self._pick_next_routine(now_t, allow_walk, cur_x, min_x, max_x, available_keys)
            if not self._steps:
                return IdleDecision(is_standing=False)

        # Wait cleanly while MotionSequencer is still standing up from sitting
        if transition_busy:
            self._step_start = now_t
            self._step_started = False
            return IdleDecision(is_standing=True, action_key="stand")

        if not self._step_started:
            self._step_start = now_t
            self._step_started = True

        step = self._steps[0]
        age = now_t - self._step_start

        if step.kind == "walk":
            if not allow_walk:
                self.interrupt(now_t)
                return IdleDecision(is_standing=False)
            diff = step.target_x - cur_x
            if abs(diff) <= 3.0 or age >= step.duration:
                self._advance_step(now_t)
                if not self._steps:
                    return IdleDecision(is_standing=False)
                return IdleDecision(is_standing=True, action_key="stand", flip_x=step.facing_left)

            direction = 1.0 if diff > 0 else -1.0
            step.facing_left = direction < 0
            self._walk_accum += direction * self.WALK_SPEED_PX_PER_SEC * dt
            move_int = int(self._walk_accum)
            self._walk_accum -= move_int

            if cur_x + move_int < min_x:
                move_int = min_x - cur_x
            elif cur_x + move_int > max_x:
                move_int = max_x - cur_x

            # Pure 4-frame side-profile walk cycle (NEVER flashes front-standing idle!)
            walk_keys = [k for k in ("walk_0", "walk_1", "walk_2", "walk_3") if k in available_keys]
            if not walk_keys:
                self._advance_step(now_t)
                return IdleDecision(is_standing=bool(self._steps), action_key="stand")

            beat = int(age / self.WALK_FRAME_SEC) % len(walk_keys)
            key = walk_keys[beat]
            # Grounded subtle walk bounce: contact frames (0,2) planted at 0px, passing frames (1,3) lifted -2px
            bob_y = -2.0 if (beat % 2 == 1) else 0.0
            return IdleDecision(
                is_standing=True,
                action_key=key,
                flip_x=step.facing_left,
                move_dx=move_int,
                extra_offset_y=bob_y,
            )

        if age >= step.duration:
            self._advance_step(now_t)
            if not self._steps:
                return IdleDecision(is_standing=False)
            step = self._steps[0]
            age = 0.0

        dur = max(0.1, step.duration)
        if step.kind == "look_around":
            flip = (age >= dur * 0.5) ^ step.facing_left
            return IdleDecision(is_standing=True, action_key="look_around", flip_x=flip)

        if step.kind == "stretch":
            stretch_curve = math.sin((age / dur) * math.pi)
            return IdleDecision(
                is_standing=True,
                action_key="stretch",
                extra_scale_y=1.0 + 0.045 * stretch_curve,
            )

        if step.kind == "play_star":
            return IdleDecision(is_standing=True, action_key="play_star", play_star_fx=True)

        if step.kind == "ponder":
            return IdleDecision(is_standing=True, action_key="ponder")

        return IdleDecision(is_standing=True, action_key="stand", flip_x=step.facing_left)

    def _advance_step(self, now_t: float) -> None:
        if self._steps:
            self._steps.pop(0)
        self._step_start = now_t
        self._walk_accum = 0.0
        if not self._steps:
            self._step_started = False
            self._next_trigger_t = now_t + random.uniform(6.0, 12.0)

    def _choose_walk_target(self, cur_x: int, min_x: int, max_x: int) -> float | None:
        lo = max(min_x, (self._home_x or cur_x) - self.WANDER_RADIUS_PX)
        hi = min(max_x, (self._home_x or cur_x) + self.WANDER_RADIUS_PX)
        if hi - lo < 52:
            return None
        for _ in range(8):
            cand = random.randint(lo, hi)
            if abs(cand - cur_x) >= 48:
                return float(cand)
        best = lo if (cur_x - lo) > (hi - cur_x) else hi
        return float(best) if abs(best - cur_x) >= 36 else None

    def _pick_next_routine(
        self,
        now_t: float,
        allow_walk: bool,
        cur_x: int,
        min_x: int,
        max_x: int,
        avail: set[str],
    ) -> None:
        has_walk = allow_walk and ("walk_0" in avail and "walk_2" in avail)
        walk_target = self._choose_walk_target(cur_x, min_x, max_x) if has_walk else None

        candidates: list[tuple[str, float]] = []
        if walk_target is not None:
            candidates.append(("stroll_and_look", 3.0))
            if "stretch" in avail:
                candidates.append(("stretch_and_stroll", 2.2))
        if "ponder" in avail and "play_star" in avail:
            candidates.append(("ponder_and_play", 2.4))
        if "ponder" in avail:
            candidates.append(("quiet_ponder", 2.2))
        if "stretch" in avail and "look_around" in avail:
            candidates.append(("stretch_and_look", 1.8))
        if "play_star" in avail:
            candidates.append(("play_star_solo", 1.6))

        if not candidates:
            self._next_trigger_t = now_t + 8.0
            return

        filtered = [c for c in candidates if c[0] != self._last_routine]
        pool = filtered if filtered else candidates
        names, weights = zip(*pool)
        choice = random.choices(names, weights=weights, k=1)[0]
        self._last_routine = choice

        steps: list[_RoutineStep] = []
        if choice == "stroll_and_look" and walk_target is not None:
            est = max(1.6, min(5.5, abs(walk_target - cur_x) / self.WALK_SPEED_PX_PER_SEC + 0.5))
            steps.append(_RoutineStep("walk", est, target_x=walk_target, facing_left=walk_target < cur_x))
            if "look_around" in avail:
                steps.append(_RoutineStep("look_around", random.uniform(2.0, 2.8), facing_left=walk_target < cur_x))
        elif choice == "stretch_and_stroll" and walk_target is not None:
            steps.append(_RoutineStep("stretch", 2.1))
            steps.append(_RoutineStep("stand", 0.25))
            est = max(1.6, min(5.2, abs(walk_target - cur_x) / self.WALK_SPEED_PX_PER_SEC + 0.5))
            steps.append(_RoutineStep("walk", est, target_x=walk_target, facing_left=walk_target < cur_x))
            if "look_around" in avail:
                steps.append(_RoutineStep("look_around", 1.8, facing_left=walk_target < cur_x))
        elif choice == "ponder_and_play":
            steps.append(_RoutineStep("ponder", random.uniform(2.6, 3.4)))
            steps.append(_RoutineStep("stand", 0.24))
            steps.append(_RoutineStep("play_star", random.uniform(2.6, 3.4)))
        elif choice == "quiet_ponder":
            steps.append(_RoutineStep("ponder", random.uniform(3.0, 4.0)))
        elif choice == "stretch_and_look":
            steps.append(_RoutineStep("stretch", 2.2))
            steps.append(_RoutineStep("stand", 0.22))
            steps.append(_RoutineStep("look_around", random.uniform(2.2, 2.8)))
        elif choice == "play_star_solo":
            steps.append(_RoutineStep("play_star", random.uniform(2.8, 3.6)))

        self._steps = steps
        self._step_start = now_t
        self._step_started = False
        self._walk_accum = 0.0
