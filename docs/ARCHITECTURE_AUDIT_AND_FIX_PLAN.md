# `gemini-desktop-devkit` 后端架构审阅、故障根因与重构方案

> 审阅范围：`gemini-desktop-devkit` 主干仓库
> 成功基线参照：已验证稳定的无状态 Dev Tunnels 桥接基线（只读参考）
> 审阅角色：高级后端代码与架构师

---

## 1. 审阅结论摘要

`AGY_BACK` 能够稳定打通 Gemini Desktop 远程 MCP 的本质原因在于其**无状态、强确定性的三段式链路**：

1. 终端显式完成 `devtunnel user login -e -d`（或 `-g -d`）设备码授权；
2. 213 行纯 ASGI 包装层 `remote_mcp_bridge.py` 直接绑定传入的 `secret_path`，无外部配置写冲突；
3. 启动脚本刷新 `PATH`、兜底扫描 `WinGet\Packages\Microsoft.devtunnel*\devtunnel.exe`，并以 `devtunnel host <id> -a` 显式匿名托管，最多等待 20 秒捕获公网域名。

相比之下，`gemini-desktop-devkit` 在引入桌面端控制 API、持久化配置与静默隧道管理时，由于多次通过外部补丁脚本（`patch_bridge_*.py`）拼接代码，导致**配置层、桥接层、隧道子进程与 Tauri 外壳之间出现严重的状态割裂与多处 P0 级缺陷**。

---

## 2. 故障根因清单（按严重程度分级）

### P0 — 致命故障（直接导致 404 / 鉴权拦截 / 隧道不可用）

| 编号 | 模块与位置 | 故障根因 | 影响后果 |
| :--- | :--- | :--- | :--- |
| **P0-1** | `windows/engine/remote_mcp_bridge.py` (`_load_cfg_safe` / `_save_cfg_safe`) | `_load_cfg_safe()` 查找 `desktop_config.load_config` 或 `load_desktop_config`，但 `desktop_config.py` 中实际函数名为 `load_or_create_config`，导致该函数**永远返回 `{}`**。 | 1. 隧道启动接口永远读不到 `tunnel_id`、`secret_path` 与 `bearer_token`；<br>2. 保存 `tunnel_id` 或切换 MCP 开关时，`_save_cfg_safe(cfg)` 会把空字典基础上只加了 1~2 个键的对象写回 `config.json`，**直接清空用户的 `secret_path`、`repo_dir`、`security` 配置**；<br>3. 下次启动生成新随机密钥，Gemini 中已填入的 MCP URL 立刻 404。 |
| **P0-2** | `windows/engine/remote_mcp_bridge.py` (`_handle_tunnel_and_mcp_api`) | 隧道控制 API 脱离 `SecretPathAsgiWrapper` 实例状态（`self.secret_path`、`self.bearer_token`、`self.config_state`），另行从磁盘读配置，且错误读取顶层 `cfg.get("bearer_token")` 而非 `cfg["security"]["bearer_token"]`。 | 内存放行路径与前端展示/复制的 MCP URL 脱节；开启 Bearer Token 时配置片段永远缺失鉴权头。 |
| **P0-3** | `windows/engine/desktop_tunnel.py` (`start_tunnel`) | 1. 托管命令 `[exe, "host", tid]` **缺少 `-a`（匿名访问）参数**；<br>2. 仅等待 `4.5s` 就返回成功，未检查子进程是否提前异常退出；<br>3. 重启隧道前未清空 `self._base_url`。 | Gemini 云端无 Cookie 访问被 Dev Tunnels 拦截返回登录页/401；网络较慢时前端误报启动成功但无有效 URL；切换隧道时残留旧域名。 |
| **P0-4** | `windows/engine/desktop_tunnel.py` (`find_devtunnel_exe` / `start_browser_login`) | 1. `find_devtunnel_exe()` 未扫描 `%LOCALAPPDATA%\Microsoft\WinGet\Packages\Microsoft.devtunnel*\devtunnel.exe`；<br>2. 默认授权走无 `-d` 的后台最小化浏览器模式，在无控制台 PyInstaller Sidecar 中极易因 MSAL/WAM 窗口句柄挂起；<br>3. 设备码登录 Microsoft 未对齐 `AGY_BACK` 的 `-e -d` 参数。 | 已安装 `devtunnel` 却长期提示“未安装”；点击登录后静默卡死无响应。 |

