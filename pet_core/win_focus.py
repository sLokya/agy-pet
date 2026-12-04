"""Windows native helpers: reliably focus Antigravity IDE window and check parent PID."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

import config

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
dwmapi = ctypes.windll.dwmapi

SW_RESTORE = 9
SW_SHOW = 5
VK_MENU = 0x12
KEYEVENTF_KEYUP = 0x0002
ASFW_ANY = 0xFFFFFFFF
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
DWMWA_CLOAKED = 14
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259


def _get_process_exe_basename(pid: int) -> str:
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf_len = wintypes.DWORD(512)
        buf = ctypes.create_unicode_buffer(512)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(buf_len)):
            full = buf.value
            return full.rsplit("\\", 1)[-1].lower()
        return ""
    finally:
        kernel32.CloseHandle(handle)


def _is_window_cloaked(hwnd: int) -> bool:
    cloaked = ctypes.c_int(0)
    res = dwmapi.DwmGetWindowAttribute(
        hwnd,
        DWMWA_CLOAKED,
        ctypes.byref(cloaked),
        ctypes.sizeof(cloaked),
    )
    return res == 0 and cloaked.value != 0


def _find_antigravity_hwnd() -> int | None:
    """Find best visible top-level Antigravity IDE window by exe name first, then title."""
    exe_candidates: list[tuple[int, int]] = []
    title_candidates: list[tuple[int, int]] = []
    keywords = tuple(k.lower() for k in config.ANTIGRAVITY_WINDOW_KEYWORDS)
    target_exes = tuple(e.lower() for e in config.ANTIGRAVITY_EXE_NAMES)

    enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        if _is_window_cloaked(hwnd):
            return True
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if ex_style & WS_EX_TOOLWINDOW:
            return True

        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        area = max(0, rect.right - rect.left) * max(0, rect.bottom - rect.top)
        if area < 40_000 and not user32.IsIconic(hwnd):
            return True

        length = user32.GetWindowTextLengthW(hwnd)
        title = ""
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value

        low_title = title.lower()
        if config.APP_NAME.lower() in low_title:
            return True

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe_name = _get_process_exe_basename(pid.value)

        score = area + (10_000_000 if title else 0)
        if exe_name in target_exes:
            exe_candidates.append((score, hwnd))
        elif any(k in low_title for k in keywords):
            title_candidates.append((score, hwnd))
        return True

    user32.EnumWindows(enum_proc_type(_callback), 0)

    if exe_candidates:
        exe_candidates.sort(key=lambda item: item[0], reverse=True)
        return exe_candidates[0][1]
    if title_candidates:
        title_candidates.sort(key=lambda item: item[0], reverse=True)
        return title_candidates[0][1]
    return None


def focus_antigravity_window() -> bool:
    """Bring the main Antigravity IDE window to the foreground reliably on Windows 10/11."""
    hwnd = _find_antigravity_hwnd()
    if not hwnd:
        return False

    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    else:
        user32.ShowWindow(hwnd, SW_SHOW)

    user32.AllowSetForegroundWindow(ASFW_ANY)

    # Bypass Windows foreground lock cleanly via AttachThreadInput + Alt tap fallback
    fg_hwnd = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
    target_tid = user32.GetWindowThreadProcessId(hwnd, None)

    attached_fg = False
    attached_target = False
    if fg_tid and fg_tid != cur_tid:
        attached_fg = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
    if target_tid and target_tid != cur_tid and target_tid != fg_tid:
        attached_target = bool(user32.AttachThreadInput(cur_tid, target_tid, True))

    try:
        # Momentary topmost toggle + SetForegroundWindow forces Z-order reliably
        user32.SetWindowPos(
            hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
        )
        user32.SetWindowPos(
            hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
        )
        ok = bool(user32.SetForegroundWindow(hwnd))
        if not ok:
            # Classic Win32 Alt-key unlock when foreground lock is active
            user32.keybd_event(VK_MENU, 0, 0, 0)
            user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
            ok = bool(user32.SetForegroundWindow(hwnd))
        user32.BringWindowToTop(hwnd)
        return ok
    finally:
        if attached_target:
            user32.AttachThreadInput(cur_tid, target_tid, False)
        if attached_fg:
            user32.AttachThreadInput(cur_tid, fg_tid, False)


def is_pid_alive(pid: int) -> bool:
    """Return True if a Windows process with the given PID is still running."""
    if pid <= 0:
        return False
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)
