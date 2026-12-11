(function () {
  "use strict";

  const API_BASE = "http://127.0.0.1:8765";
  const MS_DEVICE_LOGIN_URL = "https://login.microsoft.com/device";
  const MS_DEVTUNNEL_DOCS_URL = "https://learn.microsoft.com/azure/developer/dev-tunnels/get-started";

  const FALLBACK_OFFICIAL_MCPS = [
    {
      id: "dev-turbo-mcp",
      name: "Dev Turbo Mcp（内置高速代码引擎）",
      description: "本机高速读写、AST 补丁与并发静态校验引擎，随软件内置免配置。",
      enabled: true,
      builtin: true,
    },
    {
      id: "filesystem",
      name: "Filesystem（官方本地文件系统 MCP）",
      description: "MCP 官方文件读写与目录检索服务。",
      enabled: false,
      builtin: false,
    },
    {
      id: "github",
      name: "GitHub（官方仓库与 PR 管理 MCP）",
      description: "官方 GitHub Issues、PR、代码检索与 Release 管理工具。",
      enabled: false,
      builtin: false,
    },
    {
      id: "playwright",
      name: "Playwright（微软官方浏览器自动化 MCP）",
      description: "微软官方 Playwright MCP，用于网页操作、截图与前端测试。",
      enabled: false,
      builtin: false,
    },
    {
      id: "fetch",
      name: "Fetch（官方网页内容抓取 MCP）",
      description: "官方网页抓取与 Markdown 转换服务。",
      enabled: false,
      builtin: false,
    },
    {
      id: "memory",
      name: "Memory（官方知识图谱记忆 MCP）",
      description: "基于本地 JSON 的持久化实体与关系记忆服务。",
      enabled: false,
      builtin: false,
    },
  ];

  function injectStyles() {
    if (document.getElementById("devkit-tunnel-mcp-style")) return;
    const style = document.createElement("style");
    style.id = "devkit-tunnel-mcp-style";
    style.textContent = `
      .devkit-tm-backdrop {
        position: fixed;
        inset: 0;
        z-index: 99980;
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 18px;
        background: rgba(34, 52, 76, 0.34);
        backdrop-filter: blur(8px);
        -webkit-backdrop-filter: blur(8px);
      }
      .devkit-tm-modal {
        width: min(780px, 100%);
        max-height: 88vh;
        overflow-y: auto;
        border-radius: 22px;
        padding: 24px 26px;
        background: var(--bg-panel, #FCFDFF);
        color: var(--ink, #2B3B4E);
        border: 1px solid rgba(202, 176, 118, 0.46);
        box-shadow: 0 24px 60px rgba(42, 70, 106, 0.22);
      }
      .devkit-tm-head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        margin-bottom: 16px;
      }
      .devkit-tm-head h2 { margin: 0; font-size: 19px; }
      .devkit-tm-close {
        border: 1px solid var(--border, rgba(111, 166, 220, 0.28));
        background: transparent;
        color: var(--ink-soft, #4E6075);
        border-radius: 999px;
        padding: 6px 14px;
        cursor: pointer;
        font-size: 13px;
      }
      .devkit-tm-section {
        margin-bottom: 16px;
        padding: 16px 18px;
        border-radius: 16px;
        background: var(--bg-subtle, rgba(111, 166, 220, 0.07));
        border: 1px solid var(--border, rgba(111, 166, 220, 0.2));
      }
      .devkit-tm-section h3 { margin: 0 0 10px; font-size: 15px; color: var(--ink, #2B3B4E); }
      .devkit-tm-row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
      .devkit-tm-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 12px;
        border-radius: 999px;
        font-size: 12.5px;
        font-weight: 600;
        background: var(--cream-active, #FAF5E8);
        color: var(--gold, #8C703B);
        border: 1px solid rgba(202, 176, 118, 0.44);
      }
      .devkit-tm-btn {
        cursor: pointer;
        border-radius: 999px;
        padding: 8px 16px;
        font-size: 13px;
        font-weight: 600;
        border: 1px solid var(--border, rgba(111, 166, 220, 0.34));
        background: var(--bg-panel, #FFFFFF);
        color: var(--ink, #2B3B4E);
        display: inline-flex;
        align-items: center;
        gap: 6px;
      }
      .devkit-tm-btn:disabled {
        opacity: 0.5;
        cursor: not-allowed;
      }
      .devkit-tm-btn-gold {
        background: var(--btn-gold-bg, linear-gradient(135deg, #FCF9F2 0%, #FAF5E8 100%));
        color: var(--gold, #8C703B);
        border-color: rgba(202, 176, 118, 0.52);
      }
      .devkit-tm-btn-sky {
        background: rgba(111, 166, 220, 0.16);
        color: var(--accent, #4A82BA);
        border-color: rgba(111, 166, 220, 0.4);
      }
      .devkit-tm-ms-option {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        padding: 12px 14px;
        margin-bottom: 12px;
        border-radius: 14px;
        background: var(--cream-active, #FAF5E8);
        border: 1px solid rgba(202, 176, 118, 0.48);
      }
      .devkit-tm-ms-option-title { font-size: 14px; font-weight: 700; margin-bottom: 3px; }
      .devkit-tm-ms-option-desc { font-size: 12px; color: var(--ink-soft, #4E6075); }
      .devkit-tm-device-box {
        margin-top: 12px;
        padding: 14px 16px;
        border-radius: 14px;
        background: var(--cream-active, #FAF5E8);
        border: 1px solid rgba(202, 176, 118, 0.54);
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }
      .devkit-tm-device-code {
        font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
        font-size: 24px;
        font-weight: 800;
        letter-spacing: 0.12em;
        color: var(--gold, #8C703B);
      }
      .devkit-tm-mcp-grid {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
        gap: 10px;
        margin-top: 8px;
      }
      .devkit-tm-mcp-card {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 10px;
        padding: 11px 13px;
        border-radius: 12px;
        background: var(--bg-panel, #FFFFFF);
        border: 1px solid var(--border, rgba(111, 166, 220, 0.22));
      }
      .devkit-tm-mcp-card.active {
        background: var(--cream-active, #FAF5E8);
        border-color: rgba(202, 176, 118, 0.46);
      }
      .devkit-tm-mcp-title { font-size: 13.5px; font-weight: 600; margin-bottom: 3px; }
      .devkit-tm-mcp-desc { font-size: 12px; color: var(--ink-muted, #687B92); line-height: 1.45; }
      .devkit-tm-custom-form {
        display: grid;
        grid-template-columns: 1fr 1.6fr auto;
        gap: 8px;
        margin-top: 12px;
      }
      .devkit-tm-input {
        padding: 8px 11px;
        border-radius: 10px;
        border: 1px solid var(--border, rgba(111, 166, 220, 0.3));
        background: var(--bg-panel, #FFFFFF);
        color: var(--ink, #2B3B4E);
        font-size: 12.5px;
      }
      .devkit-tm-code {
        margin-top: 10px;
        padding: 11px 13px;
        border-radius: 12px;
        background: var(--bg-panel, #FFFFFF);
        border: 1px solid var(--border, rgba(111, 166, 220, 0.24));
        font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
        font-size: 12px;
        white-space: pre-wrap;
        word-break: break-all;
        max-height: 150px;
        overflow: auto;
      }
      .devkit-tm-hint { font-size: 12.5px; color: var(--ink-soft, #4E6075); margin-top: 8px; line-height: 1.55; }
      .devkit-tm-floating-btn {
        position: fixed;
        right: 22px;
        bottom: 22px;
        z-index: 9000;
        cursor: pointer;
        border-radius: 999px;
        padding: 10px 18px;
        font-size: 13.5px;
        font-weight: 600;
        background: var(--btn-gold-bg, linear-gradient(135deg, #FCF9F2 0%, #FAF5E8 100%));
        color: var(--gold, #8C703B);
        border: 1px solid rgba(202, 176, 118, 0.54);
        box-shadow: 0 10px 28px rgba(42, 70, 106, 0.16);
      }
    `;
    document.head.appendChild(style);
  }

  async function apiFetch(path, options) {
    const res = await fetch(API_BASE + path, options);
    const data = await res.json();
    if (!res.ok) data._httpStatus = res.status;
    return data;
  }

  async function openExternalUrl(url) {
    try {
      const r = await apiFetch("/_desktop/api/open-url", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      if (r && r.ok) return true;
    } catch (_err) {
      // Fallback below
    }
    if (window.__TAURI__ && window.__TAURI__.shell && window.__TAURI__.shell.open) {
      window.__TAURI__.shell.open(url);
      return true;
    }
    window.open(url, "_blank", "noopener,noreferrer");
    return false;
  }

  function hideQuickNoLoginOption() {
    const quickBtn = document.getElementById("modeQuickBtn");
    if (quickBtn) {
      quickBtn.style.display = "none";
    }
  }

  function bindFixedDomainTrigger() {
    const all = document.querySelectorAll("button, .mode-card, .tab, .pill, [data-mode]");
    for (const el of all) {
      const txt = (el.textContent || "").trim();
      if (txt.includes("固定域名模式") && !el.dataset.tmBound) {
        el.dataset.tmBound = "1";
        el.style.cursor = "pointer";
        el.addEventListener("click", (e) => {
          e.preventDefault();
          openTunnelMcpModal();
        });
      }
    }

    const oldFab = document.getElementById("devkit-tm-fab");
    if (oldFab) oldFab.remove();
  }

  let pollTimer = null;
  let isPolling = false;
  let inputsHydrated = false;

  function renderDeviceCode(code, loginUrl) {
    const box = document.getElementById("tm-device-box");
    const codeEl = document.getElementById("tm-device-code-val");
    if (!box || !codeEl) return;
    if (code) {
      box.style.display = "flex";
      codeEl.textContent = code;
      box.dataset.loginUrl = loginUrl || MS_DEVICE_LOGIN_URL;
    } else {
      box.style.display = "none";
    }
  }

  function renderMcpCards(mcpGrid, mcps, backendReady) {
    if (!mcpGrid) return;
    mcpGrid.innerHTML = "";
    const list = mcps && mcps.length ? mcps : FALLBACK_OFFICIAL_MCPS;
    for (const item of list) {
      const card = document.createElement("div");
      card.className = "devkit-tm-mcp-card" + (item.enabled ? " active" : "");
      card.innerHTML = `
        <div>
          <div class="devkit-tm-mcp-title">${item.name}</div>
          <div class="devkit-tm-mcp-desc">${item.description || ""}</div>
        </div>
        <label style="display:flex;align-items:center;gap:6px;font-size:12px;cursor:pointer;white-space:nowrap;">
          <input type="checkbox" ${item.enabled ? "checked" : ""} ${item.builtin ? "disabled" : ""} />
          ${item.builtin ? "内置" : item.enabled ? "已启用" : "启用"}
        </label>
      `;
      const cb = card.querySelector("input[type=checkbox]");
      if (cb && !item.builtin) {
        cb.addEventListener("change", async () => {
          if (!backendReady) {
            item.enabled = cb.checked;
            card.classList.toggle("active", cb.checked);
            return;
          }
          await apiFetch("/_desktop/api/mcps", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "toggle", id: item.id, enabled: cb.checked }),
          });
          refreshModalContent();
        });
      }
      mcpGrid.appendChild(card);
    }
  }

  async function refreshModalContent() {
    const modal = document.getElementById("devkit-tm-modal");
    if (!modal || isPolling) return;
    isPolling = true;

    const statusBadge = document.getElementById("tm-auth-badge");
    const loginActions = document.getElementById("tm-login-actions");
    const switchAcctBtn = document.getElementById("tm-switch-account-btn");
    const tunnelBadge = document.getElementById("tm-tunnel-badge");
    const mcpUrlBox = document.getElementById("tm-mcp-url");
    const snippetBox = document.getElementById("tm-gemini-snippet");
    const mcpGrid = document.getElementById("tm-mcp-grid");
    const installBtn = document.getElementById("tm-install-btn");
    const startBtn = document.getElementById("tm-start-btn");
    const stopBtn = document.getElementById("tm-stop-btn");
    const copyUrlBtn = document.getElementById("tm-copy-url-btn");
    const importBanner = document.getElementById("tm-import-banner");
    const msgEl = document.getElementById("tm-login-msg");

    try {
      const data = await apiFetch("/_desktop/api/mcps");
      if (data.error === "Unknown desktop API route" || data._httpStatus === 404) {
        renderMcpCards(mcpGrid, FALLBACK_OFFICIAL_MCPS, false);
        if (statusBadge) statusBadge.textContent = "端口 8765 仍被旧版网桥占用";
        return;
      }

      const st = data.tunnel || {};
      const mcps = data.mcps || FALLBACK_OFFICIAL_MCPS;

      const tidInput = document.getElementById("tm-tunnel-id-input");
      const secInput = document.getElementById("tm-secret-path-input");
      if (!inputsHydrated) {
        if (tidInput && document.activeElement !== tidInput && st.tunnel_id) {
          tidInput.value = st.tunnel_id;
        }
        if (secInput && document.activeElement !== secInput && st.secret_path) {
          secInput.value = st.secret_path;
        }
        if (st.tunnel_id || st.secret_path) {
          inputsHydrated = true;
        }
      }

      if (statusBadge) {
        if (!st.installed) {
          statusBadge.textContent = "未安装 devtunnel";
        } else if (st.logged_in) {
          statusBadge.textContent = "已授权复用本机凭据：" + (st.account || "Microsoft 已登录");
        } else {
          statusBadge.textContent = "未登录 Microsoft 账号";
        }
      }

      if (installBtn) installBtn.style.display = st.installed ? "none" : "inline-flex";
      if (loginActions) loginActions.style.display = st.logged_in ? "none" : "flex";
      if (switchAcctBtn) switchAcctBtn.style.display = st.logged_in ? "inline-flex" : "none";

      if (st.logged_in && msgEl && !st.last_error) {
        msgEl.textContent = "微软授权凭据与本机固定密钥已持久化保存，30 天固定域名免重复登录。直接点击下方“静默启动隧道服务”即可。";
      }

      renderDeviceCode(st.logged_in ? "" : st.device_code, st.login_url);

      if (tunnelBadge) {
        tunnelBadge.textContent = st.running
          ? "后台静默运行中（无黑框） · " + (st.uptime_sec || 0) + "s"
          : "隧道未开启";
      }
      if (startBtn) startBtn.disabled = !st.logged_in || st.running;
      if (stopBtn) stopBtn.disabled = !st.running;
      if (copyUrlBtn) copyUrlBtn.disabled = !(st.mcp_url && st.mcp_url.startsWith("https://"));

      if (mcpUrlBox) {
        mcpUrlBox.textContent = st.mcp_url
          ? st.mcp_url
          : "点击“静默启动隧道服务”后，30 天固定域名 MCP 地址会自动显示在这里。";
      }

      if (importBanner) {
        importBanner.style.display = st.running && st.mcp_url ? "block" : "none";
      }

      if (snippetBox) {
        snippetBox.textContent = JSON.stringify(data.gemini_snippet || {}, null, 2);
      }

      renderMcpCards(mcpGrid, mcps, true);
    } catch (_err) {
      renderMcpCards(mcpGrid, FALLBACK_OFFICIAL_MCPS, false);
      if (statusBadge) statusBadge.textContent = "等待本机后端 127.0.0.1:8765 就绪...";
    } finally {
      isPolling = false;
    }
  }

  async function triggerLogin(provider, mode = "browser", force = false) {
    const msgEl = document.getElementById("tm-login-msg");
    if (msgEl) {
      msgEl.textContent = mode === "device"
        ? "正在获取一次性权限代码并打开浏览器..."
        : "正在检查本机授权或唤起浏览器一次性登录...";
    }
    try {
      const r = await apiFetch("/_desktop/api/tunnel/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, mode, force }),
      });
      if (!r.ok) {
        if (msgEl) msgEl.textContent = r.error || "授权失败";
        return;
      }
      if (r.already_logged_in) {
        if (msgEl) msgEl.textContent = r.message || "已复用本机授权，无需重新登录。";
        refreshModalContent();
        return;
      }
      if (r.device_code) {
        renderDeviceCode(r.device_code, r.login_url);
      }
      if (msgEl) msgEl.textContent = r.message || "已唤起默认浏览器";
    } catch (_err) {
      if (msgEl) msgEl.textContent = "无法连接本机后端 127.0.0.1:8765，请确认 devkit-bridge.exe 已启动。";
    }
  }

  function openTunnelMcpModal() {
    injectStyles();
    if (document.getElementById("devkit-tm-backdrop")) {
      refreshModalContent();
      return;
    }

    const backdrop = document.createElement("div");
    backdrop.id = "devkit-tm-backdrop";
    backdrop.className = "devkit-tm-backdrop";
    backdrop.innerHTML = `
      <div class="devkit-tm-modal" id="devkit-tm-modal">
        <div class="devkit-tm-head">
          <h2>✦ 30 天固定域名模式（Dev Tunnels）与官方 MCP</h2>
          <div class="devkit-tm-row">
            <button type="button" class="devkit-tm-btn devkit-tm-btn-gold" id="tm-enter-dashboard-btn">完成配置，进入主控制台 →</button>
            <button type="button" class="devkit-tm-close" id="tm-close-btn">关闭</button>
          </div>
        </div>

        <div class="devkit-tm-section">
          <h3>第 1 步 · 微软授权状态（已登录自动复用，30 天免重登）</h3>
          <div class="devkit-tm-row" style="justify-content:space-between;">
            <span class="devkit-tm-pill" id="tm-auth-badge">正在检查本机授权状态...</span>
            <div class="devkit-tm-row">
              <button type="button" class="devkit-tm-btn devkit-tm-btn-sky" id="tm-install-btn" style="display:none;">一键安装 devtunnel</button>
              <button type="button" class="devkit-tm-btn" id="tm-switch-account-btn" style="display:none;">切换账号</button>
              <button type="button" class="devkit-tm-btn devkit-tm-btn-sky" id="tm-open-ms-docs-url">官方指南</button>
            </div>
          </div>

          <div class="devkit-tm-row" id="tm-login-actions" style="margin-top:12px;">
            <button type="button" class="devkit-tm-btn devkit-tm-btn-gold" id="tm-login-ms-btn">设备码授权登录（推荐，Microsoft -e -d）</button>
            <button type="button" class="devkit-tm-btn" id="tm-open-ms-auth-url">浏览器直连授权（备用）</button>
            <button type="button" class="devkit-tm-btn" id="tm-login-gh-btn">使用 GitHub 账号授权（-g -d）</button>
          </div>

          <div class="devkit-tm-device-box" id="tm-device-box" style="display:none;">
            <div>
              <div style="font-size:12px;color:var(--ink-soft,#4E6075);margin-bottom:4px;">一次性权限代码（粘贴到浏览器输入框）：</div>
              <div class="devkit-tm-device-code" id="tm-device-code-val">--------</div>
            </div>
            <div class="devkit-tm-row">
              <button type="button" class="devkit-tm-btn devkit-tm-btn-gold" id="tm-copy-device-code">复制权限代码</button>
              <button type="button" class="devkit-tm-btn devkit-tm-btn-sky" id="tm-reopen-login-url">再次打开浏览器</button>
            </div>
          </div>
          <div class="devkit-tm-hint" id="tm-login-msg">正在读取本机微软授权与固定密钥状态...</div>
        </div>

        <div class="devkit-tm-section">
          <h3>第 2 步 · 复用已有隧道与密钥（免重绑 Gemini）并启动</h3>
          <div class="devkit-tm-custom-form" style="margin-top:0;margin-bottom:10px;">
            <input class="devkit-tm-input" id="tm-tunnel-id-input" placeholder="已有 Tunnel ID（如 my-tunnel-xxxx.asse，留空自动创建）" />
            <input class="devkit-tm-input" id="tm-secret-path-input" placeholder="已有 Secret Path（留空沿用当前高熵密钥）" />
            <button type="button" class="devkit-tm-btn devkit-tm-btn-sky" id="tm-save-reuse-btn">保存复用配置</button>
          </div>
          <div class="devkit-tm-row">
            <span class="devkit-tm-pill" id="tm-tunnel-badge">隧道未开启</span>
            <button type="button" class="devkit-tm-btn devkit-tm-btn-gold" id="tm-start-btn">静默启动隧道服务</button>
            <button type="button" class="devkit-tm-btn" id="tm-stop-btn">停止隧道并关闭端口</button>
            <button type="button" class="devkit-tm-btn devkit-tm-btn-sky" id="tm-copy-url-btn">复制 MCP 地址</button>
            <button type="button" class="devkit-tm-btn" id="tm-copy-json-btn">复制 Gemini 配置 JSON</button>
          </div>
          <div class="devkit-tm-code" id="tm-mcp-url">等待启动...</div>
          <div class="devkit-tm-hint" id="tm-import-banner" style="display:none;padding:10px 12px;border-radius:10px;background:var(--cream-active,#FAF5E8);border:1px solid rgba(202,176,118,0.46);">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
              <span><strong>隧道已就绪！</strong> 若复用了原有 Tunnel ID 与 Secret Path，Gemini 无需重新绑定；若是新域名，请复制上方地址导入 Gemini。</span>
              <button type="button" class="devkit-tm-btn devkit-tm-btn-gold" id="tm-banner-next-btn">进入主控制台 →</button>
            </div>
          </div>
          <div class="devkit-tm-code" id="tm-gemini-snippet">{}</div>
        </div>

        <div class="devkit-tm-section">
          <h3>第 3 步 · 远程内置引擎与本地 CLI 配置片段（选填）</h3>
          <div class="devkit-tm-hint" style="margin-top:0;margin-bottom:10px;">说明：上方 HTTPS 隧道地址仅托管内置的 Dev Turbo Mcp；下方勾选的官方/自定义 <code>stdio</code> MCP 会生成本地客户端配置 JSON 片段，不会经由远程 HTTPS 隧道转发。</div>
          <div class="devkit-tm-mcp-grid" id="tm-mcp-grid"></div>
          <div class="devkit-tm-custom-form">
            <input class="devkit-tm-input" id="tm-custom-name" placeholder="自定义 MCP 名称（如 sqlite）" />
            <input class="devkit-tm-input" id="tm-custom-cmd" placeholder="启动命令（如 npx -y @modelcontextprotocol/server-sqlite）" />
            <button type="button" class="devkit-tm-btn devkit-tm-btn-sky" id="tm-add-custom-btn">添加 MCP</button>
          </div>
        </div>
      </div>
    `;

    document.body.appendChild(backdrop);

    inputsHydrated = false;

    const onKeyDown = (e) => {
      if (e.key === "Escape") closeModal();
    };

    const closeModal = () => {
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
      isPolling = false;
      document.removeEventListener("keydown", onKeyDown);
      backdrop.remove();
      const refreshBtn = document.getElementById("refreshBtn");
      if (refreshBtn) refreshBtn.click();
    };

    document.addEventListener("keydown", onKeyDown);
    document.getElementById("tm-close-btn").addEventListener("click", closeModal);
    const enterDashBtn = document.getElementById("tm-enter-dashboard-btn");
    if (enterDashBtn) enterDashBtn.addEventListener("click", closeModal);
    const bannerNextBtn = document.getElementById("tm-banner-next-btn");
    if (bannerNextBtn) bannerNextBtn.addEventListener("click", closeModal);
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closeModal();
    });

    document.getElementById("tm-open-ms-auth-url").addEventListener("click", () => {
      triggerLogin("microsoft", "browser", false);
    });
    document.getElementById("tm-login-ms-btn").addEventListener("click", () => {
      triggerLogin("microsoft", "device", false);
    });
    document.getElementById("tm-login-gh-btn").addEventListener("click", () => {
      triggerLogin("github", "device", false);
    });
    document.getElementById("tm-switch-account-btn").addEventListener("click", () => {
      triggerLogin("microsoft", "device", true);
    });
    document.getElementById("tm-open-ms-docs-url").addEventListener("click", () => {
      openExternalUrl(MS_DEVTUNNEL_DOCS_URL);
    });

    document.getElementById("tm-copy-device-code").addEventListener("click", async () => {
      const code = (document.getElementById("tm-device-code-val").textContent || "").trim();
      if (!code || code === "--------") return;
      await navigator.clipboard.writeText(code);
      const b = document.getElementById("tm-copy-device-code");
      b.textContent = "已复制代码";
      setTimeout(() => { b.textContent = "复制权限代码"; }, 1800);
    });

    document.getElementById("tm-reopen-login-url").addEventListener("click", () => {
      const box = document.getElementById("tm-device-box");
      openExternalUrl((box && box.dataset.loginUrl) || MS_DEVICE_LOGIN_URL);
    });

    const msgEl = document.getElementById("tm-login-msg");

    document.getElementById("tm-install-btn").addEventListener("click", async () => {
      const r = await apiFetch("/_desktop/api/tunnel/install", { method: "POST" });
      if (msgEl) msgEl.textContent = r.message || r.error || "已触发安装";
    });

    document.getElementById("tm-save-reuse-btn").addEventListener("click", async () => {
      const tid = (document.getElementById("tm-tunnel-id-input").value || "").trim();
      const sec = (document.getElementById("tm-secret-path-input").value || "").trim().replace(/^\/+|\/+$/g, "");
      const payload = { tunnel_id: tid };
      if (sec) payload.secret_path = sec;
      const r = await apiFetch("/_desktop/api/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (msgEl) {
        msgEl.textContent = r.ok
          ? "已保存 Tunnel ID 与 Secret Path！点击“静默启动隧道服务”即可按该配置复用上线。"
          : "保存失败：" + (r.error || "未知错误");
      }
      refreshModalContent();
    });

    document.getElementById("tm-start-btn").addEventListener("click", async () => {
      const tid = (document.getElementById("tm-tunnel-id-input").value || "").trim();
      const sec = (document.getElementById("tm-secret-path-input").value || "").trim().replace(/^\/+|\/+$/g, "");
      if (msgEl) msgEl.textContent = "正在后台静默启动 30 天固定域名隧道（无命令行窗口）...";
      const payload = { port: 8765 };
      if (tid) payload.tunnel_id = tid;
      if (sec) payload.secret_path = sec;
      const r = await apiFetch("/_desktop/api/tunnel/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!r.ok && msgEl) {
        msgEl.textContent = "启动失败：" + (r.error || "未知错误");
      } else if (msgEl) {
        msgEl.textContent = "隧道已在后台静默开启！可点击“进入主控制台”返回工作台，或复制上方 MCP 地址导入 Gemini。";
      }
      refreshModalContent();
    });

    document.getElementById("tm-stop-btn").addEventListener("click", async () => {
      if (msgEl) msgEl.textContent = "正在停止隧道并释放 8765 端口...";
      try {
        await apiFetch("/_desktop/api/tunnel/stop", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ shutdown_port: true }),
        });
      } catch (_err) {
        // Expected when the bridge exits and closes port 8765 immediately
      }
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
      const tunnelBadge = document.getElementById("tm-tunnel-badge");
      if (tunnelBadge) tunnelBadge.textContent = "隧道与 8765 端口已关闭";
      const startBtn = document.getElementById("tm-start-btn");
      const stopBtn = document.getElementById("tm-stop-btn");
      if (startBtn) startBtn.disabled = true;
      if (stopBtn) stopBtn.disabled = true;
      if (msgEl) {
        msgEl.textContent = "已安全停止隧道并释放本机 8765 端口。如需重新开启，请重新启动桌面端。";
      }
    });

    document.getElementById("tm-add-custom-btn").addEventListener("click", async () => {
      const nameEl = document.getElementById("tm-custom-name");
      const cmdEl = document.getElementById("tm-custom-cmd");
      const name = (nameEl.value || "").trim();
      const command = (cmdEl.value || "").trim();
      if (!name || !command) return;
      await apiFetch("/_desktop/api/mcps", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "add", name, command }),
      });
      nameEl.value = "";
      cmdEl.value = "";
      refreshModalContent();
    });

    document.getElementById("tm-copy-url-btn").addEventListener("click", async () => {
      const text = (document.getElementById("tm-mcp-url").textContent || "").trim();
      if (!text.startsWith("https://")) return;
      await navigator.clipboard.writeText(text);
      const b = document.getElementById("tm-copy-url-btn");
      b.textContent = "已复制 MCP 地址";
      setTimeout(() => { b.textContent = "复制 MCP 地址"; }, 1800);
    });

    document.getElementById("tm-copy-json-btn").addEventListener("click", async () => {
      const text = (document.getElementById("tm-gemini-snippet").textContent || "").trim();
      await navigator.clipboard.writeText(text);
      const b = document.getElementById("tm-copy-json-btn");
      b.textContent = "已复制 JSON";
      setTimeout(() => { b.textContent = "复制 Gemini 配置 JSON"; }, 1800);
    });

    renderMcpCards(document.getElementById("tm-mcp-grid"), FALLBACK_OFFICIAL_MCPS, false);
    refreshModalContent();
    pollTimer = setInterval(refreshModalContent, 2000);
  }

  function init() {
    injectStyles();
    hideQuickNoLoginOption();
    bindFixedDomainTrigger();
    setTimeout(() => {
      hideQuickNoLoginOption();
      bindFixedDomainTrigger();
    }, 800);
  }

  window.__devkitOpenTunnelModal = openTunnelMcpModal;
  window.addEventListener("devkit:notice-accepted", () => {
    openTunnelMcpModal();
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
