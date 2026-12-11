# DevKit Desktop（免 Python 独立桌面客户端）

`desktop/` 是 `gemini-desktop-devkit` 的可视化桌面客户端目录，支持**零 Python 依赖**独立分发，并完整内置项目全部 7 个核心 Skill：

- `desktop/themes/`：独立可插拔主题包目录，二次开发或新增皮肤无需修改前端主逻辑。
- `desktop/frontend/`：纯静态前端界面（白昼 / 晨曦 / 星穹三套低饱和天空蓝与奶白香槟金皮肤），直连本机 `127.0.0.1:8765` 控制 API。
- `desktop/packaging/`：PyInstaller 独立后端打包配置（`devkit_bridge.spec`、`bridge_entry.py`）与 Windows 一键构建脚本（`build_windows.ps1`），将 Python 运行时、依赖库、本地引擎与 7 个 Skill 打包进单个 `devkit-bridge.exe`。
- `desktop/src-tauri/`：Tauri v2 原生桌面外壳（启动自动拉起内置 `devkit-bridge` Sidecar、系统托盘常驻、关闭最小化到托盘、退出自动清理进程，并随包分发 `themes/` 与 `skills/`）。
- `desktop/run_desktop_preview.py`：开发期零构建预览启动器。

## 1. 一键独立打包（免 Python）

在项目根目录的 PowerShell 中执行：

```powershell
.\desktop\packaging\build_windows.ps1
```

脚本会自动完成：
1. 用 PyInstaller 将 Python 运行时、本地引擎和 7 个 Skill 打包为单文件 `desktop\dist\devkit-bridge.exe`。
2. 生成**免安装绿色便携包** `desktop\dist\DevKit-Portable-win64\`（含 `devkit-bridge.exe`、`frontend/`、`themes/`、`skills/`、`启动-DevKit.bat` 和 `一键导出7个Skills.bat`），复制到任何没有安装 Python 的 Windows 电脑都能直接运行。
3. 自动把 Sidecar 同步到 `desktop\src-tauri\binaries\devkit-bridge-x86_64-pc-windows-msvc.exe`；若本机已安装 Rust 与 Tauri CLI v2，会继续编译 `.msi` / `.exe` 原生安装包（若只想先打绿色包可加 `-SkipTauri`）。

## 2. 内置的 7 个 Skill 如何使用

独立打包后，7 个 Skill 已同时内置在 `devkit-bridge.exe` 与安装包资源目录 `skills/` 中：

- 双击便携包里的 `一键导出7个Skills.bat`，或命令行运行：
  ```powershell
  .\devkit-bridge.exe skills list
  .\devkit-bridge.exe skills export "%USERPROFILE%\.gemini\skills"
  ```
- 即可免装 Python 将 7 个 Skill 一键导出到目标目录（或直接从 `skills/` 目录导入 Gemini）。

## 3. 二次开发自定义主题

所有配色变量和皮肤元信息完全收敛在 `desktop/themes/` 中：

1. 复制 `desktop/themes/celestia-daylight/` 为新目录，例如 `desktop/themes/my-theme/`。
2. 编辑 `theme.json`（名称、副标题、预览色点）与 `tokens.css`（CSS 变量）。
3. 将新目录名加入 `desktop/themes/registry.json` 的 `themes` 列表，刷新页面即可切换。

## 4. GitHub Actions 自动发布

仓库已配置 `.github/workflows/release-desktop.yml`，推送版本标签（例如 `git tag v1.3.0 && git push origin v1.3.0`）或在 GitHub Actions 手动触发，即可在云端自动构建 Windows `.msi`、`.exe` 安装包及免 Python 绿色便携包。
