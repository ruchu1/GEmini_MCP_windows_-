# 基于 `cua-driver` 的 `Gemini.app` 自动化配置指南

> 核心实现：`installer/cua_automator.py`

---

## 1. 工作原理与状态机

`cua_automator.py` 全程遵循 `cua-driver` 的「**精准目标 → 窄范围观察 → Token 语义操作 → 关键检查点验证**」闭环：

```mermaid
stateDiagram-v2
    [*] --> ReadOnlyDiff: mode=ro 读取已注册 MCP
    ReadOnlyDiff --> StartSession: 存在待安装项 (start_session)
    ReadOnlyDiff --> [*]: 全部已存在 (幂等跳过)
    StartSession --> LocateSettings: list_apps / list_windows / Cmd+,
    LocateSettings --> ExtensionsTab: query 匹配「扩展程序|Extensions」
    ExtensionsTab --> FillForm: 点击添加 -> 切本地 -> set_value 填表
    FillForm --> ConsentGate: 提交后观测权限/连接确认弹窗
    ConsentGate --> PauseUser: 默认半自动模式 (等待用户确认)
    ConsentGate --> AutoConfirm: --auto-approve 自动勾选连接
    PauseUser --> NextItem
    AutoConfirm --> NextItem
    NextItem --> EndSession: 全部完成 (finally 保证 end_session)
    EndSession --> [*]
```

---

## 2. 稳定性与兼容性设计

1. **中英文双语语义检索**：所有 `get_window_state(query=...)` 与元素匹配正则同时覆盖中文与英文界面文案（如 `扩展程序|Extensions`、`添加|Add`、`本地|Local`、`名称|Name`、`命令|Command`、`上传技能|Upload.*Skill`），避免 macOS 系统语言切换导致定位失效。
2. **零脆弱绝对坐标**：所有按钮点击与文本写入均使用 `snapshot_id:row` 语义 `element_token` 与 `set_value`，避免因窗口缩放、外接屏 DPI 变化导致点偏。
3. **长命令无丢字写入**：针对含大量环境变量的 MCP Command 字段，直接使用无障碍 `set_value` 整体写入，规避逐字键入时被输入法或转义符干扰。
4. **会话异常安全回收**：通过 Python 上下文管理器（`with GeminiCuaAutomator(...)`）在 `finally` 中必然调用 `end_session`，不残留孤儿 CUA 会话，也不关闭用户的 `Gemini.app`。
5. **Skill 导入双通道兜底**：
   - `--skill-mode ui`（默认）：驱动 `Gemini.app` 原生 `UploadSkill` 弹窗，在 macOS 文件选择框（`NSOpenPanel`）中通过 `Cmd+Shift+G` 精确输入 `dist/skills/<name>.zip` 绝对路径并回车导入，自动识别 `already exists / 已存在` 并跳过。
   - `--skill-mode chat-bootstrap`：若不同版本 `Gemini.app` 调整了 Skills UI 入口位置，可一键切换至对话兜底模式，将生成的 `dist/skills/bootstrap_prompt.md` 自动填入新建 Task 对话（默认暂停等你确认发送），通过内置 `skills:save_skill` 完成全局注册。

---

## 3. 前置权限准备（macOS）

首次在新 Mac 上使用前，运行：
```bash
cua-driver permissions status --json
```
确认以下三项均为 `true`：
- `daemon_running: true`
- `accessibility: true`
- `screen_recording: true`

若未授权，运行 `cua-driver permissions grant` 按系统引导在「系统设置 → 隐私与安全性」中勾选 `CuaDriver` 即可。

---

## 4. 常用命令速查

| 场景 | 命令 |
| :--- | :--- |
| 仅体检与只读比对 | `python3 installer/gemini_devkit_setup.py doctor && python3 installer/gemini_devkit_setup.py diff` |
| 零副作用预演 | `python3 installer/gemini_devkit_setup.py install-mcp --dry-run` |
| 仅安装单个 MCP（安全模式） | `python3 installer/gemini_devkit_setup.py install-mcp --only dev-turbo` |
| 更新已有但命令变更的 MCP | `python3 installer/gemini_devkit_setup.py install-mcp --update-existing` |
| 受信任本机一键全自动装配 | `python3 installer/gemini_devkit_setup.py all --repo /path/to/repo --auto-approve` |
| 兜底通道导入全部 Skill | `python3 installer/gemini_devkit_setup.py install-skills --skill-mode chat-bootstrap` |
