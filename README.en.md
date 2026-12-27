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
| Cloud cannot reach `127.0.0.1` | connection refused from the server | loopback-only service; dispatch on the device |
| Host validation | `403` with an empty body via tunnel or LAN IP | reverse proxy rewriting `Host`/`Origin` to `127.0.0.1:<port>` |
| Port and token drift | new port/token on every restart; stale token returns `401` | observed ports: 39113 → 32877 → 46229 → 18765 |
| Tunnels unstable | cloudflared 429 / TLS EOF, bore.pub timeout, tmole allows one anonymous tunnel | dropped tunnels, back to loopback |
| Intermittent drops | empty bodies / `000` mid-run, retry succeeds | pace calls 2–3 s apart and retry empties |
| Whole transaction aborts | `Conflicting setting: <key>. Check linked sides…` | sides are mirrored and actions can't be bound twice — submit one key at a time |
| `dispatched:true` ≠ applied | every receipt green, UI unchanged | treat it as "handed over", verify visually or after reload |
| Writes do not survive restart | theme, pointer size, ring count, launcher grid, some bindings reverted | re-read after every restart |
| Overlay keeps stale state | hint style / colours "do nothing" | force-stop and reopen the app |
| Vocabulary traps | 触钮 = edge, 闪念/收藏 = sidebar stash, 悬浮球 = floatBall | wrong mapping rewrites the wrong subsystem |
| Pointer colour seemed ignored | `edgeVisualColorArgb` changed, nothing visible | the visible one is `fillColorArgb`, default 10 % alpha |
| No hint colour key | 355 keys, none for the hint colour | hint colour follows the theme; only 4 styles selectable |
| Missing permissions | 8 actions return explicit Chinese reasons | see below |

## Not covered yet

- Items **inside** launchers, sidebar tabs, search panel, widget panel (MCP exposes counts only).
- Binding "open app X" to a gesture (no `LAUNCH_APP` action; package-bearing ids are rejected).
- Screenshot / long-screenshot actions (use the system screenshot ability).
- Animation style or speed (shake and screen-off are on/off; ripple/trail durations are the only timing knobs).
- Sidebar animation type (only blur mode, width/height mode, default tab).
- Floating-pointer style presets (only size, thickness, colours, timings).
- Granting permissions: notification/DND access, camera, usage access.
- Reloading the app after a write, change history, rollback.
- Reading the currently open panel, or verifying an action's visible effect.

48 actions measured: **40 work**, 8 blocked by the three permission groups above.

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
