---
name: xgesture
description: 通过 XGesture（X手势）Android 应用内置的 MCP 服务操控它——读写 355 项设置、列出并执行 48 个内置动作（媒体、音量、亮度、返回/主屏/多任务、各类面板与启动器、悬浮指针），以及绑定手势。当用户要求修改手势设置、改绑边缘/悬浮球/触钮手势，或触发打开侧边栏、应用抽屉、圆环启动器、通知面板这类动作时使用。
---

> English version: [SKILL.md](SKILL.md)

# XGesture MCP 技能

XGesture 是 Android 手势应用（`com.slideindex.app`），带一个配套 MCP 服务（`com.slideindex.app.mcp`）。服务**只监听设备回环**，暴露 7 个工具、355 个设置键、48 个动作。本技能负责把它变成 Agent 能用的东西。

## 1. 先选通道

| 优先级 | 通道 | 做法 | 说明 |
|---|---|---|---|
| 1（首选） | 设备回环直连 | 在设备 Linux 环境里通过 `stepclaw.exec` 执行客户端 | 唯一可靠通道，不对外暴露 |
| 2（兜底） | 公网隧道 + 改写 Host 的代理 | tmole/cloudflared 指向本地代理，把 `Host`/`Origin` 改写成 `127.0.0.1:<port>` | 不稳定，且等于把手势控制 API 暴露到公网，尽量别用 |

服务会**校验 Host 头**（DNS rebinding 防护）：`Host` 不是回环地址时直接 `403`（空 body）。所以隧道、局域网 IP 都不能直连，这也是回环直连被排首选的原因。

## 2. 在设备上派发命令（坑）

- `nodes(action=invoke, invokeCommand="stepclaw.exec", ...)` 需要未公开的 `bash` 工具，且 `command` 必须是 **argv 数组**：
  `{"tool":"bash","command":["sh","-c","..."]}`。传字符串会报 `command must be non-empty array`。
- 单次 invoke 大约 5–10 秒就超时，`invokeTimeoutMs` 调大也压不住。超过这个时间的活（48 动作全扫、起隧道）必须 `setsid nohup ... &` 后台跑，再轮询日志。

## 3. 参数从哪来

| 参数 | 位置 | 说明 |
|---|---|---|
| 端口 | 设备侧配置里的 `XG_PORT` | **每次重启 App 都会变**（实测：39113 → 32877 → 46229 → 18765） |
| Token | 设备侧配置里的 `XG_TOKEN` | 同样会轮换；旧 token 返回 `401` |

建议在设备上放一个极简 conf（如 `~/.local/bin/xgesture-mcp.conf`），配合 `scripts/` 里的客户端，端口/token 变了改一行就行。

## 4. 探活

```sh
curl -s -m 5 -o /dev/null -w '%{http_code}' \
  -X POST "http://127.0.0.1:${XG_PORT}/mcp" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -H "Authorization: Bearer ${XG_TOKEN}" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"probe","version":"1"}}}'
```

- `200` 服务在、token 有效。
- `401` 服务在、token 换了——直接找用户要新的，别重试。
- `403` 你是通过非回环 Host 访问的。
- `000` 连接被断。**服务健康时也会偶发**，见下方坑位。

## 5. 工具

| 工具 | 作用 |
|---|---|
| `xgesture_status` | 版本、无障碍连接、本次会话授权（`allowWrite`、`allowActions`、`allowApps`） |
| `xgesture_list_setting_groups` | 设置分组与项数（edge 161、floatBall 50、pointer 76、corner 22 …） |
| `xgesture_settings_schema` | 476 个键的类型、范围、枚举 |
| `xgesture_get_settings` | 读当前值（可传 `keys` 过滤） |
| `xgesture_update_settings` | 批量改 `{changes:{键:值}}`；绑定项填动作 ID，`NONE` 清除 |
| `xgesture_list_actions` | 48 个动作的 ID、中文名、是否可用、缺哪个权限 |
| `xgesture_run_action` | 执行一个动作（`{"action":"HOME"}`） |
| `xgesture_list_apps` | 搜已装应用 → 包名 + 名称 |
| `xgesture_launch_app` | 按 `packageName` 启动应用 |
| `xgesture_get_panel` | 列面板，或读某个面板的条目（不传 `panel` 可发现 ID） |
| `xgesture_edit_panel` | 面板内 `add` / `set` / `move` / `remove` / `grid`，按 `packageName` 或 `action` |
| `xgesture_panel_state` | 当前哪些面板可见 |
| `xgesture_close_sidebar` | 关闭侧边栏 |
| `xgesture_pointer_preset` | 套用指针预设（COMPACT / HIGH_CONTRAST / PRESENTATION） |
| `xgesture_change_history` | 最近的设置变更记录 |
| `xgesture_undo` | 按 `id` 撤销一次变更 |
| `xgesture_refresh_overlays` | 请求重新应用设置（实际不刷新，见坑位） |
| `xgesture_open_permission_settings` | 打开权限页（DND / USAGE / CAMERA / BRIGHTNESS） |

客户端用法：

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

## 6. 改设置的正确姿势

