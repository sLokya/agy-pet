# Agy-Pet — Antigravity 像素 Gemini 猫娘桌面看板

> [English](./README.md) | **简体中文**

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-blue)](#快速安装)
[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-独立原生插件-8B9CF7)](#架构设计)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)](#快速安装)
[![License](https://img.shields.io/badge/License-MIT-green)](./LICENSE)

一个专为 **Google Antigravity IDE** 打造的轻量级 Windows 透明悬浮**像素风 Gemini 猫娘桌宠 + 实时遥测微看板**。

切去浏览器、文档或聊天摸鱼时，只需瞥一眼屏幕角落，就能掌握**并行任务状态、任务完成提醒与 Gemini 剩余周额度**——**完全独立运行，零依赖 `agy-telemetry`**。

---

## 效果预览

| 两段式专属互动立绘 & 裸浮微底栏（深/浅壁纸对比） | 悬停迷你遥测看板 |
| :---: | :---: |
| ![Agy-Pet 专属互动与裸浮底栏](./assets/preview_reactions.png) | ![Agy-Pet 悬停看板](./assets/preview_hud.png) |

---

## 核心特性

### 1. 完全自包含的 Antigravity 独立插件（无需 `agy-telemetry`）
- **内置 Hooks（`hooks.json`）**：毫秒级捕获 `PreInvocation` / `PostInvocation` / `PostToolUse` / `Stop` 事件。
- **内置轻量 LS RPC 采样器（`sidecars/pet-launcher/sampler.mjs`）**：直连 Antigravity 原生 Language Server RPC（`RetrieveUserQuotaSummary`、`GetAllCascadeTrajectories`、`GetCascadeTrajectoryGeneratorMetadata`），仅输出约 3 KB 专用快照。
- **三层自动回退**：优先读取自带快照 → 未启用插件时自动兼容读取 `agy-telemetry` 文件（如有）→ 无数据源时进入**离线陪伴模式**（照常摸头/摸肚子/捏尾巴/预览动作，零报错）。
- **跟随 Antigravity 自动启停**：支持在 Antigravity 插件管理里随时开关，自带单实例防重锁，手动退出后不会死循环重启。

### 2. 极致克制的裸浮微底栏（无突兀大外框）
- 彻底去掉笨重的外层胶囊，仅保留紧贴鞋底的极简像素元素：
  - **左侧彩色状态点**：青=思考中、蓝紫=敲工具、淡紫=子代理、绿=Codex、金=任务完成、红=告警、暗紫=待命。
  - **右侧高对比度带框 Gemini 周额度条**：深色外描边 + 亮淡紫内框 + 磨砂蓝灰空槽，精确 **5 等分刻度（1 格 = 1 天 = 20%）**，无数字干扰，深浅壁纸同样清晰（`<45%` 转琥珀、`<20%` 转珊瑚红）。
- 悬停微底栏（`0ms`）或悬停猫娘静止 `500ms` 展开迷你看板，展示**并行/近期任务队列**、**Gemini 5h / 周剩余额度与重置倒计时**，以及单行性能条（`TPS · TTFT · 缓存命中率 · 上下文占比`）。

### 3. 六大状态全局部像素动画（脚底贴地，零廉价浮沉）
- **`IDLE`（12 帧 + 5 种自主待机动作）**：蓬松尾巴柔顺摇摆 + 左右猫耳独立轻抖 + 呆毛微晃 + 自然眨眼 + 发饰星光滑过；空闲时还会自主穿插**走走停停散步**（托盘可开关“自由走动”）、**手搭凉棚左右张望**、**高举双臂伸懒腰**、**猫爪逗四芒星**、**清醒坐下发呆**。
- **`THINKING`（8 帧）**：眼神悄悄上瞥 + 托腮手指轻点 + 头顶绕椭圆旋转的像素 `?` 光环与双星点。
- **`TOOL_RUNNING`（8 帧）**：左右手交替敲击全息键盘 + 按键火花 + 键盘受力微回弹；当 **≥2 个任务并行**时自动切高频连击，身边浮现对应任务颜色的环绕星屑。
- **`DONE`（8 帧）**：比耶手 8 字挥舞 + 四芒星烟花（全部做完欢呼 `8s`；若后台还有并行任务，短欢呼 `3.5s` 后丝滑切回继续打工）。
- **`ALERT`（6 帧）**：双手慌张挥动 + 双垂耳抖动 + 两段式滑落汗珠 + 弹跳 `!`。
- **`SLEEPING`（8 帧）**：连续空闲 10 分钟进入打盹，坐姿平滑慢呼吸 + 梦中耳尖微动 + 飘升 `zZz`（点一下立刻叫醒）。

### 4. 分部位两段式专属立绘互动 & 降噪提醒
- **摸头**：`贴耳 ^ ^ 眯眼捧手享受` → `双手捧脸 :3 红晕撒娇回味` + 描边大号像素爱心（3 秒连摸 3 下延长撒娇与爱心雨）。
- **摸肚子**：`> < 脸红怕痒双手捂肚缩肩` → `傲娇叉腰鼓腮瞪眼`（工作态戳肚子先害羞抗议再进 3.5s 极速敲键 Turbo）。
- **摸尾巴**：`大尾巴瞬间炸毛 + 雷电火花 + 小虎牙猫爪哈气` → `坐地双手抱紧尾巴委屈护尾`。
- **戳四芒星发饰**：俏皮歪头 wink + 爆散 Gemini 四色像素星芒。
- **拖拽物理**：拎起拖动时随横向速度物理钟摆倾斜，松手落地带果冻回弹，自动吸附屏幕边缘并记忆位置。
- **双击切回 IDE**：按进程名 `Antigravity.exe` 精准定位主窗，绕开 Win11 前台锁一键切回。
- **只提醒“任务做完”**：过滤普通短回合聊天 `Stop`，仅在实质/多步/并行/子任务完成时弹气泡；右键菜单可选 **`点击消失（常驻）` / `5s` / `10s` / `20s`**。

---

## 快速安装（Windows 10/11）

**前置要求**：Windows 10/11、Python 3.10+、Node.js（Antigravity 插件运行环境自带）。

### 方式一：一键安装为 Antigravity 插件（推荐）
```powershell
git clone https://github.com/sLokya/agy-pet.git "$env:USERPROFILE\.gemini\config\plugins\agy-pet"
cd "$env:USERPROFILE\.gemini\config\plugins\agy-pet"
.\install.ps1
```
安装脚本会自动在插件内创建隔离的 `.venv`、安装 `PySide6` 与 `Pillow` 并立即拉起桌宠。之后**重启一次 Antigravity** 即可自动跟随启停。

### 方式二：独立源码体验（不装插件）
```powershell
git clone https://github.com/sLokya/agy-pet.git
cd agy-pet
python -m pip install -r requirements.txt
.\launch_pet.vbs
```

---

## 键鼠操作速查

| 操作 | 效果 |
|---|---|
| **悬停微底栏** | `0ms` 立刻展开迷你看板 |
| **悬停猫娘本体** | 静止 `500ms` 展开看板（期间点击逗猫会自动取消展开，不误弹） |
| **单击微底栏 / 红色 `!`** | 钉住或收起看板 / 查看告警 |
| **单击头顶 / 肚子 / 尾巴 / 发饰** | 触发对应部位两段式专属立绘互动 |
| **双击猫娘** | 立刻切回 Antigravity IDE 主窗口 |
| **左键拖动** | 自由移动并吸附屏幕边缘（自动记住坐标） |
| **右键 / 托盘菜单** | 隐藏/显示、始终置顶、锁定位置、勿扰模式、设置气泡消失方式、切换皮肤、**预览状态/测试动作**、退出 |

---

## 自定义皮肤

在 `skins/<皮肤目录名>/` 下放入 `skin.json` 与透明底 PNG 精灵图（每个状态支持单张或动画帧数组，可选配置 `reactions` 专属互动图），即可在 **右键 → `切换皮肤`** 实时热切换。

`tools/` 目录附带绿幕切图与动作生成脚本：
- `tools/slice_sprites.py`：2×3 绿幕自动泛洪抠图 + JPEG 溢色消除 + 底部基准对齐
- `tools/slice_reactions.py`：2×3 互动立绘切图脚本
- `tools/build_anim_frames.py`：程序化多帧局部像素小动作生成脚本

---

## 架构设计

```text
agy-pet/
├── plugin.json / hooks.json       # Antigravity 原生插件清单与 Hook 注册
├── sidecars/pet-launcher/
│   ├── sidecar.json               # 托管 Sidecar 描述
│   ├── hook_tracker.mjs           # 毫秒级 Hook 事件写入器
│   ├── sampler.mjs                # 3 个原生 LS RPC 采样器（~3 KB 快照）
│   └── launcher.mjs               # 相对路径 .venv 启动与生命周期联动
├── main.py / config.py            # 单实例入口与集中配置
├── pet_core/                      # 无 Qt 依赖核心层
│   ├── schema.py                  # 纯数据契约
│   ├── telemetry_reader.py        # 三层读取（独立快照 -> 兼容回退 -> 离线模式）
│   ├── state_machine.py           # 状态机、任务完成判定、唤醒与预览覆写
│   ├── sprite_loader.py           # 可换皮肤、多帧与互动立绘加载器
│   ├── prefs_store.py             # 偏好原子持久化
│   └── win_focus.py               # Win10/11 Antigravity 主窗置前
├── pet_ui/                        # PySide6 透明悬浮 UI 层
│   ├── app_controller.py          # 薄编排层
│   ├── pet_window.py              # 透明置顶窗与果冻物理变换
│   ├── interaction_engine.py      # 热区判定、两段式演出与粒子引擎
│   ├── fx_renderer.py             # 裸浮微底栏、高对比周额度条与像素特效
│   ├── hover_panel.py             # 并行任务队列与 Gemini 额度面板
│   ├── bubble_widget.py           # 任务完成与告警气泡
│   ├── tray_controller.py         # 系统托盘与右键菜单
│   └── telemetry_worker.py        # 后台 QThread 轮询器
└── skins/gemini-catgirl/          # 默认像素 Gemini 猫娘皮肤包
```

---

## 开源协议

[MIT](./LICENSE)
