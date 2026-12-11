(function () {
  "use strict";

  const PROJECT_SOURCE_URL = "https://github.com/ruchu1/GEmini_MCP_windows_-";

  function buildStyles() {
    const style = document.createElement("style");
    style.id = "devkit-startup-notice-style";
    style.textContent = `
      .devkit-notice-backdrop {
        position: fixed;
        inset: 0;
        z-index: 99999;
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 20px;
        background: rgba(34, 52, 76, 0.36);
        backdrop-filter: blur(8px);
        -webkit-backdrop-filter: blur(8px);
        animation: devkitNoticeFadeIn 0.22s ease-out;
      }
      @keyframes devkitNoticeFadeIn {
        from { opacity: 0; }
        to { opacity: 1; }
      }
      .devkit-notice-card {
        width: min(520px, 100%);
        border-radius: 20px;
        padding: 26px 28px 22px;
        background: var(--bg-panel, #FCFDFF);
        color: var(--ink, #2B3B4E);
        border: 1px solid rgba(202, 176, 118, 0.48);
        box-shadow: 0 22px 54px rgba(42, 70, 106, 0.22);
        font-family: inherit;
      }
      .devkit-notice-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 12px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 600;
        background: var(--cream-active, #FAF5E8);
        color: var(--gold, #A4864E);
        border: 1px solid rgba(202, 176, 118, 0.44);
        margin-bottom: 12px;
      }
      .devkit-notice-title {
        margin: 0 0 14px;
        font-size: 20px;
        font-weight: 700;
        letter-spacing: 0.01em;
        color: var(--ink, #2B3B4E);
      }
      .devkit-notice-list {
        margin: 0 0 16px;
        padding: 0;
        list-style: none;
        display: grid;
        gap: 10px;
        font-size: 13.5px;
        line-height: 1.65;
        color: var(--ink-soft, #4E6075);
      }
      .devkit-notice-list li {
        padding: 10px 13px;
        border-radius: 12px;
        background: var(--bg-subtle, rgba(111, 166, 220, 0.08));
        border: 1px solid var(--border, rgba(111, 166, 220, 0.2));
      }
      .devkit-notice-warn {
        background: var(--cream-active, #FAF5E8) !important;
        border-color: rgba(202, 176, 118, 0.48) !important;
        color: var(--ink, #2B3B4E) !important;
        font-weight: 600;
      }
      .devkit-notice-source {
        margin: 0 0 14px;
        padding: 10px 13px;
        border-radius: 12px;
        background: var(--bg-card, rgba(255, 255, 255, 0.72));
        border: 1px solid var(--border, rgba(111, 166, 220, 0.22));
        font-size: 12.5px;
        word-break: break-all;
      }
      .devkit-notice-source-label {
        font-weight: 600;
        color: var(--ink, #2B3B4E);
        margin-bottom: 4px;
      }
      .devkit-notice-source a {
        color: var(--accent, #5B93CC);
        text-decoration: none;
      }
      .devkit-notice-source a:hover {
        text-decoration: underline;
      }
      .devkit-notice-credit {
        margin: 0 0 18px;
        font-size: 12.5px;
        color: var(--ink-muted, #6E8096);
        text-align: center;
      }
      .devkit-notice-actions {
        display: flex;
        justify-content: flex-end;
        gap: 10px;
      }
      .devkit-notice-btn {
        cursor: pointer;
        border-radius: 999px;
        padding: 9px 18px;
        font-size: 13.5px;
        font-weight: 600;
        transition: transform 0.15s ease, box-shadow 0.15s ease;
      }
      .devkit-notice-btn:active {
        transform: scale(0.98);
      }
      .devkit-notice-btn-secondary {
        background: transparent;
        color: var(--ink-soft, #4E6075);
        border: 1px solid var(--border, rgba(111, 166, 220, 0.32));
      }
      .devkit-notice-btn-primary {
        background: var(--btn-gold-bg, linear-gradient(135deg, #FCF9F2 0%, #FAF5E8 100%));
        color: var(--gold, #8C703B);
        border: 1px solid rgba(202, 176, 118, 0.52);
        box-shadow: 0 4px 14px rgba(196, 170, 114, 0.18);
      }
    `;
    document.head.appendChild(style);
  }

  function showStartupNotice() {
    if (document.getElementById("devkit-startup-notice")) return;
    buildStyles();

    const hasValidUrl =
      PROJECT_SOURCE_URL &&
      /^https?:\/\//i.test(PROJECT_SOURCE_URL) &&
      !PROJECT_SOURCE_URL.includes("https://github.com/你的GitHub用户名/gemini-desktop-devkit");

    const backdrop = document.createElement("div");
    backdrop.id = "devkit-startup-notice";
    backdrop.className = "devkit-notice-backdrop";
    backdrop.setAttribute("role", "dialog");
    backdrop.setAttribute("aria-modal", "true");
    backdrop.setAttribute("aria-labelledby", "devkit-notice-heading");

    const sourceHtml = hasValidUrl
      ? `<a href="${PROJECT_SOURCE_URL}" target="_blank" rel="noopener noreferrer">${PROJECT_SOURCE_URL}</a>`
      : `<span>${PROJECT_SOURCE_URL || "请配置项目源地址"}</span>`;

    backdrop.innerHTML = `
      <div class="devkit-notice-card">
        <div class="devkit-notice-badge">✦ 一键版MCP_Gemini · 开源声明</div>
        <h2 class="devkit-notice-title" id="devkit-notice-heading">使用前须知</h2>
        <ul class="devkit-notice-list">
          <li><strong>免费开源 · 支持二次开发：</strong>本项目为开源项目，你可以自由使用或基于源码与 <code>desktop/themes/</code> 主题目录进行二次开发。</li>
          <li class="devkit-notice-warn">防倒卖提示：本项目完全免费开源，如果是别人向你出售的，请立即申请退款。</li>
          <li><strong>本地数据安全：</strong>你的项目数据、运行日志保留以及密钥地址均仅保存在本地，不会上传至任何第三方服务器。</li>
        </ul>
        <div class="devkit-notice-source">
          <div class="devkit-notice-source-label">项目源地址：</div>
          <div>${sourceHtml}</div>
        </div>
        <p class="devkit-notice-credit">本项目由 Gemini 开发，本人只做审阅。</p>
        <div class="devkit-notice-actions">
          ${hasValidUrl ? '<button type="button" class="devkit-notice-btn devkit-notice-btn-secondary" id="devkit-notice-copy">复制源地址</button>' : ""}
          <button type="button" class="devkit-notice-btn devkit-notice-btn-primary" id="devkit-notice-ok">我已知晓，进入工作台</button>
        </div>
      </div>
    `;

    document.body.appendChild(backdrop);

    const closeNotice = () => {
      backdrop.remove();
      window.dispatchEvent(new CustomEvent("devkit:notice-accepted"));
    };
    const okBtn = document.getElementById("devkit-notice-ok");
    if (okBtn) okBtn.addEventListener("click", closeNotice);

    const copyBtn = document.getElementById("devkit-notice-copy");
    if (copyBtn && hasValidUrl) {
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(PROJECT_SOURCE_URL);
          copyBtn.textContent = "已复制";
          setTimeout(() => {
            copyBtn.textContent = "复制源地址";
          }, 1800);
        } catch (_err) {
          copyBtn.textContent = "请手动复制上方链接";
        }
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", showStartupNotice);
  } else {
    showStartupNotice();
  }
})();