### P1 — 高危架构与生命周期隐患

| 编号 | 模块与位置 | 故障根因 | 影响后果 |
| :--- | :--- | :--- | :--- |
| **P1-1** | `windows/engine/remote_mcp_bridge.py` (`_handle_lifespan`) | ASGI `lifespan.shutdown` 未调用 `TUNNEL_MANAGER.stop_tunnel()`。 | 关闭网桥或退出软件后，`devtunnel.exe` 成为僵尸进程继续占用隧道。 |
| **P1-2** | `desktop/src-tauri/src/lib.rs` (`is_bridge_listening` / `stop_bridge_sidecar`) | 仅用裸 TCP 连接判断 `127.0.0.1:8765` 是否被监听，未验证 `/_desktop/api/status`；退出时直接 `kill` 网桥未先通知停止隧道。 | 端口若被旧版 `AGY_BACK`（无桌面 API）占用，GUI 盲目复用导致所有控制接口 404；退出时残留子进程。 |
| **P1-3** | `windows/engine/start_remote_mcp_devtunnel.ps1` | 硬编码了个人路径（`C:\Users\<user>\...`）、固定密钥与隧道 ID，且缺少多候选 `.venv` 探测。 | 不符合开源标准发布规范，换机或换目录即报错。 |
| **P1-4** | `desktop/frontend/tunnel-mcp-manager.js` | 默认登录按钮走易卡死的浏览器模式；第 3 步将本地 `stdio` MCP 与远程 Streamable-HTTP MCP 混为一谈。 | 用户体验受阻，且容易误以为勾选 `stdio` MCP 即可通过远程 HTTPS 隧道直接生效。 |

### P2 — 目录结构与工程规范债

1. **热补丁脚本残留**：`desktop/packaging/patch_bridge_tunnel_api.py`、`patch_bridge_login_mode.py`、`patch_bridge_open_url.py` 以字符串替换方式篡改核心源码，破坏单一事实来源（SSOT），必须废弃并收口到干净的源码实现中。
2. **根目录重复的临时发布目录**：仓库根目录下存在历史打包残留目录 `devkit-release-polish/` 与 `devkit-step3-packaging/`，与主干 `desktop/`、`README.md` 内容重复，容易造成开发者改错文件（建议构建前手动移除这两个历史目录）。

---

## 3. 目标标准目录结构

```text
gemini-desktop-devkit/
├── docs/
│   └── ARCHITECTURE_AUDIT_AND_FIX_PLAN.md   # 本架构审阅与重构方案（SSOT）
├── engine/                                  # 跨平台核心代码引擎（AST 补丁/审计/MCP 工具）
├── installer/                               # macOS / 通用安装与渲染器
├── skills/                                  # 7 个标准工程化 Skill
├── tests/                                   # 跨平台核心单元测试
├── windows/
│   ├── engine/
│   │   ├── desktop_config.py                # 持久化配置单一事实来源（含 tunnel_id / MCP 列表）
│   │   ├── desktop_skills.py                # Skill 导出器
│   │   ├── desktop_tunnel.py                # Microsoft Dev Tunnels 静默控制器（对标 AGY_BACK 稳健策略）
│   │   ├── remote_mcp_bridge.py             # 统一 ASGI 网桥 + 本地控制 API（无外部补丁拼接）
│   │   ├── start_remote_mcp_devtunnel.ps1   # 标准化 Dev Tunnels 一键启动脚本（无个人硬编码）
│   │   ├── start_remote_mcp_devtunnel.cmd   # Windows 双击启动入口
│   │   └── start_remote_mcp.ps1             # Cloudflare Quick Tunnel 备用启动脚本
│   ├── installer/                           # Windows 安装渲染器
│   └── tests/                               # Windows 网桥安全、隧道与配置回归测试
└── desktop/
    ├── frontend/                            # 桌面工作台前端（含清晰设备码主流程）
    ├── themes/                              # 独立可插拔主题包
    ├── packaging/                           # PyInstaller 入口、spec 与标准构建脚本（废弃旧热补丁）
    ├── src-tauri/                           # Tauri v2 原生外壳（HTTP 健康探测 + 优雅停机）
    └── run_desktop_preview.py
```

