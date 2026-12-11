# Gemini App Desktop 通用极速开发与文件操作设计工具方案

> 版本: 1.2.0 | 日期: 2026-12-08 | 状态: active  
> 适用范围: macOS `Gemini.app`（`com.google.GeminiMacOS`）Task 模式 + 任意代码仓库（Python / TypeScript / Go / Rust / Monorepo）

---

## 1. 背景与核心性能瓶颈

在云端驱动的 `Gemini.app` Desktop Task 模式中执行复杂软件分析、架构设计与多文件编码时，常规串行工作流面临三大瓶颈：

1. **云端—本机高频往返延迟**：每次单文件读取或目录枚举都触发一次完整的「云端推理 → 下发本机 → 回传重算上下文」（5–15 秒/轮），串行探索 10 轮即可消耗数分钟。
2. **自定义 MCP 审批弹窗打断**：未显式声明只读/非破坏性注解（`ToolAnnotations`）的 MCP 工具会被客户端默认按高风险弹窗拦截，导致自动化流水线频繁卡顿。
3. **跨机器/跨项目配置成本高**：在每台新电脑或新团队成员的 `Gemini.app` 上手工逐个填写 5 个本地 MCP 启动命令与环境变量、逐个导入 6 套全局 Skill 既繁琐又极易出错。

---

## 2. 四层通用架构设计

```mermaid
flowchart LR
    L1["L1 本地极速引擎<br/>dev_turbo / audit_engine / patch_engine / swarm_ctl"] --> L2["L2 零弹窗 MCP 执行层<br/>dev-turbo / agy-fast / ast-grep / cua-driver"]
    L2 --> L3["L3 7大通用全局 Skill<br/>dev-engine / file-ops / ponytail-audit / skill-router / swarm / ui / research"]
    L3 --> L4["L4 仓库本地 SSOT 适配层<br/>.gemini-devkit.json + AGENTS.md + .claude/.cursor/.agents/skills"]
```

| 层级 | 核心资产 | 职责边界 |
| :--- | :--- | :--- |
| **L1 本地极速引擎** | `engine/dev_turbo.py`、`audit_engine.py`、`patch_engine.py`、`swarm_ctl.py` | 单轮 `<0.5s` 聚合项目地图与符号大纲、`<0.3s` 3 跳拓扑与 AST 静态审计雷达、32KB 预算精确切片、`<30ms` 零行号锚点/AST 补丁、多路并发验证 |
| **L2 零弹窗 MCP 层** | `dev-turbo`、`agy-fast`、`ast-grep`、`cua-driver`（可选 `playwright`、`aidrivenote`） | 统一只读免弹窗注解，将高频检索、3 跳静态审计、语法树查询、批量原子改码与 GUI 驱动下沉为确定性本机工具 |
| **L3 通用全局 Skill 层** | `skills/*/SKILL.md`（7 项） | 编排 `/plan → /fast → /swarm` 与 `/ponytail-audit` 生命周期、右侧栏 `task.md` 分层实时打勾协议、大文件防 OOM 纪律与多轨深度调研 |
| **L4 仓库本地 SSOT 层** | 目标仓库 `.gemini-devkit.json`、`AGENTS.md`、`.claude/skills/` 等 | 各项目独有的架构规范、测试命令与领域技能仍留在目标仓库内，由 `repo-skill-router` 按需实时直读，实现零上下文膨胀 |

---

## 3. 目标项目可插拔接入契约（`.gemini-devkit.json`）

工具包默认**零配置即可工作**（自动识别常见目录、忽略构建产物、提取 Python/TS/Go/Rust/MD 符号大纲）。如需定制项目级验证命令或技能根目录，在目标仓库根目录放置 `.gemini-devkit.json`（参考 `config/devkit.config.example.json`）：

- `skill_roots`：默认扫描 `.claude/skills`、`.cursor/skills`、`.agents/skills`；
- `verify_lanes`：可插拔配置 `python_syntax`、`ruff_undefined`、`tsc`、`pytest`、`vitest` 命令模板；
- `guardrails`：配置 `max_new_file_lines`（默认 `1000`）与 `forbid_ts_any`（默认 `true`）。
- `check_ts_relative_imports`：默认 `true`，`<5ms` 静态拦截嵌套目录 `./`、`../` 断链导入（`BROKEN_RELATIVE_IMPORT`）。

---

## 3.5 v1.1 零返工质量闭环设计（Slice +1 Layer & Ratchet Triad）

针对多文件改造中常见的「局部补丁盲区」（如修改异步等待却遗漏暂停态退出分支、忽略共用脚本其他入口、遗漏宿主机端口暴露或丢失脚本 `+x` 权限位），`v1.1.0` 在不增加云端往返轮次的前提下将三项约束内建于 L1–L3 层：

| 阶段 | 防返工机制 | 耗时增量 | 拦截的典型故障 |
| :--- | :--- | :---: | :--- |
| **探索期 (Wave 0)** | **Slice +1 Layer**：同一把切片连带读取兄弟状态机出口、相邻配置块、全部 caller 与部署拓扑 | `+0.02s ~ 0.05s` | 状态机线程泄漏、公共脚本误伤其他模式、容器 `host` 端口裸露 |
| **派发期 (Wave 0.5)** | **Worker 仓库红线头**：锁定 ORM `[REQUIRED]/[PK!=id]/[STR-UUID-TRAP]`、自定义异常基类、Ruff `I001` 与 `.tsx` Fast Refresh 边界 | `< 0.1s` | 反模式门禁飘红、`.tsx` 非组件导出告警、单测绕过 ASGI 路由层 |
| **验收期 (Wave 2)** | **5-Lane + 棘轮三件套 + 独立 `@verifier`**：增量 `ruff` + `eslint` + `git diff --summary` `100755` 权限位校验 + 只读 diff 挑刺 | `+1.2s ~ 2.8s`（小改）<br>`+12s ~ 20s`（大 Swarm） | 脚本丢失可执行位、IPv4/IPv6 双栈边界崩溃、跨文件重复 helper |

---

## 4. CUA 自动化配置安全原则

1. **绝不直接篡改 `Gemini.app` 内部数据库**：`~/Library/Application Support/com.google.GeminiMacOS/Data/custom-local-mcp-servers.store` 属于应用内部 CoreData/SwiftData 存储。安装器仅以 SQLite `mode=ro` 只读探测当前列表用于幂等 Diff，所有写操作均由 `cua-driver` 通过 `Gemini.app` 原生 UI 完成。
2. **默认半自动安全闸门**：当 `Gemini.app` 弹出「完整文件访问权限」或「连接确认」对话框时，默认暂停交由用户目视确认；仅在受信任本机显式指定 `--auto-approve` 时自动勾选通过。
3. **密钥零落盘、零硬编码**：所有 API Token / Key 仅从环境变量动态注入，生成的 `dist/mcp-resolved.json` 与 `dist/mcp-preview.md` 自动执行掩码脱敏。
