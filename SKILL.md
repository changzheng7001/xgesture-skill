---
name: xgesture
description: Drive the XGesture (X手势) Android app through its built-in MCP service - read/patch its 355 settings, list and fire its 48 built-in actions (media, volume, brightness, back/home/recents, panels, launchers, floating pointer), and bind gestures. Use it when the user asks to change gesture settings, rebind an edge/float-ball/touch-button gesture, or trigger an action such as opening the sidebar, app drawer, ring launcher or notification panel.
---

> 中文版见 [SKILL.zh.md](SKILL.zh.md)

# XGesture MCP Skill

XGesture is an Android gesture app (`com.slideindex.app`) that ships a companion MCP server (`com.slideindex.app.mcp`). The server listens on the **device loopback only**, exposes 7 tools, 355 settings keys and 48 actions. This skill makes that server usable from an agent.

## 1. Pick a channel first

| Priority | Channel | How | Notes |
|---|---|---|---|
| 1 (preferred) | Device loopback | Run the client inside the device Linux env via `stepclaw.exec` | Only reliable channel. No public exposure. |
| 2 (fallback) | Public tunnel + Host-rewrite proxy | tmole/cloudflared to a local proxy that rewrites `Host`/`Origin` to `127.0.0.1:<port>` | Fragile, and exposes a device-control API to the internet. Avoid. |

The server **validates the Host header** (DNS-rebinding protection): any request whose `Host` is not the loopback address is rejected with `403` (empty body). That is why a tunnel or a LAN IP does not work out of the box, and why channel 1 is the default.

## 2. Dispatching on the device (pitfalls)

- `nodes(action=invoke, invokeCommand="stepclaw.exec", ...)` needs the undocumented `bash` tool and an **argv array**:
  `{"tool":"bash","command":["sh","-c","..."]}`. A plain string fails with `command must be non-empty array`.
- The node invoke call times out at roughly **5–10 s** regardless of `invokeTimeoutMs`. Anything longer (a 48-action sweep, a tunnel handshake) must run with `setsid nohup ... &` and be polled from a log file.

## 3. Where the parameters come from

| Parameter | Location | Notes |
|---|---|---|
| port | `XG_PORT` in the device-side conf | **Changes on every app restart** (observed: 39113 → 32877 → 46229 → 18765) |
| token | `XG_TOKEN` in the device-side conf | Also rotates on restart. A stale token returns `401` |

Keep a tiny conf on the device (e.g. `~/.local/bin/xgesture-mcp.conf`) plus the client in `scripts/`, so a port/token rotation is a one-line edit.

## 4. Probe health

```sh
curl -s -m 5 -o /dev/null -w '%{http_code}' \
  -X POST "http://127.0.0.1:${XG_PORT}/mcp" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -H "Authorization: Bearer ${XG_TOKEN}" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"probe","version":"1"}}}'
```

- `200` service up, token valid.
- `401` service up, token rotated — ask for the new one, do not retry.
- `403` you are reaching it through a non-loopback Host.
- `000` connection dropped. **This happens intermittently even when healthy** — see pitfalls.

## 5. Tools

| Tool | Purpose |
|---|---|
| `xgesture_status` | version, accessibility connection, session grants (`allowWrite`, `allowActions`, `allowApps`) |
| `xgesture_list_setting_groups` | setting groups with counts (edge 161, floatBall 50, pointer 76, corner 22, …) |
| `xgesture_settings_schema` | JSON schema: type, ranges and enums for all 476 keys |
| `xgesture_get_settings` | read current values (pass `keys` to filter) |
| `xgesture_update_settings` | patch `{changes:{key:value}}`; bindings take an action id, `NONE` clears |
| `xgesture_list_actions` | 48 action ids with labels, availability and the missing-permission reason |
| `xgesture_run_action` | fire one action (`{"action":"HOME"}`) |
| `xgesture_list_apps` | search installed apps → `packageName` + label |
| `xgesture_launch_app` | launch an app by `packageName` |
| `xgesture_get_panel` | list panels, or dump one panel's items (omit `panel` to discover ids) |
| `xgesture_edit_panel` | `add` / `set` / `move` / `remove` / `grid` items by `packageName` or `action` |
| `xgesture_panel_state` | which panels are currently visible |
| `xgesture_close_sidebar` | close the sidebar |
| `xgesture_pointer_preset` | apply a pointer preset (COMPACT / HIGH_CONTRAST / PRESENTATION) |
| `xgesture_change_history` | list recent settings changes |
| `xgesture_undo` | undo a change by `id` |
| `xgesture_refresh_overlays` | ask the app to re-apply settings (does not really refresh — see pitfalls) |
| `xgesture_open_permission_settings` | open a permission page (DND / USAGE / CAMERA / BRIGHTNESS) |

Client usage:

```bash
export XG_PORT=18765
export XG_TOKEN="<token>"

python3 scripts/xg_client.py status
python3 scripts/xg_client.py groups
python3 scripts/xg_client.py get edge.hintStyle floatBall.enabled
python3 scripts/xg_client.py set edge.hintStyle=WAVE floatBall.sizeDp=36
python3 scripts/xg_client.py actions
python3 scripts/xg_client.py run OPEN_STASH_PANEL
```

## 6. Writing settings safely

