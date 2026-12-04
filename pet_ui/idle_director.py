"""Autonomous IDLE behavior director: stroll & stop, look around, stretch, play with star, sit & chill."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class IdleDecision:
    action_key: str | None = None  # "walk_0" | "walk_1" | "look_around" | "stretch" | "play_star" | "sit_chill"
    flip_x: bool = False
    move_dx: int = 0
    extra_scale_y: float = 1.0
    play_star_fx: bool = False


class IdleDirector:
    """Schedules organic, non-intrusive idle behaviors near the pet's home anchor."""

    WANDER_RADIUS_PX = 150
    WALK_SPEED_PX_PER_SEC = 40.0

    def __init__(self) -> None:
        self._home_x: int | None = None
        self._behavior: str | None = None  # None = standing calm IDLE
        self._behavior_start = 0.0
        self._behavior_end = 0.0
        self._next_trigger_t = time.monotonic() + random.uniform(3.5, 6.5)
        self._last_behavior: str = ""

        # Stroll sub-state
        self._walk_target_x: float = 0.0
        self._walk_accum: float = 0.0
        self._walk_facing_left = False
        self._last_tick_t = time.monotonic()

    def set_home_x(self, x: int) -> None:
        self._home_x = x

    def interrupt(self, now_t: float | None = None) -> None:
        """Immediately stop any autonomous behavior when active work, hover, or click arrives."""
        t = now_t if now_t is not None else time.monotonic()
        self._behavior = None
        self._walk_accum = 0.0
        self._next_trigger_t = t + random.uniform(4.5, 8.5)
        self._last_tick_t = t

    def tick(
        self,
        now_t: float,
        can_act: bool,
        allow_walk: bool,
        cur_x: int,
        min_x: int,
        max_x: int,
        available_keys: set[str],
    ) -> IdleDecision:
        dt = max(0.0, min(0.15, now_t - self._last_tick_t))
        self._last_tick_t = now_t

        if self._home_x is None:
            self._home_x = cur_x

        if not can_act or not available_keys:
            if self._behavior is not None:
                self.interrupt(now_t)
            return IdleDecision()

        # Start a new idle behavior when cooldown expires
        if self._behavior is None:
            if now_t >= self._next_trigger_t:
                self._pick_next_behavior(now_t, allow_walk, cur_x, min_x, max_x, available_keys)
            else:
                return IdleDecision()

        if self._behavior is None:
            return IdleDecision()

        # Behavior finished?
        if now_t >= self._behavior_end:
            self._last_behavior = self._behavior
            self._behavior = None
            self._walk_accum = 0.0
            self._next_trigger_t = now_t + random.uniform(4.5, 9.5)
            return IdleDecision()

        age = now_t - self._behavior_start
        dur = max(0.1, self._behavior_end - self._behavior_start)

        if self._behavior == "stroll":
            if not allow_walk:
                self.interrupt(now_t)
                return IdleDecision()
            diff = self._walk_target_x - cur_x
            if abs(diff) <= 3.0:
                # Reached destination — brief calm pause at stop before returning to idle
                self._last_behavior = "stroll"
                self._behavior = None
                self._walk_accum = 0.0
                self._next_trigger_t = now_t + random.uniform(3.5, 7.5)
                return IdleDecision(flip_x=self._walk_facing_left)

            direction = 1.0 if diff > 0 else -1.0
            self._walk_facing_left = direction < 0
            self._walk_accum += direction * self.WALK_SPEED_PX_PER_SEC * dt
            move_int = int(self._walk_accum)
            self._walk_accum -= move_int

            # Clamp movement within screen bounds
            if cur_x + move_int < min_x:
                move_int = min_x - cur_x
            elif cur_x + move_int > max_x:
                move_int = max_x - cur_x

            # Crisp 4-beat walking cycle: walk_0 -> neutral -> walk_1 -> neutral
            beat = int(age / 0.19) % 4
            if beat == 0:
                key = "walk_0"
            elif beat == 2:
                key = "walk_1"
            else:
                key = None  # brief passing step through idle
            return IdleDecision(action_key=key, flip_x=self._walk_facing_left, move_dx=move_int)

        if self._behavior == "look_around":
            # Look one side for first half, then flip and look the other side!
            flip = age >= (dur * 0.5)
            return IdleDecision(action_key="look_around", flip_x=flip)

        if self._behavior == "stretch":
            # Smooth catgirl stretch elongation peaking in middle of stretch
            stretch_curve = math.sin((age / dur) * math.pi)
            return IdleDecision(action_key="stretch", extra_scale_y=1.0 + 0.045 * stretch_curve)

        if self._behavior == "play_star":
            return IdleDecision(action_key="play_star", play_star_fx=True)

        if self._behavior == "sit_chill":
            return IdleDecision(action_key="sit_chill")

        return IdleDecision()

    def _pick_next_behavior(
        self,
        now_t: float,
        allow_walk: bool,
        cur_x: int,
        min_x: int,
        max_x: int,
        available_keys: set[str],
    ) -> None:
        candidates: list[tuple[str, float]] = []
        if allow_walk and "walk_0" in available_keys and "walk_1" in available_keys:
            candidates.append(("stroll", 3.0))
        if "look_around" in available_keys:
            candidates.append(("look_around", 2.2))
        if "stretch" in available_keys:
            candidates.append(("stretch", 1.8))
        if "play_star" in available_keys:
            candidates.append(("play_star", 2.0))
        if "sit_chill" in available_keys:
            candidates.append(("sit_chill", 2.0))

        if not candidates:
            self._next_trigger_t = now_t + 6.0
            return

        # Avoid picking the exact same behavior twice in a row when alternatives exist
        filtered = [c for c in candidates if c[0] != self._last_behavior]
        pool = filtered if filtered else candidates
        names, weights = zip(*pool)
        choice = random.choices(names, weights=weights, k=1)[0]

        self._behavior = choice
        self._behavior_start = now_t

        if choice == "stroll":
            lo = max(min_x, (self._home_x or cur_x) - self.WANDER_RADIUS_PX)
            hi = min(max_x, (self._home_x or cur_x) + self.WANDER_RADIUS_PX)
            if hi - lo < 48:
                # Not enough horizontal room to stroll — fall back to look_around
                self._behavior = "look_around" if "look_around" in available_keys else None
                self._behavior_end = now_t + 2.8
                return
            # Pick a destination at least 42px away from current x so the walk looks purposeful
            target = cur_x
            for _ in range(8):
                cand = random.randint(lo, hi)
                if abs(cand - cur_x) >= 42:
                    target = cand
                    break
            if target == cur_x:
                target = lo if (cur_x - lo) > (hi - cur_x) else hi
            self._walk_target_x = float(target)
            self._walk_accum = 0.0
            self._walk_facing_left = target < cur_x
            est_sec = abs(target - cur_x) / self.WALK_SPEED_PX_PER_SEC + 0.6
            self._behavior_end = now_t + max(1.8, min(6.5, est_sec))
        elif choice == "look_around":
            self._behavior_end = now_t + random.uniform(2.6, 3.4)
        elif choice == "stretch":
            self._behavior_end = now_t + 2.4
        elif choice == "play_star":
            self._behavior_end = now_t + random.uniform(2.8, 3.6)
        elif choice == "sit_chill":
            self._behavior_end = now_t + random.uniform(5.0, 7.5)
