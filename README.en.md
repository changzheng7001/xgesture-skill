**Language**: [简体中文](README.md) | English

# xgesture-skill

An agent skill for driving the MCP service built into **XGesture** (`com.slideindex.app`) on Android.

XGesture ships a companion MCP server (`com.slideindex.app.mcp`) exposing 7 tools, 355 setting keys and 48 actions. This skill handles:

- channel selection (device loopback first; tunnels need a Host-rewriting proxy and are not recommended)
- the port/token rotation on every restart, and the service's intermittent dropped connections
- safe writes (mirrored sides conflict, whole-transaction aborts, settings reverting after restart)
- the known traps, and an honest list of what simply does not exist yet

## Quick start

The server only listens on the device loopback, so run the client **on the device**:

```bash
export XG_PORT=18765          # port shown by the XGesture MCP page
export XG_TOKEN="<token>"     # Bearer token on the same page

python3 scripts/xg_client.py status
python3 scripts/xg_client.py actions
python3 scripts/xg_client.py set edge.hintStyle=WAVE
python3 scripts/xg_client.py run OPEN_STASH_PANEL
```

Standard library only — no dependencies.

## Why not a tunnel by default

The server validates the `Host` header (DNS-rebinding protection): any non-loopback Host gets an empty `403`. We did get a tmole tunnel plus a local reverse proxy working, but it costs an extra hop, exposes a device-control API to the internet, and depends on the tunnel staying up. Loopback direct is simpler and steadier.

## What it can do

- **Change settings**: edge thresholds and width, float-ball size/opacity/position, theme palette, app-index columns, quick-launcher grid, ring count and capacity, hint style, pointer colours and timings.
- **Bind gestures**: map a direction to back, home, notification panel, sidebar, any of the launchers.
- **Fire actions**: media transport, volume/brightness, flashlight (needs permission), back/home/recents, notification panel, quick settings, search panel, quick wheel, honeycomb/ring/holographic launchers, app drawer, floating pointer, magnifier, screen draw — 48 in total.

## Where we got stuck

| Trap | Symptom | Resolution |
|---|---|---|
| Whole transaction aborts | `Conflicting setting: <key>. Check linked sides…` | sides are mirrored and actions can't be bound twice — submit one key at a time |
| `dispatched:true` ≠ applied | every receipt green, UI unchanged | treat it as "handed over", verify visually or after reload |
| Overlay keeps stale state | hint style / colours "do nothing" | force-stop and reopen the app |
| Vocabulary traps | 触钮 = edge, 闪念/收藏 = sidebar stash, 悬浮球 = floatBall | wrong mapping rewrites the wrong subsystem |
| Pointer colour seemed ignored | `edgeVisualColorArgb` changed, nothing visible | the visible one is `fillColorArgb`, default 10 % alpha |
| No hint colour key | 355 keys, none for the hint colour | hint colour follows the theme; only 4 styles selectable |
| Only the edge needs a restart | `edge.leftEnabled` / `edge.rightEnabled` switched off but the edges still respond; `edge.*.defaultWidthDp` set to 0 changes nothing | `floatBall`, `corner`, `shake`, `backTap`, `faceDown` all apply live; only the left/right `edge` needs an app restart; `defaultWidthDp` is a default-width template, not the trigger zone; the MCP has no reload call |
| `configure` rejects a mismatched component name | `request` = "change the touch-button theme colour" → "目标不匹配：请求涉及 触钮，当前选择了 交互与外观"; naming the settings section instead is parsed as two targets | the component in `request` must match the key's owner exactly — simplest is to drop the component and just say "改主题配色" |
| `guide` returns nothing for vague words | query "颜色" gives count 0 | use an empty query to list groups, or the component name shown in the app |
| Reported locations can be wrong | `edge.wave.*` reports `location: 首页 › 波浪`, and the app's own search shows the same truncated path | the real path is 首页 › 快捷手势 › 手势动画 › 动画风格 › 波浪 — treat `location` as a hint, not ground truth |
| `edit_panel` removes but cannot re-add | `remove` deleted `com.slideindex.app.mcp` from the panel, yet `add` / `set` on the same package fail with "Use a launchable app from `xgesture_list_apps`" | the app allows it by hand, the MCP allow-list is narrower — never test `remove` on such an item, it cannot be restored from MCP |
| Screenshots cannot be bound | binding `SCREENSHOT` to an edge slot fails with "Unsupported action for this slot"; `action_guide` reports `canBind=false`, `kind=capture` | it can only be triggered by the MCP — and a smart screenshot does not exist either — pinning the shot is the point of it, and region/scrolling capture and text pick-up are missing too |

**Bottom line**: the MCP surface does not cover the app. The goal should be that most of what you can do by hand is reachable through MCP — right now the gap is obvious.

## Not covered yet

The new build (476 keys / 18 tools) closed most of the previous gaps. What is still missing:

- Screenshots can only be triggered by the MCP, not bound: `SCREENSHOT` is a capture action with `canBind=false`, so binding it to an edge slot fails with "Unsupported action for this slot". Long screenshots still do not exist.
- Refreshing overlays does not actually work — `refresh_overlays` returns `applied:true` but toggles and hint styles still need a manual app restart.
- No global on/off — 476 keys hold only seven per-module switches (edge left/right, floatBall, shake, backTap, faceDown, corner); there is no "disable everything".
- Permissions can be opened, not granted — `open_permission_settings` jumps to DND / USAGE / CAMERA / BRIGHTNESS, the tap is still manual.
- An action's visible effect cannot be verified; `panel_state` only reports whether a panel is showing.
- No deep links into app pages: `LAUNCH_APP:<package>` only launches the app; there is no `scheme://` or intent jump, so a second-level page such as 学习通's scanner has to be tapped inside the app (anything the app can do should be reachable from MCP — this part is still missing).

Closed since the previous list: panel item editing and ordering (`get_panel` / `edit_panel` — Clash Plus was added to `quickLauncher:0`), binding "open app X" (`LAUNCH_APP:<package>`), pointer presets (COMPACT / HIGH_CONTRAST / PRESENTATION), sidebar animation and duration (SPRING / SLIDE / INSTANT, 80–800 ms), screen-off animation style and duration, honeycomb animation speed, change history and undo (`change_history` / `undo`), reading the current panel (`panel_state` / `get_panel`).

48 actions measured: **40 work**, 8 need the permission groups above.

## Files

```
.
├── SKILL.md                 # skill body (English)
├── SKILL.zh.md              # skill body (Chinese)
├── README.md
├── README.en.md
├── .env.example
└── scripts/
    └── xg_client.py         # zero-dependency MCP client
```

## License

MIT
