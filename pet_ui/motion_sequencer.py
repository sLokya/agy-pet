"""Posture-graph transition sequencer for smooth continuity between rest, idle actions, and work."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from pet_core import PetState


class Posture(str, Enum):
    SITTING = "sitting"
    SLEEPING = "sleeping"
    STANDING = "standing"
    WORKING = "working"


@dataclass(frozen=True)
class _TransitionBeat:
    key: str  # key in skin transitions/idle_actions ("stand_up", "summon_kb", "drowsy", "stand")
    duration: float
    scale_y_start: float = 1.0
    scale_y_end: float = 1.0
    offset_y_start: float = 0.0
    offset_y_end: float = 0.0


@dataclass(frozen=True)
class MotionFrame:
    transition_key: str | None = None
    is_transitioning: bool = False
    extra_scale_x: float = 1.0
    extra_scale_y: float = 1.0
    extra_offset_y: float = 0.0
    posture: Posture = Posture.SITTING


def target_posture_for(state: PetState, idle_standing: bool = False) -> Posture:
    """Resolve the canonical posture for a telemetry state + autonomous idle standing flag."""
    if state == PetState.SLEEPING:
        return Posture.SLEEPING
    if state in (PetState.THINKING, PetState.TOOL_RUNNING):
        return Posture.WORKING
    if state in (PetState.DONE, PetState.ALERT):
        return Posture.STANDING
    return Posture.STANDING if idle_standing else Posture.SITTING


class MotionSequencer:
    """Bridges posture changes with choreographed pixel transition beats and micro squash/stretch."""

    def __init__(self, initial_posture: Posture = Posture.SITTING) -> None:
        self._posture: Posture = initial_posture
        self._target_posture: Posture = initial_posture
        self._queue: list[_TransitionBeat] = []
        self._beat_start: float = 0.0
        self._settle_start: float = -10.0
        self._settle_strength: float = 0.0

    @property
    def current_posture(self) -> Posture:
        return self._posture

    @property
    def is_transitioning(self) -> bool:
        return bool(self._queue)

    def snap_posture(self, posture: Posture) -> None:
        """Immediately synchronize posture without playing transition beats (e.g. startup)."""
        self._posture = posture
        self._target_posture = posture
        self._queue.clear()

    def request_posture(
        self,
        target: Posture,
        now_t: float,
        available_keys: set[str],
        urgent: bool = False,
    ) -> None:
        """Queue smooth transition beats whenever target posture diverges from active target."""
        if target == self._target_posture:
            return

        origin = self._posture if not self._queue else self._target_posture
        self._target_posture = target
        beats = self._build_bridge(origin, target, available_keys, urgent=urgent)
        if beats:
            self._queue = beats
            self._beat_start = now_t
        else:
            self._queue.clear()
            self._posture = target
            self._trigger_settle(now_t, 0.045)

    def tick(self, now_t: float) -> MotionFrame:
        """Advance active transition beat and compute interpolated micro-transforms."""
        while self._queue:
            beat = self._queue[0]
            age = now_t - self._beat_start
            if age < beat.duration:
                u = max(0.0, min(1.0, age / max(0.01, beat.duration)))
                # Smoothstep easing for weighted physical motion
                ease = u * u * (3.0 - 2.0 * u)
                sy = beat.scale_y_start + (beat.scale_y_end - beat.scale_y_start) * ease
                sx = 1.0 - (sy - 1.0) * 0.55
                oy = beat.offset_y_start + (beat.offset_y_end - beat.offset_y_start) * ease
                return MotionFrame(
                    transition_key=beat.key,
                    is_transitioning=True,
                    extra_scale_x=sx,
                    extra_scale_y=sy,
                    extra_offset_y=oy,
                    posture=self._posture,
                )
            self._queue.pop(0)
            self._beat_start = now_t
            if not self._queue:
                self._posture = self._target_posture
                strength = 0.065 if self._posture == Posture.SITTING else 0.04
                self._trigger_settle(now_t, strength)

        sx, sy = self._settle_scale(now_t)
        return MotionFrame(
            transition_key=None,
            is_transitioning=False,
            extra_scale_x=sx,
            extra_scale_y=sy,
            extra_offset_y=0.0,
            posture=self._posture,
        )

    def _trigger_settle(self, now_t: float, strength: float) -> None:
        self._settle_start = now_t
        self._settle_strength = strength

    def _settle_scale(self, now_t: float) -> tuple[float, float]:
        age = now_t - self._settle_start
        if age < 0.0 or age > 0.28 or self._settle_strength <= 0.0:
            return 1.0, 1.0
        wave = -math.sin(age * 16.0) * math.exp(-age * 10.5)
        dy = self._settle_strength * wave
        sy = max(0.92, min(1.06, 1.0 + dy))
        sx = max(0.95, min(1.07, 1.0 - dy * 0.55))
        return sx, sy

    def _build_bridge(
        self,
        origin: Posture,
        target: Posture,
        avail: set[str],
        urgent: bool = False,
    ) -> list[_TransitionBeat]:
        if origin == target:
            return []

        spd = 0.65 if urgent else 1.0
        has_up = "stand_up" in avail
        has_kb = "summon_kb" in avail
        has_drowsy = "drowsy" in avail
        has_stand = "stand" in avail

        beats: list[_TransitionBeat] = []

        # SITTING <-> SLEEPING (same seated silhouette, bridged by half-closed drowsy blink)
        if origin == Posture.SITTING and target == Posture.SLEEPING:
            if has_drowsy:
                beats.append(_TransitionBeat("drowsy", 0.55 * spd, 1.0, 0.985, 0.0, 1.0))
            return beats

        if origin == Posture.SLEEPING and target == Posture.SITTING:
            if has_drowsy:
                beats.append(_TransitionBeat("drowsy", 0.22 * spd, 0.98, 1.02, 1.0, 0.0))
            return beats

        # SITTING -> STANDING (push off knees -> brief upright settle)
        if origin == Posture.SITTING and target == Posture.STANDING:
            if has_up:
                beats.append(_TransitionBeat("stand_up", 0.21 * spd, 0.93, 1.04, 2.5, -1.5))
            if has_stand and not urgent:
                beats.append(_TransitionBeat("stand", 0.14 * spd, 1.02, 1.0, -0.5, 0.0))
            return beats

        # STANDING -> SITTING (brief stand -> bend knees to sit -> settle into seat)
        if origin == Posture.STANDING and target == Posture.SITTING:
            if has_stand and not urgent:
                beats.append(_TransitionBeat("stand", 0.13 * spd, 1.0, 0.98, 0.0, 0.5))
            if has_up:
                beats.append(_TransitionBeat("stand_up", 0.23 * spd, 1.0, 0.92, 0.0, 3.0))
            return beats

        # SITTING -> WORKING (rise from seat -> turn left & summon holographic keyboard)
        if origin == Posture.SITTING and target == Posture.WORKING:
            if has_up:
                beats.append(_TransitionBeat("stand_up", 0.17 * spd, 0.94, 1.04, 2.0, -1.0))
            if has_kb:
                beats.append(_TransitionBeat("summon_kb", 0.23 * spd, 1.03, 1.0, -1.0, 0.0))
            return beats

        # SLEEPING -> WORKING (blink awake -> hop up -> summon keyboard)
        if origin == Posture.SLEEPING and target == Posture.WORKING:
            if has_drowsy:
                beats.append(_TransitionBeat("drowsy", 0.14 * spd, 0.98, 1.02, 1.0, 0.0))
            if has_up:
                beats.append(_TransitionBeat("stand_up", 0.16 * spd, 0.94, 1.04, 2.0, -1.0))
            if has_kb:
                beats.append(_TransitionBeat("summon_kb", 0.22 * spd, 1.03, 1.0, -1.0, 0.0))
            return beats

        # SLEEPING -> STANDING (wake blink -> push up)
        if origin == Posture.SLEEPING and target == Posture.STANDING:
            if has_drowsy:
                beats.append(_TransitionBeat("drowsy", 0.16 * spd, 0.98, 1.02, 1.0, 0.0))
            if has_up:
                beats.append(_TransitionBeat("stand_up", 0.19 * spd, 0.94, 1.04, 2.0, -1.0))
            return beats

        # STANDING -> WORKING (turn left & materialize holographic keyboard)
        if origin == Posture.STANDING and target == Posture.WORKING:
            if has_kb:
                beats.append(_TransitionBeat("summon_kb", 0.22 * spd, 1.02, 1.0, -0.5, 0.0))
            return beats

        # WORKING -> SITTING (dismiss keyboard -> bend knees to sit back down)
        if origin == Posture.WORKING and target == Posture.SITTING:
            if has_kb:
                beats.append(_TransitionBeat("summon_kb", 0.18 * spd, 1.0, 0.98, 0.0, 0.5))
            if has_up:
                beats.append(_TransitionBeat("stand_up", 0.22 * spd, 0.99, 0.92, 0.5, 3.0))
            return beats

        # WORKING -> SLEEPING (dismiss keyboard -> sit -> drowsy)
        if origin == Posture.WORKING and target == Posture.SLEEPING:
            if has_kb:
                beats.append(_TransitionBeat("summon_kb", 0.16 * spd, 1.0, 0.98, 0.0, 0.5))
            if has_up:
                beats.append(_TransitionBeat("stand_up", 0.20 * spd, 0.99, 0.92, 0.5, 3.0))
            if has_drowsy:
                beats.append(_TransitionBeat("drowsy", 0.35 * spd, 1.0, 0.985, 0.0, 1.0))
            return beats

        # WORKING -> STANDING (DONE cheer / ALERT — snappy transition, optional tiny keyboard dismiss only when non-urgent)
        if origin == Posture.WORKING and target == Posture.STANDING:
            if not urgent and has_kb:
                beats.append(_TransitionBeat("summon_kb", 0.14, 1.0, 1.02, 0.0, -0.5))
            return beats

        # STANDING -> SLEEPING
        if origin == Posture.STANDING and target == Posture.SLEEPING:
            if has_up:
                beats.append(_TransitionBeat("stand_up", 0.20 * spd, 1.0, 0.93, 0.0, 2.5))
            if has_drowsy:
                beats.append(_TransitionBeat("drowsy", 0.40 * spd, 1.0, 0.985, 0.0, 1.0))
            return beats

        return beats
