"""Stateful telemetry-to-pet state machine: fixed DONE priority, sleep wake, preview override."""

from __future__ import annotations

import time

import config
from pet_core.schema import (
    AlertItem,
    CompletionEvent,
    ParallelTaskItem,
    PetState,
    PetViewModel,
    TelemetrySnapshot,
)


def _truncate(text: str, max_len: int) -> str:
    clean = " ".join(str(text or "").split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1] + "…"


class PetStateMachine:
    """Evaluates TelemetrySnapshot stream into PetViewModel with task-level completion & wake/preview."""

    def __init__(self) -> None:
        self._done_until_ms = 0
        self._active_completion: CompletionEvent | None = None
        self._idle_since_ms: int | None = None
        self._acked_alert_ids: set[str] = set()
        self._initialized = False
        self._preview_state: PetState | None = None

        self._running_task_starts: dict[str, tuple[int, ParallelTaskItem]] = {}

    def acknowledge_alerts(self, alert_ids: list[str] | None = None) -> None:
        if alert_ids:
            self._acked_alert_ids.update(alert_ids)

    def clear_completion(self) -> None:
        self._done_until_ms = 0
        self._active_completion = None

    def wake_up(self, now_ms: int | None = None) -> None:
        """Immediately wake from SLEEPING back to IDLE and reset idle timer."""
        now = now_ms if now_ms is not None else int(time.time() * 1000)
        self._idle_since_ms = now
        if self._preview_state == PetState.SLEEPING:
            self._preview_state = None

    def set_preview_state(self, state: PetState | None) -> None:
        """Manual preview override for testing animations/interactions; None returns to auto."""
        self._preview_state = state

    def update(self, snap: TelemetrySnapshot, now_ms: int | None = None) -> PetViewModel:
        now = now_ms if now_ms is not None else int(time.time() * 1000)

        live_state, status_short, status_detail, is_active = self._resolve_activity(snap, now)

        running_total = (
            snap.active_sessions_count + snap.active_subagents_count + snap.running_codex_count
        )
        if is_active and running_total == 0:
            running_total = 1

        # Detect substantive task completions (passing remaining running count to pick cheer duration)
        self._detect_task_completions(snap, running_total, now)

        all_alerts = self._collect_alerts(snap)
        unread_alerts = [a for a in all_alerts if a.alert_id not in self._acked_alert_ids]
        current_ids = {a.alert_id for a in all_alerts}
        self._acked_alert_ids &= current_ids

        any_busy = is_active or running_total > 0
        if any_busy or now < self._done_until_ms:
            self._idle_since_ms = None
        elif self._idle_since_ms is None:
            self._idle_since_ms = now

        # Priority order:
        # 1. Manual preview override (if enabled by user in right-click menu)
        # 2. Fresh task completion celebration (3.5s brief cheer if other tasks still run; 8s if all clear!)
        # 3. Active parallel / live work
        # 4. Unread alerts
        # 5. Sleeping after 10min idle
        # 6. Idle
        if self._preview_state is not None:
            final_state = self._preview_state
            preview_labels = {
                PetState.IDLE: ("预览: 休息", "手动预览常驻坐姿休息与随机小剧场"),
                PetState.THINKING: ("预览: 思考", "手动预览慢敲键盘与头顶问号星环"),
                PetState.TOOL_RUNNING: ("预览: 敲键盘", "手动预览双手高速敲键盘动画"),
                PetState.DONE: ("预览: 完工", "手动预览任务完成欢呼"),
                PetState.ALERT: ("预览: 告警", "手动预览告警与慌张动作"),
                PetState.SLEEPING: ("预览: 打盹", "手动预览打盹呼吸（点击叫醒）"),
            }
            status_short, status_detail = preview_labels.get(final_state, ("预览", "手动预览模式"))
        elif now < self._done_until_ms and self._active_completion is not None:
            final_state = PetState.DONE
            status_short = "任务完成"
            status_detail = self._active_completion.summary_text
        elif running_total >= 2:
            # Multi-task parallel mode: always show active typing hands (turbo!) unless purely thinking
            final_state = PetState.TOOL_RUNNING
            status_short = f"并行×{running_total}"
            if not status_detail or status_detail == "空闲就绪":
                status_detail = f"{running_total} 个并行任务高速推进中"
        elif is_active:
            final_state = live_state
        elif running_total > 0:
            final_state = PetState.TOOL_RUNNING
            status_short = "干活中"
            status_detail = f"{running_total} 个任务正在运行"
        elif unread_alerts:
            final_state = PetState.ALERT
            status_short = "告警"
            status_detail = unread_alerts[0].title
        elif (
            self._idle_since_ms is not None
            and (now - self._idle_since_ms) >= int(config.SLEEP_AFTER_IDLE_SEC * 1000)
        ):
            final_state = PetState.SLEEPING
            status_short = "打盹中"
            status_detail = "超过 10 分钟无任务，点击可叫醒"
        else:
            final_state = PetState.IDLE
            status_short = "待命"
            status_detail = "全部空闲就绪"

        if now >= self._done_until_ms:
            self._active_completion = None

        dots, parallel_summary = self._build_parallel_dots_and_summary(
            snap, final_state, status_short, running_total, bool(unread_alerts)
        )
        p_lbl, p_pct, s_lbl, s_pct = self._select_quota_pair(snap)

        tps = snap.streaming_tps if snap.streaming_tps > 0 else snap.effective_tps
        pill_tps = f"{tps:.0f} t/s" if tps > 0 else "-- t/s"
        pill_quota_text, pill_quota_pct = self._format_active_quota_pill(snap)

        return PetViewModel(
            state=final_state,
            status_short=status_short,
            status_detail=status_detail,
            running_total=running_total,
            parallel_summary=parallel_summary,
            parallel_dots=dots,
            primary_quota_label=p_lbl,
            primary_quota_pct=p_pct,
            secondary_quota_label=s_lbl,
            secondary_quota_pct=s_pct,
            pill_tps_text=pill_tps,
            pill_quota_text=pill_quota_text,
            pill_quota_pct=pill_quota_pct,
            unread_alerts=unread_alerts,
            active_completion=self._active_completion,
            telemetry=snap,
        )

    def _detect_task_completions(
        self, snap: TelemetrySnapshot, remaining_running: int, now_ms: int
    ) -> None:
        """Fire completion when any substantive task finishes (background/subagent/Codex or >=15s / >=3 steps)."""
        current_running: dict[str, ParallelTaskItem] = {
            t.conversation_id: t for t in snap.parallel_tasks if t.is_running
        }
        all_by_id: dict[str, ParallelTaskItem] = {
            t.conversation_id: t for t in snap.parallel_tasks
        }

        if not self._initialized:
            self._initialized = True
            for cid, item in current_running.items():
                self._running_task_starts[cid] = (now_ms, item)
            return

        for cid, item in current_running.items():
            if cid not in self._running_task_starts:
                self._running_task_starts[cid] = (now_ms, item)
            else:
                start_ms, _ = self._running_task_starts[cid]
                self._running_task_starts[cid] = (start_ms, item)

        finished_cids = [cid for cid in self._running_task_starts if cid not in current_running]
        for cid in finished_cids:
            start_ms, prev_item = self._running_task_starts.pop(cid)
            latest_item = all_by_id.get(cid, prev_item)
            observed_sec = max(0.0, (now_ms - start_ms) / 1000.0)
            total_sec = max(observed_sec, latest_item.elapsed_sec)

            is_background_or_sub = (
                latest_item.is_subagent
                or latest_item.engine == "CODEX"
                or (snap.active_conversation_id and cid != snap.active_conversation_id)
            )
            is_substantive = (
                total_sec >= config.TASK_NOTIFY_MIN_SEC
                or latest_item.step_count >= config.TASK_NOTIFY_MIN_STEPS
            )
            if not (is_background_or_sub or is_substantive):
                continue

            prefix = (
                "[Codex] "
                if latest_item.engine == "CODEX"
                else "[子任务] "
                if latest_item.is_subagent
                else ""
            )
            dur_str = f"{total_sec:.0f}s" if total_sec >= 1.0 else "已完成"
            summary = f"{prefix}{_truncate(latest_item.title, 22)}（{dur_str}）"
            self._active_completion = CompletionEvent(
                event_id=f"task_done:{cid}:{now_ms}",
                conversation_id=cid,
                title=latest_item.title,
                model_label=latest_item.model_short,
                elapsed_sec=total_sec,
                output_tokens=snap.output_tokens if cid == snap.active_conversation_id else 0,
                streaming_tps=snap.streaming_tps if cid == snap.active_conversation_id else 0.0,
                summary_text=summary,
            )
            cheer_sec = (
                config.DONE_PARALLEL_CHEER_SEC
                if remaining_running > 0
                else config.DONE_CELEBRATE_SEC
            )
            self._done_until_ms = now_ms + int(cheer_sec * 1000)

    def _build_parallel_dots_and_summary(
        self,
        snap: TelemetrySnapshot,
        state: PetState,
        status_short: str,
        running_total: int,
        has_alert: bool,
    ) -> tuple[list[str], str]:
        dots: list[str] = []
        for t in snap.parallel_tasks:
            if not t.is_running:
                continue
            if t.engine == "CODEX":
                dots.append("codex")
            elif t.is_subagent:
                dots.append("subagent")
            elif t.conversation_id == snap.active_conversation_id and state == PetState.THINKING:
                dots.append("thinking")
            else:
                dots.append("tool")
            if len(dots) >= 5:
                break

        if state == PetState.DONE:
            # Show gold completion dot at front even while remaining tasks continue
            dots = (["done"] + dots)[:5]
        elif running_total > 0 and not dots:
            dots.append("thinking" if state == PetState.THINKING else "tool")
        elif not dots:
            if has_alert or state == PetState.ALERT:
                dots.append("alert")
            else:
                dots.append("idle")

        if self._preview_state is not None:
            return dots, status_short

        if running_total > 0:
            parts = []
            if snap.active_sessions_count > 0:
                parts.append(f"{snap.active_sessions_count}主")
            if snap.active_subagents_count > 0:
                parts.append(f"{snap.active_subagents_count}子")
            if snap.running_codex_count > 0:
                parts.append(f"{snap.running_codex_count}Cx")
            breakdown = "+".join(parts)
            if running_total == 1:
                return dots, f"{status_short} · 1任务"
            if breakdown:
                return dots, f"并行 {running_total} ({breakdown})"
            return dots, f"并行 {running_total} 任务"

        if state == PetState.DONE:
            return dots, "✨ 任务已完成"
        if state == PetState.ALERT:
            return dots, "⚠ 有未读告警"
        if state == PetState.SLEEPING:
            return dots, "打盹中 · 0任务"
        return dots, "待命 · 0任务"

    def _select_quota_pair(
        self, snap: TelemetrySnapshot
    ) -> tuple[str, float | None, str, float | None]:
        g = snap.quotas.get("gemini")
        five_pct = g.five_hour_pct if g else None
        week_pct = g.weekly_pct if g else None
        return "5h", five_pct, "周", week_pct

    def _resolve_activity(
        self, snap: TelemetrySnapshot, now_ms: int
    ) -> tuple[PetState, str, str, bool]:
        hook_age_sec = (
            (now_ms - snap.hook_timestamp_ms) / 1000.0 if snap.hook_timestamp_ms > 0 else 9999.0
        )

        if snap.hook_event == "Stop" and hook_age_sec < 12.0:
            return PetState.IDLE, "待命", "空闲就绪", False

        if snap.hook_event == "PreInvocation" and hook_age_sec < config.HOOK_RUNNING_TTL_SEC:
            return (
                PetState.THINKING,
                "思考中",
                f"模型推理中 ({hook_age_sec:.0f}s)",
                True,
            )

        if snap.hook_event == "PostToolUse" and hook_age_sec < config.HOOK_POST_TOOL_TTL_SEC:
            tool = snap.hook_tool_name or "工具"
            return (
                PetState.TOOL_RUNNING,
                "敲键盘",
                f"执行工具: {tool}",
                True,
            )

        if snap.hook_event == "PostInvocation" and hook_age_sec < 15.0 and snap.is_running:
            return PetState.TOOL_RUNNING, "输出中", "正在处理工具与生成", True

        if snap.is_running:
            return PetState.TOOL_RUNNING, "干活中", _truncate(snap.active_title, 26), True

        return PetState.IDLE, "待命", "空闲就绪", False

    def _collect_alerts(self, snap: TelemetrySnapshot) -> list[AlertItem]:
        alerts: list[AlertItem] = []

        if snap.rate_limit_retries > 0:
            alerts.append(
                AlertItem(
                    alert_id=f"ratelimit:{snap.turn_id}:{snap.rate_limit_retries}",
                    severity="error",
                    title=f"触发限流重试 ×{snap.rate_limit_retries}",
                    detail=f"当前模型 {snap.model_label} 遇到限流重试",
                )
            )
        elif snap.retries >= 2:
            alerts.append(
                AlertItem(
                    alert_id=f"retries:{snap.turn_id}:{snap.retries}",
                    severity="warn",
                    title=f"请求重试 ×{snap.retries}",
                    detail=f"当前回合出现 {snap.retries} 次异常重试",
                )
            )

        if snap.has_route_mismatch:
            alerts.append(
                AlertItem(
                    alert_id=f"route_mismatch:{snap.turn_id}",
                    severity="error",
                    title="模型路由不一致",
                    detail=f"期望 {snap.exact_model_id}，实际返回 {snap.response_model}",
                )
            )

        if snap.unacked_fingerprints > 0:
            alerts.append(
                AlertItem(
                    alert_id=f"fingerprint:{snap.unacked_fingerprints}",
                    severity="warn",
                    title=f"模型指纹变动 ({snap.unacked_fingerprints})",
                    detail="telemetry 检测到未确认的模型指纹变化",
                )
            )

        pool = snap.quotas.get("gemini")
        if pool and pool.five_hour_pct is not None and pool.five_hour_pct < config.LOW_QUOTA_THRESHOLD_PCT:
            bucket = int(pool.five_hour_pct // 5)
            alerts.append(
                AlertItem(
                    alert_id=f"low_quota:gemini:{bucket}",
                    severity="error" if pool.five_hour_pct < 10.0 else "warn",
                    title=f"Gemini 5h 配额仅剩 {pool.five_hour_pct:.1f}%",
                    detail="低于 20% 告警线",
                )
            )

        return alerts

    def _format_active_quota_pill(self, snap: TelemetrySnapshot) -> tuple[str, float | None]:
        pool = snap.quotas.get("gemini")
        if pool and pool.weekly_pct is not None:
            return f"周 {pool.weekly_pct:.0f}%", pool.weekly_pct
        if pool and pool.five_hour_pct is not None:
            return f"5h {pool.five_hour_pct:.0f}%", pool.five_hour_pct
        return "周 --", None
