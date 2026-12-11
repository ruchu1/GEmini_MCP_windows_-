(function () {
  const params = new URLSearchParams(window.location.search);
  const API_BASE = params.get('api') || 'http://127.0.0.1:8765';

  const state = {
    activeTab: 'dashboard',
    themes: [],
    activeThemeId: 'celestia-daylight',
    urlMasked: true,
    status: null,
    config: null,
    logs: [],
    appLogs: [],
    geminiLogs: [],
    accessedFolders: [],
    logSettings: null,
    pathModalTarget: 'repo',
    summary: { total_calls: 0, avg_ms: 0, blocked: 0 }
  };

  function escHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function showToast(msg, tone = 'info') {
    const box = document.getElementById('toastContainer');
    const el = document.createElement('div');
    const styles = {
      info: 'background: var(--text-primary); color: var(--bg-surface);',
      success: 'background: var(--ok); color: #fff;',
      warn: 'background: var(--warn); color: #fff;',
      danger: 'background: var(--danger); color: #fff;'
    };
    el.className = 'pointer-events-auto px-4 py-2.5 rounded-full text-xs font-medium shadow-lg panel-fade';
    el.setAttribute('style', styles[tone] || styles.info);
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      setTimeout(() => el.remove(), 200);
    }, 2400);
  }

  function formatUptime(sec) {
    const h = String(Math.floor(sec / 3600)).padStart(2, '0');
    const m = String(Math.floor((sec % 3600) / 60)).padStart(2, '0');
    const s = String(sec % 60).padStart(2, '0');
    return `${h}:${m}:${s}`;
  }

  function renderSwitch(btn, checked) {
    btn.setAttribute('aria-checked', String(checked));
    btn.style.background = checked ? 'var(--ok)' : 'var(--border-strong)';
    btn.innerHTML = `<span class="pointer-events-none inline-block h-5 w-5 rounded-full bg-white shadow transform transition-transform ${checked ? 'translate-x-5' : 'translate-x-0'}"></span>`;
  }

  async function apiGet(path) {
    const res = await fetch(`${API_BASE}${path}`);
    return await res.json();
  }

  async function apiPost(path, body = {}) {
    const res = await fetch(`${API_BASE}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    return await res.json();
  }

  async function loadThemesRegistry() {
    try {
      const reg = await (await fetch('/themes/registry.json')).json();
      const loaded = [];
      for (const id of reg.themes || []) {
        try {
          const meta = await (await fetch(`/themes/${id}/theme.json`)).json();
          loaded.push(meta);
        } catch (e) {}
      }
      state.themes = loaded;
      renderThemes();
    } catch (e) {}
  }

  function applyTheme(themeId, persist = false) {
    state.activeThemeId = themeId;
    const link = document.getElementById('activeThemeCss');
    link.setAttribute('href', `/themes/${themeId}/tokens.css`);
    renderThemes();
    if (persist) {
      apiPost('/_desktop/api/config', { theme_dir: `themes/${themeId}` }).catch(() => {});
    }
  }

  function renderThemes() {
    const pills = document.getElementById('headerThemePills');
    pills.innerHTML = '';
    state.themes.forEach(t => {
      const btn = document.createElement('button');
      btn.type = 'button';
      const active = t.id === state.activeThemeId;
      btn.className = 'px-2.5 py-1 rounded-full text-[11px] font-medium';
      btn.textContent = t.shortName || t.name;
      btn.style.background = active ? 'var(--bg-surface)' : 'transparent';
      btn.style.color = active ? 'var(--text-primary)' : 'var(--text-muted)';
      btn.addEventListener('click', () => {
        applyTheme(t.id, true);
        showToast(`已切换皮肤：${t.name}`, 'success');
      });
      pills.appendChild(btn);
    });

    const grid = document.getElementById('themeCardsGrid');
    grid.innerHTML = '';
    state.themes.forEach(t => {
      const active = t.id === state.activeThemeId;
      const card = document.createElement('button');
      card.type = 'button';
      card.className = 'card-panel p-4 text-left space-y-3';
      card.style.borderColor = active ? 'var(--gold)' : 'var(--border-subtle)';
      const dots = (t.swatches || []).map(c => `<span class="w-5 h-5 rounded-full border border-black/10" style="background:${c};"></span>`).join('');
      card.innerHTML = `
        <div class="flex items-center justify-between gap-2">
          <span class="font-display text-sm font-semibold">${t.name}</span>
          <span class="text-[11px] font-medium" style="color:${active ? 'var(--gold)' : 'var(--text-muted)'};">${active ? '✦ 使用中' : '应用'}</span>
        </div>
        <div class="flex items-center gap-1.5">${dots}</div>
        <p class="text-xs leading-relaxed" style="color:var(--text-secondary);">${t.desc || ''}</p>
        <div class="text-[10px] font-mono-code" style="color:var(--text-muted);">themes/${t.id}/</div>
      `;
      card.addEventListener('click', () => {
        applyTheme(t.id, true);
        showToast(`已切换皮肤：${t.name}`, 'success');
      });
      grid.appendChild(card);
    });
  }

  function badgeForLog(type) {
    const map = {
      read: ['读取', 'var(--accent-soft)', 'var(--accent)'],
      write: ['修改', 'var(--gold-soft)', 'var(--gold)'],
      blocked: ['拦截', 'var(--danger-soft)', 'var(--danger)'],
      system: ['系统', 'var(--bg-inset)', 'var(--text-secondary)']
    };
    const [label, bg, fg] = map[type] || map.system;
    return `<span class="inline-flex px-2 py-0.5 rounded-full text-[10px] font-medium" style="background:${bg};color:${fg};">${label}</span>`;
  }

  function renderAll() {
    document.querySelectorAll('.nav-item').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.nav === state.activeTab);
    });
    ['dashboard', 'logs', 'security', 'themes', 'guide'].forEach(tab => {
      document.getElementById(`view-${tab}`).classList.toggle('hidden', tab !== state.activeTab);
    });

    const st = state.status;
    if (st && st.ok) {
      document.getElementById('titleStatusText').textContent = '本机引擎在线 · 等待 Gemini 调用';
      document.getElementById('titleUptime').textContent = formatUptime(st.uptime_sec || 0);
      document.getElementById('heroUptime').textContent = formatUptime(st.uptime_sec || 0);
      document.getElementById('sidebarEngineState').textContent = '在线';
      document.getElementById('sidebarPort').textContent = `${st.host}:${st.port}`;
      document.getElementById('sidebarSandbox').textContent = st.sandbox_lock ? '已锁定' : '未锁定';
      document.getElementById('readonlyHeaderBadge').classList.toggle('hidden', !st.readonly_mode);
      document.getElementById('readonlyHeaderBadge').classList.toggle('inline-flex', !!st.readonly_mode);

      const repoPath = st.repo_dir || '';
      const parts = repoPath.split(/[\\/]/).filter(Boolean);
      document.getElementById('activeRepoName').textContent = parts[parts.length - 1] || '未绑定目录';
      document.getElementById('activeRepoPath').textContent = repoPath || '点击“更换目录”选择项目';

      const displayUrl = state.urlMasked
        ? `http://${st.host}:${st.port}/${st.secret_path_masked}/mcp`
        : st.local_mcp_url;
      document.getElementById('mcpUrlDisplay').textContent = displayUrl;

      const secParts = ['高熵密钥路径'];
      if (st.sandbox_lock) secParts.push('目录结界');
      if (st.readonly_mode) secParts.push('只读保护');
      if (st.bearer_required) secParts.push('Bearer 令牌');
      document.getElementById('securitySummaryText').textContent = secParts.join(' + ') + '已启用';

      const qBtn = document.getElementById('modeQuickBtn');
      const dBtn = document.getElementById('modeDevTunnelBtn');
      qBtn.style.background = st.tunnel_mode === 'quick' ? 'var(--bg-surface)' : 'transparent';
      dBtn.style.background = st.tunnel_mode === 'devtunnel' ? 'var(--bg-surface)' : 'transparent';

      renderSwitch(document.getElementById('toggleSandboxBtn'), !!st.sandbox_lock);
      renderSwitch(document.getElementById('toggleReadonlyBtn'), !!st.readonly_mode);
      renderSwitch(document.getElementById('toggleBearerBtn'), !!st.bearer_required);
    } else {
      document.getElementById('titleStatusText').textContent = '未连接到本机引擎（127.0.0.1:8765）';
      document.getElementById('sidebarEngineState').textContent = '离线';
    }

    const cfg = state.config;
    if (cfg) {
      document.getElementById('configJsonPreview').textContent = JSON.stringify(cfg, null, 2);
      const list = document.getElementById('recentReposList');
      list.innerHTML = '';
      (cfg.recent_repos || []).forEach(r => {
        const active = st && st.repo_dir && r.toLowerCase() === st.repo_dir.toLowerCase();
        const name = r.split(/[\\/]/).filter(Boolean).pop() || r;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'w-full text-left px-3 py-2 rounded-xl text-xs flex items-center justify-between gap-2';
        btn.style.background = active ? 'var(--cream-active)' : 'var(--bg-surface-soft)';
        btn.style.border = `1px solid ${active ? 'var(--border-strong)' : 'var(--border-sky)'}`;
        btn.innerHTML = `<span class="truncate font-medium">${name}</span><span class="text-[10px]" style="color:${active ? 'var(--gold)' : 'var(--text-muted)'};">${active ? '✦ 当前' : '切换'}</span>`;
        btn.addEventListener('click', () => updateRepoDir(r));
        list.appendChild(btn);
      });
    }

    document.getElementById('navLogCount').textContent = String(state.logs.length);
    document.getElementById('kpiTotalCalls').textContent = String(state.summary.total_calls || 0);
    document.getElementById('kpiAvgMs').textContent = `${state.summary.avg_ms || 0} ms`;
    document.getElementById('kpiBlocked').textContent = String(state.summary.blocked || 0);

    const dash = document.getElementById('dashboardRecentLogs');
    dash.innerHTML = '';
    const latest = state.logs.slice(0, 4);
    if (!latest.length) {
      dash.innerHTML = '<div class="text-xs py-4 text-center" style="color:var(--text-muted);">暂无星轨日志</div>';
    } else {
      latest.forEach(item => {
        const row = document.createElement('div');
        row.className = 'inset-box px-3.5 py-2.5 flex items-center justify-between gap-3 text-xs';
        row.innerHTML = `<div class="flex items-center gap-2.5 min-w-0"><span class="font-mono-code tabular-nums text-[11px]" style="color:var(--text-muted);">${escHtml(item.time)}</span>${badgeForLog(item.type)}<span class="truncate">${escHtml(item.action)}</span></div><span class="font-mono-code tabular-nums text-[11px]" style="color:var(--text-muted);">${item.ms} ms</span>`;
        dash.appendChild(row);
      });
    }

    // Log storage & retention settings
    const ls = state.logSettings;
    const logDirEl = document.getElementById('logDirDisplay');
    const retSel = document.getElementById('logRetentionSelect');
    if (ls && logDirEl) {
      logDirEl.textContent = ls.log_dir || ls.default_log_dir || '-';
    }
    if (ls && retSel && document.activeElement !== retSel) {
      retSel.value = String(ls.retention_days != null ? ls.retention_days : 30);
    }

    // Block 1: Gemini folder access logs
    const geminiCountEl = document.getElementById('geminiLogCount');
    if (geminiCountEl) geminiCountEl.textContent = String(state.geminiLogs.length);
    const foldersBar = document.getElementById('accessedFoldersBar');
    if (foldersBar) {
      foldersBar.innerHTML = '';
      if (!state.accessedFolders.length) {
        foldersBar.innerHTML = '<span style="color:var(--text-muted);">本次尚未访问文件夹</span>';
      } else {
        state.accessedFolders.forEach(folder => {
          const pill = document.createElement('span');
          pill.className = 'px-2 py-0.5 rounded-full font-mono-code truncate max-w-[260px]';
          pill.style.background = 'var(--bg-inset)';
          pill.style.color = 'var(--text-secondary)';
          pill.title = folder;
          pill.textContent = folder;
          foldersBar.appendChild(pill);
        });
      }
    }

    const geminiBody = document.getElementById('geminiLogsBody');
    if (geminiBody) {
      geminiBody.innerHTML = '';
      if (!state.geminiLogs.length) {
        geminiBody.innerHTML = '<tr><td colspan="5" class="py-6 text-center" style="color:var(--text-muted);">暂无 Gemini 文件夹访问记录</td></tr>';
      } else {
        state.geminiLogs.forEach(item => {
          const tr = document.createElement('tr');
          tr.style.borderBottom = '1px solid var(--border-subtle)';
          tr.innerHTML = `<td class="py-2.5 px-4 font-mono-code tabular-nums whitespace-nowrap" style="color:var(--text-muted);">${escHtml(item.time)}</td><td class="py-2.5 px-4 whitespace-nowrap">${badgeForLog(item.type)}</td><td class="py-2.5 px-4 font-mono-code max-w-[220px] truncate" title="${escHtml(item.repo || '')}" style="color:var(--text-secondary);">${escHtml(item.repo || '-')}</td><td class="py-2.5 px-4 font-mono-code">${escHtml(item.action)}</td><td class="py-2.5 px-4 font-mono-code tabular-nums text-right whitespace-nowrap" style="color:var(--text-muted);">${item.ms} ms</td>`;
          geminiBody.appendChild(tr);
        });
      }
    }

    // Block 2: App operation logs
    const appCountEl = document.getElementById('appLogCount');
    if (appCountEl) appCountEl.textContent = String(state.appLogs.length);
    const appBody = document.getElementById('appLogsBody');
    if (appBody) {
      appBody.innerHTML = '';
      if (!state.appLogs.length) {
        appBody.innerHTML = '<tr><td colspan="3" class="py-6 text-center" style="color:var(--text-muted);">暂无应用操作日志</td></tr>';
      } else {
        state.appLogs.forEach(item => {
          const tr = document.createElement('tr');
          tr.style.borderBottom = '1px solid var(--border-subtle)';
          const statusHtml = item.status === 'blocked'
            ? '<span class="font-medium" style="color:var(--danger);">已拒绝</span>'
            : '<span class="font-medium" style="color:var(--ok);">完成</span>';
          tr.innerHTML = `<td class="py-2.5 px-4 font-mono-code tabular-nums whitespace-nowrap" style="color:var(--text-muted);">${escHtml(item.time)}</td><td class="py-2.5 px-4 font-mono-code">${escHtml(item.action)}</td><td class="py-2.5 px-4 text-right whitespace-nowrap">${statusHtml}</td>`;
          appBody.appendChild(tr);
        });
      }
    }

    if (window.lucide) lucide.createIcons();
  }

  async function syncFromBackend() {
    try {
      const [st, lg, cf] = await Promise.all([
        apiGet('/_desktop/api/status'),
        apiGet('/_desktop/api/logs'),
        apiGet('/_desktop/api/config')
      ]);
      state.status = st;
      state.logs = lg.events || [];
      state.appLogs = lg.app_events || state.logs.filter(x => x.category === 'app' || x.type === 'system');
      state.geminiLogs = lg.gemini_events || state.logs.filter(x => x.category === 'gemini' || x.type !== 'system');
      state.accessedFolders = lg.accessed_folders || [];
      state.logSettings = lg.log_settings || state.logSettings;
      state.summary = lg.summary || state.summary;
      state.config = cf.config || null;
      if (st.theme_dir) {
        const tid = st.theme_dir.replace(/^themes\//, '').replace(/\/$/, '');
        if (tid && tid !== state.activeThemeId) applyTheme(tid, false);
      }
      renderAll();
    } catch (e) {
      state.status = null;
      renderAll();
    }
  }

  async function updateRepoDir(pathStr) {
    const res = await apiPost('/_desktop/api/config', { repo_dir: pathStr });
    if (res.ok) {
      showToast('已切换工作目录', 'success');
      await syncFromBackend();
    } else {
      showToast(res.error || '目录无效', 'danger');
    }
  }

  async function updateLogSettings(patch) {
    const res = await apiPost('/_desktop/api/config', { logging: patch });
    if (res.ok) {
      const pruned = Number(res.pruned_files || 0);
      showToast(pruned > 0 ? `已保存日志设置，并自动清理 ${pruned} 个过期日志文件` : '已保存日志设置', 'success');
      await syncFromBackend();
    } else {
      showToast(res.error || '日志设置保存失败', 'danger');
    }
  }

  async function pickFolderNative(target = 'repo') {
    state.pathModalTarget = target;
    if (window.__TAURI__ && window.__TAURI__.dialog) {
      const selected = await window.__TAURI__.dialog.open({ directory: true, multiple: false });
      if (selected) {
        if (target === 'log_dir') await updateLogSettings({ log_dir: selected });
        else await updateRepoDir(selected);
      }
      return;
    }
    try {
      const r = await (await fetch('/_launcher/pick-folder', { method: 'POST' })).json();
      if (r.ok && r.path) {
        if (target === 'log_dir') await updateLogSettings({ log_dir: r.path });
        else await updateRepoDir(r.path);
        return;
      }
    } catch (e) {}
    const titleEl = document.getElementById('pathModalTitle');
    const inputEl = document.getElementById('manualPathInput');
    if (titleEl) {
      titleEl.textContent = target === 'log_dir' ? '输入日志存放目录绝对路径' : '输入本地项目目录绝对路径';
    }
    if (inputEl) {
      inputEl.value = target === 'log_dir' ? ((state.logSettings && state.logSettings.log_dir) || '') : '';
      inputEl.placeholder = target === 'log_dir' ? '例如：D:\\DevKitLogs' : '例如：C:\\Projects\\my-repo';
    }
    document.getElementById('pathModal').classList.remove('hidden');
  }

  // Event Bindings
  document.querySelectorAll('.nav-item').forEach(btn => {
    btn.addEventListener('click', () => {
      state.activeTab = btn.dataset.nav;
      renderAll();
    });
  });

  document.getElementById('refreshBtn').addEventListener('click', () => syncFromBackend());
  document.getElementById('pickFolderBtn').addEventListener('click', () => pickFolderNative('repo'));
  const pickLogDirBtn = document.getElementById('pickLogDirBtn');
  if (pickLogDirBtn) pickLogDirBtn.addEventListener('click', () => pickFolderNative('log_dir'));
  const resetLogDirBtn = document.getElementById('resetLogDirBtn');
  if (resetLogDirBtn) resetLogDirBtn.addEventListener('click', () => updateLogSettings({ log_dir: '' }));
  const logRetSel = document.getElementById('logRetentionSelect');
  if (logRetSel) {
    logRetSel.addEventListener('change', () => {
      updateLogSettings({ retention_days: Number(logRetSel.value) });
    });
  }
  document.getElementById('cancelPathModalBtn').addEventListener('click', () => document.getElementById('pathModal').classList.add('hidden'));
  document.getElementById('confirmPathModalBtn').addEventListener('click', async () => {
    const val = document.getElementById('manualPathInput').value.trim();
    document.getElementById('pathModal').classList.add('hidden');
    if (val) {
      if (state.pathModalTarget === 'log_dir') await updateLogSettings({ log_dir: val });
      else await updateRepoDir(val);
    }
  });

  document.getElementById('toggleUrlMaskBtn').addEventListener('click', () => {
    state.urlMasked = !state.urlMasked;
    renderAll();
  });

  document.getElementById('copyUrlBtn').addEventListener('click', async () => {
    if (!state.status || !state.status.local_mcp_url) return showToast('未连接本机引擎', 'warn');
    await navigator.clipboard.writeText(state.status.local_mcp_url);
    showToast('已复制本机 MCP 地址', 'success');
  });

  document.getElementById('rotateSecretBtn').addEventListener('click', async () => {
    const r = await apiPost('/_desktop/api/rotate-secret');
    if (r.ok) {
      showToast('已轮换高熵密钥路径', 'success');
      await syncFromBackend();
    }
  });

  document.getElementById('modeQuickBtn').addEventListener('click', async () => {
    await apiPost('/_desktop/api/config', { tunnel_mode: 'quick' });
    await syncFromBackend();
  });
  document.getElementById('modeDevTunnelBtn').addEventListener('click', async () => {
    await apiPost('/_desktop/api/config', { tunnel_mode: 'devtunnel' });
    await syncFromBackend();
  });

  document.getElementById('jumpToLogsBtn').addEventListener('click', () => {
    state.activeTab = 'logs';
    renderAll();
  });

  document.getElementById('clearLogsBtn').addEventListener('click', async () => {
    await apiPost('/_desktop/api/logs/clear');
    await syncFromBackend();
    showToast('已清空星轨日志', 'info');
  });

  document.getElementById('toggleSandboxBtn').addEventListener('click', async () => {
    if (!state.status) return;
    await apiPost('/_desktop/api/config', { security: { sandbox_lock_to_repo: !state.status.sandbox_lock } });
    await syncFromBackend();
  });

  document.getElementById('toggleReadonlyBtn').addEventListener('click', async () => {
    if (!state.status) return;
    await apiPost('/_desktop/api/config', { security: { readonly_mode: !state.status.readonly_mode } });
    await syncFromBackend();
  });

  document.getElementById('toggleBearerBtn').addEventListener('click', async () => {
    if (!state.status) return;
    await apiPost('/_desktop/api/config', { security: { require_bearer_token: !state.status.bearer_required } });
    await syncFromBackend();
  });

  loadThemesRegistry().then(syncFromBackend);
  setInterval(syncFromBackend, 3000);
})();
