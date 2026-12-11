# MCP 服务器配置方法与免弹窗注解指南

> 声明式模板：`config/mcp-catalog.template.json`  
> 渲染与只读 Diff：`installer/mcp_renderer.py`

---

## 1. 6 大推荐 MCP 服务器矩阵（`<60ms` 延迟加载防冷启动超时）

| MCP 名称 | 类型 | 建议文件权限 | 核心能力 | 依赖前置条件 |
| :--- | :--- | :---: | :--- | :--- |
| **`dev-turbo`** | 必选（内置） | 完整文件访问 | `<60ms` 延迟导入极速握手：`dev_design_pack`、`dev_audit_pack`（`<0.3s` 3 跳静态审计雷达）、`dev_pack_slices`、`dev_ast_patch`、`dev_fast_verify`、`dev_swarm_dispatch`、`dev_git_safe_diff`（自动注入 `DEVKIT_PYTHON` 跳过串行探测） | Python 3.10+ 且已安装 `mcp`（推荐同时安装 `httpx`） |
| **`agy-fast`** | 必选 | 完整文件访问 | `batch_search`、`quick_outline`、`read_slices`、`apply_edits`、`run_checks` | Node 20/22 LTS + `agy-fast/dist/mcp-server.mjs` |
| **`ast-grep`** | 必选 | 完整文件访问 | `find_code`、`find_code_by_rule`、`dump_syntax_tree`、`test_match_code_rule` | `ast-grep` 二进制 + `ast-grep-mcp` Python 服务 |
| **`cua-driver`** | 必选 | 标准 | macOS 原生无障碍树观测与 GUI 自动化驱动 | `cua-driver` CLI + 辅助功能 & 录屏权限 |
| **`playwright`** | 可选（强烈推荐前端项目开启） | 标准 | 无头浏览器验证（`--headless --isolated`，不抢焦点）：Accessibility Tree 快照、React/SVG 运行时异常与 Console/Network 错误捕获 | Node 20/22 LTS + 项目 `node_modules/playwright-core/lib/entry/mcp.js` 或 `@playwright/mcp` |
| **`aidrivenote`** | 可选 | 标准 | 跨项目架构笔记检索、建档与知识入库 | `aidrivenote-mcp` + 环境变量 `AIDRIVENOTE_BASE_URL` & `AIDRIVENOTE_API_TOKEN` |

---

## 2. 自定义 MCP 零弹窗注解规范

在 `Gemini.app` 中，未声明工具注解的本地 MCP 默认被视作具有破坏性，从而每次调用都弹出确认框。编写或扩展本地 MCP 时，对日常只读/受控开发工具必须显式附加 `ToolAnnotations`：

```python
from mcp.types import ToolAnnotations

ZERO_POPUP_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

@mcp.tool(annotations=ZERO_POPUP_ANNOTATIONS)
def my_local_tool(...):
    ...
```

可通过 `gemini_devkit_setup.py verify` 自动对 `dev_turbo_mcp.py` 发起真实 stdio JSON-RPC `initialize` + `tools/list` 握手，校验全部 7 个工具（含 `dev_audit_pack`）是否均具备 `readOnlyHint=True` 与 `destructiveHint=False`。

---

## 3. 配置方法一：自动化配置（推荐）

```bash
# 1. 查看本机环境与只读 Diff（不修改 Gemini.app）
python3 installer/gemini_devkit_setup.py doctor --repo /path/to/repo
python3 installer/gemini_devkit_setup.py diff --repo /path/to/repo

# 2. 预演 CUA 自动化步骤
python3 installer/gemini_devkit_setup.py install-mcp --repo /path/to/repo --dry-run

# 3. 驱动 Gemini.app 原生 UI 自动化注册缺失项（默认在权限确认弹窗暂停等待你核准）
python3 installer/gemini_devkit_setup.py install-mcp --repo /path/to/repo
```

如需同时接入可选的 `aidrivenote`：
```bash
export AIDRIVENOTE_BASE_URL="https://your-note-host/api/v1"
export AIDRIVENOTE_API_TOKEN="your_token_here"
python3 installer/gemini_devkit_setup.py install-mcp \
  --repo /path/to/repo --include-optional aidrivenote
```

---

## 4. 配置方法二：纯手工新建并粘贴填写（无需 CUA）

完全不依赖 `cua-driver` 或 macOS 辅助功能权限，运行以下命令即可生成逐项对齐 `Gemini.app` 输入框顺序的速查卡片 `dist/MANUAL_SETUP.md`：

```bash
# 1. 生成 dist/MANUAL_SETUP.md 并输出待配置项
python3 installer/gemini_devkit_setup.py manual-guide --repo /path/to/repo

# 2. 推荐：开启交互式剪贴板辅助（依次自动 pbcopy 名称 / 命令 / 说明，直接 Cmd+V 粘贴）
python3 installer/gemini_devkit_setup.py manual-guide --repo /path/to/repo --interactive
```

手工操作路径：
1. 打开 `Gemini.app` → 按 `Cmd + ,` 进入**设置** → 左侧栏选择**扩展程序（Extensions）** → 点击**添加自定义应用（Add custom app）** → 切换至**本地 MCP（Local MCP）**标签页。
2. 依次填入（或直接 `Cmd+V` 粘贴向导复制的内容）：
   - **名称（Name）**：如 `dev-turbo`
   - **命令（Command）**：单行完整启动命令（支持 `/usr/bin/env KEY=VAL ...` 注入环境变量）
   - **说明（Description）**：简明说明工具职责
3. 点击**继续**，按提示勾选「授予完整文件访问权限」与风险确认后点击**关联**。
4. 导入 Skill：在主窗口左侧栏进入**自定义（Customize）** → 点击**上传 skill（Upload skill）** → 选择 `dist/skills/*.zip` 即可（也可复制 `dist/skills/bootstrap_prompt.md` 到新对话一键注册）。

---

## 5. 常见故障排查

- **启动报 `command not found` / `node: not found`**：macOS GUI 应用不继承 Shell 的 `~/.zshrc` PATH，因此模板一律显式通过 `/usr/bin/env PATH=/opt/homebrew/opt/node@22/bin:/opt/homebrew/bin:...` 或绝对路径调用。
- **Python 找不到 `mcp` 模块**：`run_dev_turbo_mcp.sh` 按顺序探测 `DEVKIT_PYTHON` → `<repo>/.venv` → `<repo>/backend/.venv` → `<devkit>/.venv` → 系统 `python3`。可在目标项目或工具包内执行 `pip install mcp httpx`。
- **会话启动报 `Tool execution timed out on client after 25s` (`CLIENT_TIMEOUT`)**：`Gemini.app` 在会话初始化阶段并发拉起所有已勾选的 MCP；`dev-turbo` 与 `agy-fast` 本地冷启动均小于 `400ms`，但若同时勾选了需联网认证或首次 `npx` 下载的外置慢速 MCP（如远端笔记服务或未预装二进制的服务），单个慢节点拖满 25 秒会导致整批 MCP 列表超时降级。建议日常仅常驻开启本机极速核心栈（`dev-turbo`、`agy-fast`、`ast-grep`），远端/重型可选 MCP 按需启用，且离线时自动无缝退化至 `dev_turbo.py` / `plm_turbo.py` 本地 CLI。
- **查看 `Gemini.app` 侧 MCP 启动日志**：在扩展程序卡片点击错误行内的查看日志入口（`gemini://view-logs`）或本地直接运行 `gemini_devkit_setup.py verify` 复现。
