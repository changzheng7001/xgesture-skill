**语言**: 简体中文 | [English](README.en.md)

# xgesture-skill

驱动 Android 设备上 **X手势（XGesture）** 内置 MCP 服务的 Agent 技能包。

X手势带一个配套的 MCP 服务（`com.slideindex.app.mcp`），把它的设置和动作以 7 个工具、355 个设置键、48 个动作暴露出来。本技能负责：

- 选通道（设备回环直连；隧道要改写 Host 才通，且不建议）
- 处理端口/Token 每次重启都变、服务间歇性断连
- 安全地改设置（左右联动冲突、批量事务作废、写入回滚）
- 兜住已知坑，并说清哪些能力干脆没有

## 快速开始

服务只监听设备回环，所以**在设备上执行**：

```bash
export XG_PORT=18765          # XGesture MCP 页面显示的端口
export XG_TOKEN="<token>"     # 同一页面显示的 Bearer token

python3 scripts/xg_client.py status
python3 scripts/xg_client.py actions
python3 scripts/xg_client.py set edge.hintStyle=WAVE
python3 scripts/xg_client.py run OPEN_STASH_PANEL
```

零依赖，只需要 Python 3 标准库。

## 为什么默认不是隧道

服务会校验 `Host` 头（DNS rebinding 防护），非回环 Host 一律 `403` 空响应。所以我们实测过的那套「tmole 隧道 + 本地反代改写 Host」虽然能通，但要额外挂一个代理、把手势控制 API 暴露到公网，还得赌隧道不掉——回环直连反而更简单更稳。

## 它能做什么

- **改设置**：边缘手势阈值与宽度、悬浮球尺寸/透明度/位置、主题配色、应用索引列数、快速启动器行列、圆环层数与容量、提示样式……
- **绑手势**：把某个方向绑成返回、主屏、通知面板、侧边栏、各类启动器。
- **触发动作**：媒体播控、音量亮度、手电筒（需权限）、返回/主屏/多任务、通知面板、控制中心、搜索面板、快捷轮盘、蜂窝/圆环/全息启动器、应用抽屉、悬浮指针、放大镜、屏幕绘制等 48 个。

## 这次卡住的地方

| 卡点 | 表现 | 结论 |
|---|---|---|
| 批量事务被整笔作废 | `Conflicting setting: <key>. Check linked sides…` | 左右两侧联动、同一动作不可绑两处，只能逐个提交 |
| `dispatched:true` 不等于生效 | 回执全绿但界面没动 | 只当"已派发"，生效要靠视觉确认或重载 |
| 浮层吃旧状态 | 改完提示样式/颜色"没反应" | 清后台重开 App 才应用 |
| 叫法容易映射错 | 「触钮」＝edge、「闪念/收藏」＝侧边栏 stash、「悬浮球」＝floatBall | 映射错会改错子系统 |
| 指针颜色以为改了没变 | `edgeVisualColorArgb` 改了没视觉变化 | 真正显形的是 `fillColorArgb`，默认 10% 透明度 |
| 边缘提示找不到颜色项 | 355 项里没有 hint 的颜色键 | 提示色跟主题走，只有 4 种样式可选 |
| 只有边缘（edge）要重开 App | 关了 `edge.leftEnabled` / `edge.rightEnabled` 边缘照样能滑；`edge.*.defaultWidthDp` 设 0 也没反应 | 实测 `floatBall`、`corner`、`shake`、`backTap`、`faceDown` 五个开关都即时生效，只有左右 `edge` 要重开 App 才停；`defaultWidthDp` 只是"默认宽度模板"不是运行时触发区；MCP 也没有重载接口 |
| `configure` 的部件名对不上就报错 | `request` 写「把触钮主题配色改成鲜艳」→「目标不匹配：请求涉及 触钮，当前选择了 交互与外观」；改写「把交互与外观里的主题配色改成鲜艳」又判成两个目标 | 部件的 target 必须和 key 的归属完全一致，最省事是去掉部件名，只写「改主题配色」 |
| `guide` 查泛词没结果 | 查「颜色」返回 count 0 | 用空查询看分组目录，或用 App 里的部件原名 |
| MCP 报的设置位置不准 | `edge.wave.*` 的 `location` 只写「首页 › 波浪」，App 内置搜索也这么错显 | 实际在「首页 › 快捷手势 › 手势动画 › 动画风格 › 波浪」；`location` 字段别当权威，按 App 里的真实菜单记 |
| `edit_panel` 能删不能加 | `remove` 成功删掉面板里的 `com.slideindex.app.mcp`，但 `add` / `set` 同一包名都报 “Use a launchable app from `xgesture_list_apps`” | App 内手动能加，MCP 的可启动白名单更窄；一旦删了 MCP 加不回来，别拿这类项试删除 |
| 截屏绑不到手势 | 把 `SCREENSHOT` 绑到边缘槽报 “Unsupported action for this slot”；`action_guide` 里 `canBind=false`、`kind=capture` | 只能由 MCP 代调，绑不了；同类的“智能截图”也没有（它的关键就是截完能钉住），区域/滚动截取、取词同样缺 |

**总结**：MCP 对 App 的功能覆盖不够。目标应该是手动能实现的操作，绝大部分都能通过 MCP 完成，而现在差距明显。

## 还没覆盖的功能

新版（476 项设置 / 18 个工具）把上一版缺的补了大半，剩下这些还是空的：

- 截屏只能由 MCP 代调、绑不到手势：`SCREENSHOT` 是 capture 类、`canBind=false`，绑边缘槽会报 “Unsupported action for this slot”；长截屏仍然没有。
- 刷新浮层实测无效——`refresh_overlays` 返回 `applied:true`，但开关、提示样式这些改完仍要手动重开 App 才生效。
- 没有全局总开关——476 项里只有 7 个模块级开关（edge 左右、floatBall、shake、backTap、faceDown、corner），关不掉"全部手势"。
- 权限只能跳转不能代授——`open_permission_settings` 能打开 DND / USAGE / CAMERA / BRIGHTNESS 页，授予还得人点。
- 动作的可见效果没法自动校验，`panel_state` 只给面板是否可见。
- App 内部页面无法直达：`LAUNCH_APP:<包名>` 只能把 App 拉起来，没有 `scheme://` 深链或 intent 跳转，像学习通「扫一扫」这种二级页面进不去，得进 App 再点（App 里有的功能，MCP 还差这一块）。

已经补上的（上一版列过、现在可以划掉了）：面板里增删与排序条目（`get_panel` / `edit_panel`，实测把 Clash Plus 加进 `quickLauncher:0`）、把"打开某 App"绑手势（`LAUNCH_APP:<包名>`）、指针预设（COMPACT / HIGH_CONTRAST / PRESENTATION）、侧边栏动画与时长（SPRING / SLIDE / INSTANT，80–800ms）、熄屏动画样式与时长、蜂窝动画速度、变更历史与撤销（`change_history` / `undo`）、读取当前面板（`panel_state` / `get_panel`）。

48 个动作实测：**40 个可用**，8 个卡权限。

## 文件

```
.
├── SKILL.md                 # 技能正文（英文，给 Agent 读）
├── SKILL.zh.md              # 技能正文中文版
├── README.md
├── README.en.md
├── .env.example
└── scripts/
    └── xg_client.py         # 零依赖 MCP 客户端
```

## License

MIT
