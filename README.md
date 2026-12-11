# 一键版MCP_Gemini (`GEmini_MCP_windows_-`)

面向 Windows 用户的 **Gemini Desktop MCP 独立桌面客户端与本地开发套件**（基于 `gemini-desktop-devkit` 构建）。提供**免装 Python、开箱即用**的原生桌面工作台、本机高速代码读写与静态审计引擎、多层安全沙箱护栏，以及全套 7 个工程化 Skill。

> **开源与防倒卖声明**
> - 本项目完全**免费开源**（MIT 协议），欢迎自由使用及二次开发。**如果是别人向你出售的，请立即申请退款。**
> - 你的项目数据、运行日志与密钥地址均仅保存在本机，不会上传至任何第三方服务器。
> - 项目源地址：<https://github.com/ruchu1/GEmini_MCP_windows_->
> - 本项目由 Gemini 开发，本人只做审阅。

---

## 核心特性

- **免装 Python，开箱即用**：通过 PyInstaller 将 Python 运行时、本地 MCP 引擎与 7 个 Skill 打包进单个 `devkit-bridge.exe` Sidecar，再由 Tauri v2 封装为 Windows 原生桌面客户端；支持自动检测并复用已运行的本地隧道，不中断现有连接。
- **内置 7 个核心 Skill**：随包分发 `antigravity-dev-engine`、`antigravity-swarm`、`deep-research`、`fast-file-ops`、`gemini-frontend-design`、`ponytail-audit`、`repo-skill-router`，双击 `一键导出7个Skills.bat` 即可一键安装到本地目录。
- **多层本地安全护栏**：
  - **目录沙箱锁**：严格限制访问范围在用户选定的本地项目目录内。
  - **全局只读开关**：一键锁定写操作，仅允许只读排查与分析。
  - **本机控制 API 隔离**：控制面板接口仅响应 `127.0.0.1` 直连，自动拒绝经隧道或代理转发的外部请求。
  - **实时审计日志与密钥轮换**：界面实时查看工具调用记录，随时一键刷新访问路径与令牌。
- **独立可插拔主题目录（`desktop/themes/`）**：内置 **白昼 / 晨曦 / 星穹** 三套柔和低饱和主题皮肤；二次开发或新增主题无需改动主程序代码。

---

## 快速开始（普通用户）

1. 前往本仓库右侧的 **[Releases](https://github.com/ruchu1/GEmini_MCP_windows_-/releases)** 页面，下载最新版的 **`DevKit-Desktop-win64.zip`**（免安装便携版）。
2. 将压缩包完整解压到本地文件夹（请保留目录内的全部文件，不要单独把 `.exe` 拖出来运行）。
3. 双击 **`devkit-desktop.exe`** 启动桌面工作台（关闭窗口会自动最小化到系统托盘，右键托盘图标可彻底退出）。
4. 如需使用内置的 7 个 Skill，双击目录内的 **`一键导出7个Skills.bat`**，即可自动导出到 `%USERPROFILE%\.gemini\skills`。

> 提示：如果遇到不会操作或环境报错，直接把报错信息或流程截图扔给 AI Agent 即可。

---

## 本地数据存放位置

本项目将个人配置、密钥与运行缓存全部隔离在 Windows 系统用户目录下，软件目录本身不包含任何个人隐私数据：

| 类型 | 存放路径 | 说明 |
| :--- | :--- | :--- |
| **个人配置与密钥** | `%APPDATA%\gemini-desktop-devkit\config.json` | 存放项目目录、当前主题、随机密钥路径与令牌 |
| **桌面端界面缓存** | `%LOCALAPPDATA%\io.github.gemini-desktop-devkit\EBWebView` | Tauri / WebView2 自动生成的本地缓存 |
| **桌面端实时日志** | 仅存放在内存中 | 关闭软件后自动清空，不落盘 |
| **隧道脚本日志** | `%TEMP%\devkit-*.log` / `cloudflared-devkit-*.log` | 仅在使用 PowerShell 脚本启动隧道时产生 |

---

## 二次开发：自定义桌面主题

所有主题配置均独立收敛在 `desktop/themes/` 目录中，无需修改主逻辑：

1. 复制 `desktop/themes/celestia-daylight/` 为新目录（例如 `desktop/themes/my-theme/`）。
2. 编辑 `theme.json`（名称、副标题、预览色点）与 `tokens.css`（CSS 变量）。
3. 将新主题目录名添加到 `desktop/themes/registry.json` 的 `themes` 数组中。
4. 运行开发预览或重新打包即可生效。

---

## 从源码构建（开发者）

### 1. 零构建开发预览

```powershell
.\windows\.venv\Scripts\python.exe desktop\run_desktop_preview.py
```

### 2. 一键打包 Windows 免安装桌面版

```powershell
powershell -ExecutionPolicy Bypass -File .\desktop\packaging\build_windows.ps1
```

产物输出位置：
- 原生免安装桌面版：`desktop\dist\DevKit-Desktop-win64\`
- 原生安装程序（需安装 Rust + Tauri CLI v2）：`desktop\src-tauri\target\release\bundle\`

### 3. 运行安全与 Skill 单元测试

```powershell
.\windows\.venv\Scripts\python.exe -m unittest windows\tests\test_desktop_bridge_security.py windows\tests\test_desktop_skills.py -v
```

---

## 目录结构

```text
GEmini_MCP_windows_-/
├── docs/                  # 架构审阅与重构方案文档（SSOT）
├── desktop/
│   ├── frontend/          # 桌面工作台前端界面与启动声明弹窗
│   ├── themes/            # 独立可插拔主题包目录（白昼 / 晨曦 / 星穹）
│   ├── packaging/         # PyInstaller 配置与一键打包脚本
│   ├── src-tauri/         # Tauri v2 原生桌面外壳与系统托盘
│   └── run_desktop_preview.py
├── engine/                # 本地高速代码读写、AST 补丁与静态审计引擎
├── skills/                # 7 个核心工程化 Skill
├── windows/               # Windows MCP 网桥、持久化配置与单元测试
└── .github/workflows/     # GitHub Actions 自动构建与发布工作流
```

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