---

## 4. 本次重构执行清单

- [x] **配置层（`windows/engine/desktop_config.py`）**：补齐 `tunnel_id`、`enabled_mcps`、`custom_mcps` 默认 Schema，确保合并与持久化不丢字段。
- [x] **隧道控制器（`windows/engine/desktop_tunnel.py`）**：
  - 扩展 `find_devtunnel_exe()` 扫描 `WinGet\Packages\Microsoft.devtunnel*\devtunnel.exe`；
  - 修正 `_probe_auth_status_sync()` 登录态判定逻辑；
  - 对齐 `AGY_BACK` 的设备码参数（Microsoft `-e -d` / GitHub `-g -d`）；
  - `start_tunnel()` 强制携带 `-a` 匿名访问参数、启动前清空旧 `_base_url`、延长 URL 等待至 18 秒并检测进程提前退出；
  - `stop_tunnel()` 同步清空运行态域名。
- [x] **网桥核心（`windows/engine/remote_mcp_bridge.py`）**：
  - 删除有致命缺陷的 `_load_cfg_safe()` / `_save_cfg_safe()` 与 `# --- DEVKIT_TUNNEL_MCP_API_V1 ---` 拼接块；
  - 将 `/_desktop/api/tunnel/*`、`/mcps`、`/open-url` 收口为 `SecretPathAsgiWrapper` 原生方法，直接共享内存态 `self.config_state`、`self.secret_path`、`self.bearer_token`、`self.config_path`，彻底杜绝 `config.json` 被覆写清空；
  - 在 `lifespan.shutdown` 中自动调用 `TUNNEL_MANAGER.stop_tunnel()` 清理子进程。
- [x] **一键启动脚本（`windows/engine/start_remote_mcp_devtunnel.ps1`）**：移除个人硬编码路径与密钥，支持自动从 `%APPDATA%\gemini-desktop-devkit\config.json` 读取 `repo_dir` / `secret_path` / `tunnel_id`，并补齐多候选 `.venv` 探测。
- [x] **Tauri 原生外壳（`desktop/src-tauri/src/lib.rs`）**：将 `is_bridge_listening()` 升级为 HTTP `/_desktop/api/status` 真实探活；退出前先通知 `/_desktop/api/tunnel/stop` 再结束 sidecar。
- [x] **前端交互（`desktop/frontend/tunnel-mcp-manager.js`）**：主登录按钮切换为高可靠设备码授权，明确区分远程 HTTPS MCP 地址与本地 `stdio` MCP 片段。
- [x] **废弃旧热补丁脚本（`desktop/packaging/patch_bridge_*.py`）**：替换为幂等安全提示，防止误执行覆盖已重构的主干代码。
- [x] **回归单元测试（`windows/tests/test_desktop_bridge_security.py`、`windows/tests/test_desktop_tunnel.py`）**：新增配置防覆写、内存密钥一致性、`-a` 匿名参数与 `WinGet\Packages` 探测回归测试。

> **可选磁盘清理建议**（需由你在本地终端手动执行）：根目录下的历史归档目录 `devkit-release-polish/` 与 `devkit-step3-packaging/` 与主干重复，确认无需留存后可执行：
> ```powershell
> Remove-Item -Recurse -Force .\devkit-release-polish, .\devkit-step3-packaging
> ```