1. **One key (or one small group) per request.** A conflicting key aborts the whole transaction with `Conflicting setting: <key>. Check linked sides and existing gesture rules.` Left and right sides are **mirrored**: setting one side also changes the other, and the same launcher cannot be bound twice.
2. **`dispatched:true` is a dispatch receipt, not proof.** It means the action was handed to the app. Whether the UI actually changed needs a visual check; missing permissions come back as an explicit Chinese error instead.
3. **Writes may not survive an app restart.** Observed: theme palette, pointer sizes, ring count, quick-launcher grid and several gesture bindings reverted to defaults after the app was restarted. Re-read after a restart before trusting a config.
4. **The running overlay often keeps stale state.** Hint style, colors and new bindings sometimes only apply after the app is force-stopped and reopened. If a change "does nothing", reload before concluding the setting is wrong.

## 7. Known pitfalls

- **Intermittent dropped connections.** Sequentially calling `tools/call` fast returns empty bodies / `000` mid-run; retrying the same call after ~2 s succeeds. Pace calls at 2–3 s and retry empties.
- **Batch sweeps must be slow.** 48 actions × 2 s in the background works; 48 in a tight loop loses roughly a third of them.
- **`pointer.fillColorArgb` is the visible pointer colour**, and it defaults to `0x19000000` (10 % alpha) — the pointer looks black until you give it a real alpha. `edgeVisualColorArgb` only tints the pointer's edge visual.
- **There is no colour key for the edge hint.** Hint colour follows the theme (`theme.palette` / `theme.dynamicColor`); only `edge.hintStyle` (WAVE / CAPSULE / BUBBLE / ANDROID) is selectable.
- **Users have their own vocabulary.** "触钮" = edge gestures; "闪念" / "收藏" = the sidebar's stash tab (`OPEN_STASH_PANEL`); "悬浮球" = `floatBall`. Mapping these wrong rewrites the wrong subsystem.
- **Action labels differ from docs.** `OPEN_STASH_PANEL` is labelled 侧边栏, `VOLUME_PANEL` is 扩展面板, `TOGGLE_DOCK` only toggles the minimise-dock (nothing to show when no app is minimised).
- **No app-launch action.** `LAUNCH_APP:com.foo` / `OPEN_APP:com.foo` are rejected with `Unsupported action for <key>`.
- **Panel contents are private.** Which apps sit inside the ring / honeycomb / quick launcher / sidebar is not exposed — only counts and capacities (`quickLauncher.rows|columns`, `dragDropFlow.ring*Capacity`).

- **Only the left/right edge needs a restart.** `floatBall.enabled`, `corner.enabled`, `shake.enabled`, `backTap.enabled` and `faceDown.enabled` all apply live, while `edge.leftEnabled` / `edge.rightEnabled` only really stop after an app restart. `edge.*.defaultWidthDp` is a default-width template, not the runtime trigger zone (0 does nothing), and the MCP has no reload call.

- **`configure` needs the component name to match the key's owner, exactly.** `request: "把触钮主题配色改成鲜艳"` with `theme.palette` fails with `目标不匹配 … 当前选择了「交互与外观」`, and naming the settings section instead parses as two targets. Drop the component and say `改主题配色`. In the same vein, `guide` matches on app vocabulary: `颜色` returns nothing, an empty query lists the groups.

- **`location` metadata can be truncated or wrong.** `edge.wave.*` reports `首页 › 波浪`, while the real path is `首页 › 快捷手势 › 手势动画 › 动画风格 › 波浪`; the app's own search shows the same wrong path. Use `location` as a hint and confirm the menu in the app.
- **`edit_panel` can remove items it cannot add.** `remove` works on `com.slideindex.app.mcp`, but `add` / `set` with that package fail with `Use a launchable app from xgesture_list_apps` — the MCP allow-list is narrower than the app's own picker. Removing such an item is irreversible from MCP.
- **Capture actions run but cannot bind.** `SCREENSHOT` reports `kind: capture` and `canBind: false`; binding it to an edge slot returns `Unsupported action for this slot`. Smart screenshots are absent — pinning the shot is what defines them — as are region/scrolling capture and text pick-up.

## 8. Not covered (gaps left in the 476-key build)

- Screenshots can be run but not bound: `SCREENSHOT` has `canBind=false` (capture kind) and fails with "Unsupported action for this slot"; there is no long screenshot.
- Overlay refresh: the tool exists and reports `applied:true`, yet toggles and hint styles still need an app restart.
- No global switch: only seven per-module booleans (`edge.leftEnabled`, `edge.rightEnabled`, `floatBall.enabled`, `shake.enabled`, `backTap.enabled`, `faceDown.enabled`, `corner.enabled`).
- Permissions can be opened (`open_permission_settings`) but not granted.
- No generic way to verify an action's visible effect; `panel_state` only covers panels.
- Deep links into app pages: `LAUNCH_APP:<package>` launches the package only — no `scheme://` / intent jump, so in-app screens (a scanner, a detail page) cannot be opened directly.

Closed in this build: panel item editing (`get_panel` / `edit_panel`), `LAUNCH_APP:<package>` bindings, pointer presets, `sidebar.animation` / `sidebar.durationMs`, screen-off animation style/duration, `honeycomb.animationSpeed`, `change_history` / `undo`, `panel_state`.

## 9. Version notes

`1.99.7` grew from 6 tools / 218 settings / 39 actions to 7 tools / 355 settings / 48 actions. `xgesture_list_setting_groups` and the `sidebar.*` / `corner.*` / `searchPanel.*` / `widgetPanel.*` groups are new; older builds cannot open the sidebar at all.
