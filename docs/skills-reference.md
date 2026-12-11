# 7 大通用全局 Skill 文档与打包规范手册

> 版本: 1.2.0 | 更新日期: 2026-12-08  
> 对应源码目录：`skills/`  
> 打包校验器：`installer/skill_packager.py`

---

## 1. 7 大全局 Skill 全景矩阵

| Skill 名称（kebab-case） | 定位与职责 | 协作工具 / MCP | 典型触发场景 |
| :--- | :--- | :--- | :--- |
| **`antigravity-dev-engine`** | 极速分析（含 Slice +1 Layer）、`/plan` 契约蓝图、`/fast` 并行改码与 5-Lane+棘轮验收总控 | `dev-turbo`、`ask_question`、`artifacts/planner/task.md` | 功能设计、架构评审、跨栈新功能开发、复杂排障 |
| **`fast-file-ops`** | 大型代码库渐进式读写、兄弟分支扩切、模块结构保护与双步校验规范 | `dev-turbo`、`agy-fast`、`ast-grep`、内置 `git` MCP | 模块寻址、调用链追踪、`>300` 行大文件切片与多文件联动编辑 |
| **`ponytail-audit`** | 单轮只读高级工程师质量审计：`<0.3s` 3 跳拓扑闭合 + `AGENTS.md` 家规对齐 + Python/TS 静态反模式与死组件扫描 | `dev-turbo:dev_audit_pack`、`dev_pack_slices`、`dev_turbo.py audit-pack` | 模块/全仓质量体检、性能与并发瓶颈排查、安全漏洞与冗余代码清理（`/ponytail-audit`） |
| **`repo-skill-router`** | 仓库本地 SSOT 技能零膨胀路由器 | `dev-turbo:dev_design_pack`、`client:view_file` | 任意含 `.claude/skills` / `.cursor/skills` / `.agents/skills` / `AGENTS.md` 的项目 |
| **`antigravity-swarm`** | 多智能体并行开发、Worker 仓库红线注入与独立 `@verifier` 对抗验收蜂群 | `swarm_ctl.py`、`dev_swarm_dispatch`、`invoke_subagent`、`BOARD.md` | `7+` 文件跨模块开发、多包测试并行修复、多角度代码审计 |
| **`gemini-frontend-design`** | 高完成度 Web 前端视觉、明暗主题、等宽指标与克制动效规范 | 结合目标仓库本地设计系统 | 新建工作台/门户/驾驶舱或升级存量界面视觉品质 |
| **`deep-research`** | 多轨道并发深度调研与一手来源核验（5 步协议） | 并发检索与一手文档验证 | 外部技术标准对比、架构选型、深度竞品/生态评估 |

---

## 2. `Gemini.app` `UploadSkill` 严格校验规范

通过实测分析 `Gemini.app` 客户端校验逻辑，所有待导入的 Skill 文件夹或 `.zip` 压缩包必须同时满足以下 6 条硬约束（由 `skill_packager.py` 在打包阶段自动卡控）：

1. **根目录必须存在 `SKILL.md`**（缺失报 `RemySkillsUploadSkillMdMissing`）。
2. **合法的 YAML Frontmatter**：文件首行必须为 `---` 且有匹配的闭合 `---`（否则报 `RemySkillsUploadSkillMdInvalidFrontmatter`）。
3. **必填 `name` 且为严格 `kebab-case`**：仅允许小写字母、数字与连字符 `^[a-z0-9]+(?:-[a-z0-9]+)*$`（否则报 `RemySkillsUploadSkillNameInvalid`）。
4. **目录名与 `name` 完全一致**：例如 `skills/fast-file-ops/SKILL.md` 中的 `name` 必须为 `fast-file-ops`。
5. **必填精炼 `description`**：不能为空且建议控制在 `<= 500` 字符（防止触发 `RemySkillsUploadSkillDescriptionTooLong`）。
6. **非空指令正文**：闭合 `---` 之后必须存在具体可执行的 Markdown 指南内容。

---

## 3. 打包与导入方法

### 一键校验并生成 `.zip` 归档与兜底提示词
```bash
python3 installer/gemini_devkit_setup.py build --repo /path/to/repo
```
输出产物位于 `dist/skills/`：
- `<skill-name>.zip`：顶层包含 `<skill-name>/SKILL.md`，可直接通过 `Gemini.app` 的上传弹窗导入；
- `manifest.json`：含全部校验结果与 SHA-256 摘要；
- `bootstrap_prompt.md`：当 UI 入口变化时，用于 `--skill-mode chat-bootstrap` 触发 `skills:save_skill` 的一键批量注册提示词。

### 自动导入到 `Gemini.app`
```bash
# 主通道：通过 cua-driver 驱动 Gemini.app 原生 UploadSkill 弹窗 + macOS 文件选择器
python3 installer/gemini_devkit_setup.py install-skills --skill-mode ui

# 兜底通道：由 cua-driver 将批量注册提示词注入 Gemini.app Task 对话执行 skills:save_skill
python3 installer/gemini_devkit_setup.py install-skills --skill-mode chat-bootstrap
```