1. **一次只提交一个键（或一小撮）**。碰到冲突键整笔事务作废：`Conflicting setting: <key>. Check linked sides and existing gesture rules.` 左右两侧是**联动**的，改一侧另一侧同步，同一个启动器也不能绑两处。
2. **`dispatched:true` 只是派发回执，不等于生效**。它只说明指令交给了 App；界面到底变没变要另看，缺权限时才会明确报中文原因。
3. **写入可能扛不过 App 重启**。实测重启后主题配色、指针尺寸、圆环层数、快速启动器行列、若干手势绑定都回滚成默认。重启之后先重读再相信配置。
4. **运行中的浮层常吃旧状态**。提示样式、颜色、新绑定有时要等 App 被清后台重开才应用。改完"没反应"，先重载再判断是不是设置错了。

## 7. 已知坑

- **连接会间歇性断**。连续快速调 `tools/call` 会中途返回空 / `000`，隔 2 秒重试同一调用就成功。节奏按 2–3 秒来，空的就重试。
- **批量扫描必须放慢**。48 个动作 × 2 秒后台跑没问题；挤在循环里跑会丢掉约三分之一。
- **`pointer.fillColorArgb` 才是指针显形颜色**，默认 `0x19000000`（10% 透明度），看起来像黑的；`edgeVisualColorArgb` 只染指针的边缘视觉。
- **边缘提示没有颜色键**。提示颜色跟主题（`theme.palette` / `theme.dynamicColor`）走，能选的只有 `edge.hintStyle`（WAVE / CAPSULE / BUBBLE / ANDROID）。
- **用户有自己的叫法**。「触钮」＝边缘手势；「闪念」/「收藏」＝侧边栏的 stash 页（`OPEN_STASH_PANEL`）；「悬浮球」＝`floatBall`。映射错了就会改错子系统。
- **动作标签和文档不一致**。`OPEN_STASH_PANEL` 标签写「侧边栏」，`VOLUME_PANEL` 是「扩展面板」，`TOGGLE_DOCK` 只切最小化 Dock（没有最小化的应用时啥也看不到）。
- **没有"打开应用"动作**。`LAUNCH_APP:com.foo` / `OPEN_APP:com.foo` 一律 `Unsupported action for <key>`。
- **面板内容是私有数据**。圆环/蜂窝/快速启动器/侧边栏里放了哪些应用读不到，只有容量和行列（`quickLauncher.rows|columns`、`dragDropFlow.ring*Capacity`）。

- **只有左右边缘（edge）需要重开 App**。`floatBall.enabled`、`corner.enabled`、`shake.enabled`、`backTap.enabled`、`faceDown.enabled` 改完都立刻生效；但 `edge.leftEnabled` / `edge.rightEnabled` 关掉后要等 App 重启才真停。`edge.*.defaultWidthDp` 是"默认宽度模板"不是运行时触发区（设 0 无效），MCP 也没有重载接口。

- **`configure` 的部件名必须和 key 的归属完全一致**。`request` 写「把触钮主题配色改成鲜艳」+ `theme.palette` 会报「目标不匹配 …… 当前选择了「交互与外观」」，改写设置页名字又会被判成两个目标，最省事是去掉部件名，只写「改主题配色」。同理 `guide` 是按 App 的词条匹配，查「颜色」返回 0 条，空查询能列分组。

- **`location` 元数据会截断或写错**。`edge.wave.*` 报「首页 › 波浪」，真实路径是「首页 › 快捷手势 › 手势动画 › 动画风格 › 波浪」，App 自带搜索也一样错显。`location` 只当线索，菜单以 App 为准。
- **`edit_panel` 能删掉它加不回来的项**。`remove` 对 `com.slideindex.app.mcp` 有效，但 `add` / `set` 同一包名会报 `Use a launchable app from xgesture_list_apps`——MCP 的白名单比 App 自己的选择器窄，删掉就回不来。
- **capture 类动作只能调、不能绑**。`SCREENSHOT` 是 `kind: capture`、`canBind: false`，绑到边缘槽报 `Unsupported action for this slot`；智能截图没有（核心就是截完能钉住），区域/滚动截取、取词也没有。

## 8. 没覆盖到的（476 项这一版实测）

- 截屏只能调用不能绑：`SCREENSHOT` 的 `canBind=false`（capture 类），绑到边缘槽会报 “Unsupported action for this slot”；长截屏没有。
- 刷新浮层：工具存在且返回 `applied:true`，但开关、提示样式仍要重开 App 才生效。
- 没有全局开关：只有 7 个模块级布尔（`edge.leftEnabled`、`edge.rightEnabled`、`floatBall.enabled`、`shake.enabled`、`backTap.enabled`、`faceDown.enabled`、`corner.enabled`）。
- 权限只能跳转（`open_permission_settings`），不能代授。
- 没有通用的"动作可见效果"校验，`panel_state` 只管面板。
- App 内部页面无法直达：`LAUNCH_APP:<包名>` 只能启动 App，没有 `scheme://` / intent 跳转，扫一扫、详情页这类二级页面打不开。

这一版补上的：面板条目编辑（`get_panel` / `edit_panel`）、`LAUNCH_APP:<包名>` 绑定、指针预设、侧边栏动画（`sidebar.animation` / `sidebar.durationMs`）、熄屏动画样式与时长、`honeycomb.animationSpeed`、`change_history` / `undo`、`panel_state`。

## 9. 版本备注

`1.99.7` 从 6 工具 / 218 设置 / 39 动作长到 7 工具 / 355 设置 / 48 动作。`xgesture_list_setting_groups` 与 `sidebar.*` / `corner.*` / `searchPanel.*` / `widgetPanel.*` 都是新增；更老的版本根本开不了侧边栏。
