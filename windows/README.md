# Gemini Desktop DevKit — Windows 版 (`windows/`)

面向 **Windows 10/11 版 Google Gemini 桌面客户端** 的极速开发、渐进式文件操作、3 跳静态审计雷达与多通道装配工具包。

> **设计原则**：完全独立放在 `windows/` 目录下，**零改动仓库原有 macOS 代码**，直接复用根目录跨平台的 L1 本地引擎（`engine/*.py`）与 7 大通用全局 Skill（`skills/*`）。

## 与 macOS 版的核心适配差异

| 维度 | macOS 版（根目录） | Windows 版（`windows/`） |
| :--- | :--- | :--- |
| **MCP 启动与环境变量** | 单行 `/usr/bin/env KEY=VAL ...` + `run_dev_turbo_mcp.sh` | 自动生成独立 `.cmd` 启动器（`windows/dist/launchers/*.cmd`）+ `run_dev_turbo_mcp.cmd`，彻底解决含空格路径（如 `C:\Program Files\...`）与 UTF-8 编码（`PYTHONUTF8=1`）问题 |
| **密钥安全策略** | 环境变量内联写入命令串 | `aidrivenote` 等密钥仅在 `.cmd` 运行时读取 Windows 用户环境变量（`%AIDRIVENOTE_API_TOKEN%`），**明文密钥绝不落盘** |
| **客户端与 Store 探测** | `/Applications/Gemini.app` + CoreData SQLite | 自动探测 `%LOCALAPPDATA%\Google\Gemini\app-*\Gemini.exe`（支持 `GEMINI_WIN_EXE` / `GEMINI_WIN_MCP_STORE` 覆盖），同时兼容 SQLite 与 JSON 只读探测且对表结构变更容错降级 |
| **手工填表剪贴板向导** | `pbcopy` + `Cmd+V` | PowerShell `Set-Clipboard`（完美支持中文 UTF-8，规避 `clip.exe` 乱码）+ `Ctrl+V` |
| **GUI 自动化（CUA）** | `Cmd+,` + `NSOpenPanel`（`Cmd+Shift+G`） | `Ctrl+,` + Win32 文件选择框（优先 UIA `set_value` 填文件名，兜底 `Alt+N` + `Ctrl+V` 剪贴板粘贴防中文输入法截断）；`UPDATE_NEEDED` 防重复创建；显式校验上传结果 |

> **关于 Windows 版 `cua-driver` 的重要提示**：部分未签名版本的 `cua-driver-uia.exe` 在 Windows 上无法获得 `UIAccess` 权限，可能导致 Chromium/Electron 窗口在后台丢弃合成按键。如遇到 UIA 自动化卡住，请保持 Gemini 窗口处于前台，或直接使用零依赖的 `--mode manual --interactive` 剪贴板向导与 `--skill-mode chat-bootstrap`。

## 5 分钟快速上手（PowerShell）

### 1. 初始化隔离虚拟环境与外部依赖
```powershell
python windows\installer\gemini_devkit_setup_win.py bootstrap --repo D:\path\to\your-repo
```
按输出提示用 `winget` 安装缺失工具（如 Node 22 LTS、ripgrep、ast-grep）：
```powershell
winget install OpenJS.NodeJS.LTS
winget install BurntSushi.ripgrep.MSVC
winget install ast-grep.ast-grep
```

### 2. 环境体检 & 构建 7 大 Skill 与 `.cmd` 启动器（无副作用）
```powershell
python windows\installer\gemini_devkit_setup_win.py doctor --repo D:\path\to\your-repo
python windows\installer\gemini_devkit_setup_win.py build --repo D:\path\to\your-repo
python windows\installer\gemini_devkit_setup_win.py diff --repo D:\path\to\your-repo
```
产物默认输出至 `windows/dist/`：
- `windows/dist/launchers/*.cmd`：可直接粘贴到 Gemini 本地 MCP `Command` 输入框的启动器
- `windows/dist/skills/*.zip`：7 大通用 Skill 压缩包 + `bootstrap_prompt.md`
- `windows/dist/MANUAL_SETUP_WIN.md`：按表单顺序排版的纯手工速查卡

### 3. 配置到 Windows 版 Gemini 桌面端（二选一）

#### 方式 A：零依赖纯手工 + PowerShell 剪贴板向导（最稳妥，推荐）
```powershell
python windows\installer\gemini_devkit_setup_win.py manual-guide --repo D:\path\to\your-repo --interactive
python windows\installer\gemini_devkit_setup_win.py install-skills --skill-mode manual
```

#### 方式 B：基于 `cua-driver` 的 Windows UIA 自动化
先安装 `cua-driver`：
```powershell
irm https://raw.githubusercontent.com/trycua/cua/main/libs/cua-driver/scripts/install.ps1 | iex
cua-driver doctor
```
预演并执行（默认半自动安全模式，遇到权限确认弹窗暂停等待人工核准）：
```powershell
python windows\installer\gemini_devkit_setup_win.py install-mcp --repo D:\path\to\your-repo --dry-run
python windows\installer\gemini_devkit_setup_win.py install-mcp --repo D:\path\to\your-repo
python windows\installer\gemini_devkit_setup_win.py install-skills --skill-mode ui
```

### 4. 端到端验收
```powershell
python windows\installer\gemini_devkit_setup_win.py verify --repo D:\path\to\your-repo
```

## 运行 Windows 版离线单元测试
```powershell
python -m unittest discover -s windows\tests -v
```
