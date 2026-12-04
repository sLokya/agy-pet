# Agy-Pet — Pixel Gemini Desktop Companion for Antigravity

> **English** | [简体中文](./README.zh-CN.md)

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-blue)](#quick-install)
[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-Standalone%20Plugin-8B9CF7)](#architecture)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)](#quick-install)
[![License](https://img.shields.io/badge/License-MIT-green)](./LICENSE)

A lightweight, frameless transparent **pixel-art Gemini catgirl desktop pet & live telemetry HUD** for **Google Antigravity IDE**.

Stay aware of parallel agent tasks, subagents, task completions, and your remaining Gemini weekly quota at a single glance — even when you switch away from the IDE — with **zero dependency on `agy-telemetry`**.

---

## Preview

| 2-Stage Bespoke Reactions & Bare Floating Micro-Bar (Dark / Light Wallpapers) | Hover Mini Telemetry HUD |
| :---: | :---: |
| ![Agy-Pet Bespoke Reactions & Bare Micro-Bar](./assets/preview_reactions.png) | ![Agy-Pet Hover HUD](./assets/preview_hud.png) |

---

## Key Features

### 1. 100% Standalone Antigravity Plugin (Zero `agy-telemetry` Dependency)
- **Built-in Hooks (`hooks.json`)**: Captures millisecond `PreInvocation` / `PostInvocation` / `PostToolUse` / `Stop` events.
- **Built-in Lightweight LS RPC Sampler (`sidecars/pet-launcher/sampler.mjs`)**: Queries Antigravity's native Language Server RPCs (`RetrieveUserQuotaSummary`, `GetAllCascadeTrajectories`, `GetCascadeTrajectoryGeneratorMetadata`) and writes a tiny ~3 KB snapshot.
- **3-Tier Automatic Fallback**: Uses native `agy-pet` snapshot first → falls back to `agy-telemetry` scratch files if present → runs cleanly in **Offline Companion Mode** when Antigravity is closed.
- **Lifecycle Sync**: Auto-starts with Antigravity (single-instance protected), can be toggled in Antigravity's Plugins Manager, and respects manual exit without respawn loops.

### 2. Minimalist Bare Floating Micro-Bar (No Bulky Box)
- Floats right under her shoes with **zero outer capsule**:
  - **Left — Color-Coded Parallel Task Dots**: Cyan (`Thinking`), Periwinkle (`Tool Running`), Lavender (`Subagent`), Emerald (`Codex`), Gold (`Task Done`), Coral (`Alert`), Muted (`Idle`).
  - **Right — High-Contrast Framed Gemini Weekly Quota Bar**: Clean visual proportion split into **5 equal daily segments (20% = 1 workday per segment)** with zero noisy digits (shifts amber `<45%` and coral `<20%`).
- Hover the micro-bar (`0ms`) or linger on the catgirl (`500ms`) to expand the full telemetry card with parallel task list, exact **Gemini 5h / Weekly** remaining % & reset countdowns, and a compact single-line performance readout (`TPS · TTFT · Cache Hit · Context`).

### 3. Grounded Multi-Frame Pixel Animations
All 6 telemetry states use bespoke local limb/prop pixel animations with feet firmly planted (no cheap whole-body bouncing):
- **`IDLE` (12 frames + 5 autonomous behaviors)**: Smooth tail wag, independent cat-ear twitches, ahoge sway, hairclip star glint, natural eye blink — plus autonomous **strolling & stopping** (toggleable in tray), **looking around left/right**, **lazy cat stretch**, **playing with a floating Gemini star**, and **relaxed awake sitting**.
- **`THINKING` (8 frames)**: Subtle upward eye glance, chin-finger tap, orbiting 3D pixel `?` halo + dual Gemini stars overhead.
- **`TOOL_RUNNING` (8 frames)**: Alternating left/right hands tapping the holographic keyboard, key flash sparks, keyboard micro-recoil; automatically accelerates + spawns orbiting task wisps when `>=2` parallel tasks run.
- **`DONE` (8 frames)**: Cheerful peace-sign wave + star sparkles (brief `3.5s` cheer if background tasks are still running, `8s` full celebration when all clear).
- **`ALERT` (6 frames)**: Nervous fluttering hands, drooping ear twitch, falling sweat drop, pulsing `!`.
- **`SLEEPING` (8 frames)**: Triggered after 10 min idle; gentle anchored breathing, dreaming ear twitch, floating `zZz` (1 click wakes her right up).

### 4. Interactive Hit-Zone Reactions & Smart Alerts
- **Head Pat**: `Blissful ^ ^ ear-fold smile` → `Affectionate :3 cheek-cupping purr` + pixel hearts (3x combo extends heart shower).
- **Belly Poke**: `Ticklish > < tummy cover` → `Tsundere hands-on-hips pout` (in working mode, triggers 3s Turbo typing).
- **Tail Pinch**: `Startled bristled giant tail hiss` → `Sitting protective tail hug with teary glare`.
- **Star Hairclip Tap**: Cheeky wink + Gemini 4-color pixel star burst.
- **Drag & Drop**: Velocity-driven pendulum tilt while dragging, elastic landing squish on release, automatic screen-edge snap & position persistence.
- **Double-Click**: Reliably focuses/restores your `Antigravity.exe` window on Windows 10/11.
- **Noise-Free Task Alerts**: Ignores trivial short conversational turns; notifies only when substantive/parallel/subagent tasks finish. Configurable dismiss mode in tray menu (`Click to dismiss` / `5s` / `10s` / `20s`).

---

## Quick Install (Windows 10/11)

**Requirements**: Windows 10/11, Python 3.10+, Node.js (bundled with Antigravity plugin runtime).

### Option A: One-Click Install (Recommended)
```powershell
git clone https://github.com/sLokya/agy-pet.git "$env:USERPROFILE\.gemini\config\plugins\agy-pet"
cd "$env:USERPROFILE\.gemini\config\plugins\agy-pet"
.\install.ps1
```
Restart Antigravity once — Agy-Pet will now launch and exit automatically with Antigravity.

### Option B: Standalone Run (Without Auto-Start)
```powershell
git clone https://github.com/sLokya/agy-pet.git
cd agy-pet
python -m pip install -r requirements.txt
.\launch_pet.vbs
```

---

## Controls & System Tray

| Action | Behavior |
|---|---|
| **Hover micro-bar** | Instantly expands mini telemetry HUD (`0ms`) |
| **Hover catgirl** | Expands HUD after `500ms` linger (cancelled if you click to interact) |
| **Click micro-bar / `!` badge** | Pins or unpins the telemetry HUD |
| **Click head / belly / tail / hairclip** | Triggers bespoke 2-stage interactive reactions |
| **Double-click catgirl** | Brings Antigravity IDE window to the foreground |
| **Left-drag** | Move anywhere on desktop (snaps to screen edges, auto-saved) |
| **Right-click / System tray** | Toggle visibility, always-on-top, lock position, Do-Not-Disturb, bubble dismiss timer, switch skins, **Preview States / Test Actions**, quit |

---

## Custom Skins

Drop any new skin folder under `skins/<your-skin-id>/` containing `skin.json` and transparent PNG sprites (supports both single PNG and frame arrays per state, plus optional `reactions` map). Pick it live from **Right-Click → Switch Skin**.

Helper scripts for building crisp chroma-keyed skins from 2×3 green-screen sheets are included in `tools/`:
- `tools/slice_sprites.py` — 2×3 telemetry state slicer with green-screen flood-fill & JPEG despill
- `tools/slice_reactions.py` — 2×3 reaction pose slicer
- `tools/build_anim_frames.py` — procedural local animation generator

---

## Architecture

```text
agy-pet/
├── plugin.json / hooks.json       # Native Antigravity plugin & lifecycle hooks
├── sidecars/pet-launcher/
│   ├── sidecar.json               # Antigravity managed sidecar descriptor
│   ├── hook_tracker.mjs           # Millisecond hook event writer
│   ├── sampler.mjs                # 3-RPC LS telemetry sampler (~3 KB snapshot)
│   └── launcher.mjs               # Relative-path .venv launcher & lifecycle sync
├── main.py / config.py            # Single-instance entry point & centralized config
├── pet_core/                      # Framework-agnostic core (zero Qt imports)
│   ├── schema.py                  # Pure dataclasses & state contracts
│   ├── telemetry_reader.py        # 3-tier reader (standalone -> fallback -> offline)
│   ├── state_machine.py           # Priority state machine, task completion & preview
│   ├── sprite_loader.py           # Swappable skins & multi-frame/reaction loader
│   ├── prefs_store.py             # Atomic JSON preference persistence
│   └── win_focus.py               # Win10/11 Antigravity.exe foreground focus
├── pet_ui/                        # PySide6 transparent UI layer
│   ├── app_controller.py          # Thin single-point orchestrator
│   ├── pet_window.py              # Frameless transparent window & physics transform
│   ├── interaction_engine.py      # Hit-zone routing, 2-stage sequences & particles
│   ├── fx_renderer.py             # Bare micro-bar, high-contrast gauge & pixel FX
│   ├── hover_panel.py             # Parallel task queue & Gemini quota HUD
│   ├── bubble_widget.py           # Task completion & alert speech bubble
│   ├── tray_controller.py         # Tray icon & context menu
│   └── telemetry_worker.py        # Off-UI-thread QThread poller
└── skins/gemini-catgirl/          # Default Gemini-chan pixel-art skin pack
```

---

## License

[MIT](./LICENSE)
