/* ═══════════════════════════════════
   ESP Experiments — Dashboard JS (MLHeart Pattern)
═══════════════════════════════════ */

const state = {
  runs: [],
  activeRunId: null,
  activeRunStatus: null,
  activeRunStartTime: null,
  series: {},       // { metricName: [{step, value, timestamp}, ...] }
  _durTicker: null,
  _activeFetchInFlight: false,
  _selectFetchInFlight: false,
  collapsedSections: new Set(['config']),
  projects: [],
  activeProjectId: null,
};

const RUNS_POLL_MS = 1500;
const ACTIVE_RUN_POLL_MS = 100;
const THEME_STORAGE_KEY = 'esp.dashboard.theme';

function cssVar(name, fallback) {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

function buildLayout() {
  const grid = cssVar('--border', '#1e2d3d');
  const axisText = cssVar('--tx-dim', '#475569');
  const fontText = cssVar('--tx-mid', '#94a3b8');
  const text = cssVar('--tx', '#f1f5f9');
  const hoverBg = document.documentElement.dataset.theme === 'light' ? '#ffffff' : '#111827';

  return {
    paper_bgcolor: 'transparent',
    plot_bgcolor:  'transparent',
    font: { color: fontText, family: 'Inter, system-ui, sans-serif', size: 11 },
    margin: { t: 8, b: 44, l: 54, r: 12, pad: 0 },
    xaxis: {
      gridcolor: grid,
      linecolor: grid,
      tickcolor: grid,
      tickfont:  { color: axisText, size: 10 },
      title: { text: 'Step', font: { color: axisText, size: 10 }, standoff: 6 },
      zeroline: false,
      showspikes: false,
    },
    yaxis: {
      gridcolor: grid,
      linecolor: grid,
      tickcolor: grid,
      tickfont:  { color: axisText, size: 10 },
      zeroline: false,
      showspikes: false,
    },
    legend: {
      bgcolor:     'transparent',
      font:        { color: fontText, size: 11 },
      orientation: 'h',
      y: -0.22, x: 0,
    },
    hovermode: 'x unified',
    hoverlabel: {
      bgcolor:    hoverBg,
      bordercolor:grid,
      font:       { color: text, family: '"JetBrains Mono", monospace', size: 11 },
      namelength: -1,
    },
  };
}

function syncThemeButton(theme) {
  const btn = document.getElementById('btn-theme');
  if (!btn) return;
  const icon = btn.querySelector('.theme-icon');
  const label = btn.querySelector('.theme-label');
  const nextTheme = theme === 'dark' ? 'light' : 'dark';
  if (icon) icon.textContent = nextTheme === 'light' ? '☀' : '🌙';
  if (label) label.textContent = nextTheme === 'light' ? 'Light' : 'Dark';
  btn.setAttribute('aria-label', `Switch to ${nextTheme} theme`);
  btn.setAttribute('title', `Switch to ${nextTheme} theme`);
}

function applyTheme(theme, { persist = true } = {}) {
  const safeTheme = theme === 'light' ? 'light' : 'dark';
  document.documentElement.dataset.theme = safeTheme;
  if (persist) localStorage.setItem(THEME_STORAGE_KEY, safeTheme);
  syncThemeButton(safeTheme);

  if (Object.keys(state.series).length > 0) {
    const groups = groupByBase(state.series);
    for (const [group, names] of Object.entries(groups)) updateChart(group, names);
  }
}

function initTheme() {
  const stored = localStorage.getItem(THEME_STORAGE_KEY);
  if (stored === 'dark' || stored === 'light') {
    applyTheme(stored, { persist: false });
    return;
  }

  const prefersLight = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches;
  applyTheme(prefersLight ? 'light' : 'dark', { persist: false });
}

function _pulse(el, cls = 'is-updating') {
  if (!el) return;
  el.classList.remove(cls);
  requestAnimationFrame(() => el.classList.add(cls));
}

// ─── Plotly theme ───────────────────────────────

const PCONFIG = { responsive: true, displayModeBar: false };

const COLORS = [
  '#22c55e', '#10b981', '#84cc16', '#14b8a6', '#0ea5e9', '#3b82f6', '#6366f1',
  '#a855f7', '#d946ef', '#ec4899', '#f97316', '#f59e0b', '#eab308', '#06b6d4',
  '#16a34a', '#65a30d', '#059669', '#0284c7'
];

function lineColor(name) {
  const pre = name.split('/')[0].toLowerCase();
  if (pre === 'train')                      return '#22c55e';
  if (pre === 'val' || pre === 'validation') return '#14b8a6';
  if (pre === 'test')                        return '#84cc16';
  let h = 0;
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) & 0xffff;
  return COLORS[3 + (h % (COLORS.length - 3))];
}

// ─── Helpers ────────────────────────────────────

function esc(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function fmtVal(v) {
  if (Math.abs(v) < 1e-3 || Math.abs(v) >= 1e5) return v.toExponential(3);
  return v.toFixed(4);
}

function fmtDate(iso) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('en-US', {
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
  });
}

function fmtDur(start, end) {
  if (!start) return '';
  const s = Math.floor((new Date(end || Date.now()) - new Date(start)) / 1000);
  if (s < 60)   return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m ${s % 60}s`;
  return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
}

function badge(status) {
  const lower = status.toLowerCase();
  return `<span class="badge badge-${esc(lower)}">${esc(lower)}</span>`;
}

function normalizeSeriesFromRunMetrics(metricsByName = {}) {
  const series = {};
  for (const [name, metricData] of Object.entries(metricsByName)) {
    const steps = metricData.steps || [];
    const values = metricData.values || [];
    const timestamps = metricData.timestamps || [];
    const points = [];

    for (let i = 0; i < steps.length; i += 1) {
      points.push({
        step: steps[i],
        value: values[i],
        timestamp: timestamps[i] ?? null,
      });
    }

    series[name] = points;
  }
  return series;
}

function maxStepFromSeries(series) {
  let max = 0;
  for (const data of Object.values(series)) {
    if (!data.length) continue;
    const lastStep = data[data.length - 1].step || 0;
    if (lastStep > max) max = lastStep;
  }
  return max;
}

function shouldShowCharts(series) {
  return maxStepFromSeries(series) > 0;
}

// group metric names by base label (after last /)
function groupByBase(series) {
  const g = {};
  for (const name of Object.keys(series)) {
    const parts = name.split('/');
    const base  = parts.length > 1 ? parts[parts.length - 1] : name;
    (g[base] = g[base] || []).push(name);
  }
  return g;
}

// ─── Live duration ticker ────────────────────────

function _startDurTicker(startIso) {
  _stopDurTicker();
  state._durTicker = setInterval(() => {
    const el = document.getElementById('dur-val');
    if (!el) { _stopDurTicker(); return; }
    el.textContent = fmtDur(startIso, null);
  }, 1000);
}

function _stopDurTicker() {
  if (state._durTicker) { clearInterval(state._durTicker); state._durTicker = null; }
}

// ─── Plotly helpers ─────────────────────────────

function seriesTrace(name) {
  const data = state.series[name] || [];
  return {
    x:    data.map(p => p.step),
    y:    data.map(p => p.value),
    name,
    type: 'scatter',
    mode: 'lines+markers',
    line:   { color: lineColor(name), width: 2, shape: 'spline', smoothing: 0.7 },
    marker: { color: lineColor(name), size: 3 },
  };
}

function traces(names) {
  return names.map(seriesTrace);
}

function mountChart(group, names) {
  const el = document.getElementById(`chart-${group}`);
  if (el) Plotly.newPlot(el, traces(names), buildLayout(), PCONFIG);
}

function updateChart(group, names) {
  const el = document.getElementById(`chart-${group}`);
  if (el) Plotly.react(el, traces(names), buildLayout(), PCONFIG);
}

// ─── Collapse/Expand helpers ──────────────────────

function toggleSection(sectionId) {
  if (state.collapsedSections.has(sectionId)) {
    state.collapsedSections.delete(sectionId);
  } else {
    state.collapsedSections.add(sectionId);
  }

  const section = document.querySelector(`[data-section="${sectionId}"]`);
  if (section) {
    const content = section.querySelector('.section-content');
    const btn = section.querySelector('.collapse-btn');
    const isCollapsed = state.collapsedSections.has(sectionId);

    if (content) content.style.display = isCollapsed ? 'none' : '';
    if (btn) btn.classList.toggle('collapsed', isCollapsed);
  }
}

// ─── Render helpers ─────────────────────────────

function renderStatCards() {
  return Object.entries(state.series).map(([name, data]) => {
    const last = data[data.length - 1];
    return `
      <div class="stat-card">
        <div class="stat-name" title="${esc(name)}">${esc(name)}</div>
        <div class="stat-val" style="color:${lineColor(name)}">${fmtVal(last.value)}</div>
        <div class="stat-step">step ${last.step}</div>
      </div>`;
  }).join('');
}

function renderChartsSection(groups, series) {
  const chartsSection = shouldShowCharts(series) ? `
    <div class="section" data-section="charts">
      <div class="section-title" onclick="toggleSection('charts')">
        <span class="collapse-btn" aria-label="Toggle charts">▼</span>
        Charts
      </div>
      <div class="section-content" ${state.collapsedSections.has('charts') ? 'style="display:none"' : ''}>
        <div class="charts-grid" id="charts-grid">
          ${Object.keys(groups).map(g => `
            <div class="chart-card">
              <div class="chart-title">${esc(g)}</div>
              <div class="chart-wrap" id="chart-${esc(g)}"></div>
            </div>`).join('')}
        </div>
      </div>
    </div>` : '';

  return `
    <div class="section" data-section="latest-values">
      <div class="section-title" onclick="toggleSection('latest-values')">
        <span class="collapse-btn" aria-label="Toggle latest values">▼</span>
        Latest Values
      </div>
      <div class="section-content" ${state.collapsedSections.has('latest-values') ? 'style="display:none"' : ''}>
        <div class="metric-stats" id="metric-stats">${renderStatCards()}</div>
      </div>
    </div>
    ${chartsSection}`;
}

function renderNoMetrics(status) {
  return `
    <div class="section">
      <div class="section-title">Metrics</div>
      <div class="no-items" id="no-metrics-ph">
        ${status === 'RUNNING' ? '⌛ Waiting for first metrics…' : 'No metrics logged for this run.'}
      </div>
    </div>`;
}

// ─── Main panel render ───────────────────────────

function renderDetail(run) {
  const groups     = groupByBase(state.series);
  const hasMetrics = Object.keys(state.series).length > 0;
  const dur        = fmtDur(run.start_time, run.end_time);

  document.getElementById('main').innerHTML = `
    <div class="run-detail" id="run-detail">
      <div class="run-header">
        <div class="run-title-row">
          <h1 class="run-name">${esc(run.name)}</h1>
          <span id="run-badge">${badge(run.status)}</span>
          ${run.status === 'RUNNING'
            ? '<span class="live-badge" id="live-badge"><span class="live-dot"></span>Live</span>'
            : ''}
        </div>
        <div class="run-meta-row">
          <span>▶ ${fmtDate(run.start_time)}</span>
          ${run.end_time ? `<span>■ ${fmtDate(run.end_time)}</span>` : ''}
          ${dur ? `<span>⏱ <span id="dur-val">${dur}</span></span>` : ''}
          <span class="run-id">run #${run.id}</span>
        </div>
      </div>

      <div id="metrics-section">
        ${hasMetrics ? renderChartsSection(groups, state.series) : renderNoMetrics(run.status)}
      </div>

      ${renderConfigSection(run.config)}
    </div>`;

  if (hasMetrics && shouldShowCharts(state.series)) {
    for (const [g, names] of Object.entries(groups)) mountChart(g, names);
  }

  if (run.status === 'RUNNING') {
    _startDurTicker(run.start_time);
  } else {
    _stopDurTicker();
  }
}

function highlightJson(obj) {
  const json = JSON.stringify(obj, null, 2);
  return json.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)/g, m => {
      if (/^"/.test(m)) return /:$/.test(m) ? `<span class="jk">${m}</span>` : `<span class="js">${m}</span>`;
      if (/true|false/.test(m)) return `<span class="jb">${m}</span>`;
      if (/null/.test(m)) return `<span class="jn">${m}</span>`;
      return `<span class="ji">${m}</span>`;
    });
}

function renderConfigSection(config) {
  if (!config || !Object.keys(config).length) return '';
  const runId = state.activeRunId;
  return `
    <div class="section" data-section="config">
      <div class="section-title" onclick="toggleSection('config')">
        <span class="collapse-btn" aria-label="Toggle configuration">▼</span>
        Configuration
        <button class="copy-btn" onclick="copyConfig(${runId}); event.stopPropagation();" title="Copy JSON">Copy</button>
      </div>
      <div class="section-content" ${state.collapsedSections.has('config') ? 'style="display:none"' : ''}>
        <pre class="config-json">${highlightJson(config)}</pre>
      </div>
    </div>`;
}

function copyConfig(runId) {
  const run = state.runs.find(r => r.id === runId);
  if (!run?.config) return;
  const text = JSON.stringify(run.config, null, 2);
  const done = () => {
    const btn = document.querySelector('.copy-btn');
    if (btn) { btn.textContent = 'Copied!'; setTimeout(() => { btn.textContent = 'Copy'; }, 1500); }
  };
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(() => _fallbackCopy(text, done));
  } else {
    _fallbackCopy(text, done);
  }
}

function _fallbackCopy(text, cb) {
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.style.cssText = 'position:fixed;opacity:0;top:0;left:0';
  document.body.appendChild(ta);
  ta.focus(); ta.select();
  try { document.execCommand('copy'); cb?.(); } catch {}
  document.body.removeChild(ta);
}

// ─── Project UI logic ─────────────────────────────

async function fetchProjects() {
  const res = await fetch('/api/projects', { cache: 'no-store' });
  if (!res.ok) return [];
  return await res.json();
}

function renderProjectDropdown() {
  const select = document.getElementById('project-select');
  if (!select) return;
  select.innerHTML = '';

  const allOption = document.createElement('option');
  allOption.value = '';
  allOption.textContent = 'All Projects';
  select.appendChild(allOption);

  for (const project of state.projects) {
    const opt = document.createElement('option');
    opt.value = String(project.id);
    opt.textContent = project.name;
    if (project.id === state.activeProjectId) opt.selected = true;
    select.appendChild(opt);
  }
}

function showProjectModal(show) {
  const modal = document.getElementById('project-modal');
  if (!modal) return;
  modal.style.display = show ? 'flex' : 'none';
  if (show) {
    const nameInput = document.getElementById('project-name');
    const descInput = document.getElementById('project-desc');
    const errorEl = document.getElementById('project-form-error');
    if (nameInput) nameInput.value = '';
    if (descInput) descInput.value = '';
    if (errorEl) errorEl.textContent = '';
  }
}

async function createProject(name, description) {
  const res = await fetch('/api/projects', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, description }),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    throw new Error(payload.error || 'Failed to create project');
  }
  return await res.json();
}

function filterRunsByProject(runs) {
  if (!state.activeProjectId) return runs;
  return runs.filter(run => run.project_id === state.activeProjectId);
}

// ─── Sidebar render ──────────────────────────────

function renderSidebar(runs) {
  runs = filterRunsByProject(runs);
  const el = document.getElementById('run-list');
  if (!runs.length) {
    el.innerHTML = '<div class="placeholder-msg">No experiments yet</div>';
    return;
  }
  const prevScroll = el.scrollTop;
  el.innerHTML = runs.map(r => `
    <div class="run-card${r.id === state.activeRunId ? ' active' : ''}"
         data-id="${r.id}" onclick="selectRun(${r.id})">
      <div class="run-card-name" title="${esc(r.name)}">${esc(r.name)}</div>
      <div class="run-card-meta">
        ${badge(r.status)}
        <span class="run-card-steps">step&nbsp;${r.max_step}</span>
      </div>
      <div class="run-card-time">${fmtDate(r.start_time)} · ${fmtDur(r.start_time, r.end_time)}</div>
    </div>`).join('');
  el.scrollTop = prevScroll;
}

// ─── Poll active run ──────────────────────────────

async function refreshActiveRun() {
  if (state._activeFetchInFlight || state._selectFetchInFlight) return;
  if (!state.activeRunId) return;
  if (state.activeRunStatus && state.activeRunStatus !== 'RUNNING') return;

  state._activeFetchInFlight = true;
  try {
    const runId = state.activeRunId;
    const res = await fetch(`/api/runs/${runId}`, { cache: 'no-store' });
    if (!res.ok) {
      setConnState(false);
      return;
    }
    setConnState(true);

    const run = await res.json();
    if (state.activeRunId !== runId) return;

    state.activeRunStatus = run.status;
    state.activeRunStartTime = run.start_time;
    const oldMetricCount = Object.keys(state.series).length;
    state.series = normalizeSeriesFromRunMetrics(run.metrics || {});
    const newMetricCount = Object.keys(state.series).length;

    const placeholder = document.getElementById('no-metrics-ph');
    if (oldMetricCount === 0 && newMetricCount > 0) {
      const section = document.getElementById('metrics-section');
      const groups  = groupByBase(state.series);
      section.innerHTML = renderChartsSection(groups, state.series);
      if (shouldShowCharts(state.series)) {
        for (const [g, names] of Object.entries(groups)) mountChart(g, names);
      }
    } else if (newMetricCount > 0 && !placeholder) {
      const groups = groupByBase(state.series);
      const grid   = document.getElementById('charts-grid');
      const shouldShowChartsNow = shouldShowCharts(state.series);

      if (!grid && shouldShowChartsNow) {
        // Charts didn't exist before but should exist now (e.g., went from 1 step to multiple steps)
        const section = document.getElementById('metrics-section');
        section.innerHTML = renderChartsSection(groups, state.series);
        for (const [g, names] of Object.entries(groups)) mountChart(g, names);
      } else if (grid && shouldShowChartsNow) {
        // Charts exist and should continue to exist
        for (const [g, names] of Object.entries(groups)) {
          if (!document.getElementById(`chart-${g}`)) {
            const card = document.createElement('div');
            card.className = 'chart-card entered';
            card.innerHTML = `<div class="chart-title">${esc(g)}</div><div class="chart-wrap" id="chart-${esc(g)}"></div>`;
            grid.appendChild(card);
            mountChart(g, names);
          } else {
            updateChart(g, names);
          }
        }
      }

      const statsEl = document.getElementById('metric-stats');
      if (statsEl) statsEl.innerHTML = renderStatCards();
    }

    const durEl = document.getElementById('dur-val');
    if (durEl) durEl.textContent = fmtDur(state.activeRunStartTime, run.end_time);

    const b = document.getElementById('run-badge');
    if (b) b.innerHTML = badge(run.status);

    const maxStep = maxStepFromSeries(state.series);
    const stepEl = document.querySelector(`.run-card[data-id="${run.id}"] .run-card-steps`);
    if (stepEl && maxStep >= 0) stepEl.textContent = `step ${maxStep}`;

    if (run.status === 'RUNNING') {
      _startDurTicker(state.activeRunStartTime);
    } else {
      _stopDurTicker();
    }
  } catch (e) {
    console.error('State fetch failed:', e);
    setConnState(false);
  } finally {
    state._activeFetchInFlight = false;
  }
}

// ─── Select a run ────────────────────────────────

async function selectRun(runId) {
  if (state._selectFetchInFlight) return;
  state._selectFetchInFlight = true;
  _stopDurTicker();
  state.activeRunId       = runId;
  state.activeRunStatus   = null;
  state.activeRunStartTime = null;
  state.series            = {};

  document.querySelectorAll('.run-card').forEach(el =>
    el.classList.toggle('active', parseInt(el.dataset.id) === runId));

  document.getElementById('main').innerHTML = '<div class="loading">Loading…</div>';

  try {
    const res = await fetch(`/api/runs/${runId}`, { cache: 'no-store' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const run = await res.json();

    if (state.activeRunId !== runId) return;  // user switched while fetching

    state.series = normalizeSeriesFromRunMetrics(run.metrics || {});
    state.activeRunStatus = run.status;
    state.activeRunStartTime = run.start_time;

    renderDetail(run);
  } catch (e) {
    if (state.activeRunId !== runId) return;
    document.getElementById('main').innerHTML = `<div class="error-msg">Failed to load run: ${esc(e.message)}</div>`;
  } finally {
    state._selectFetchInFlight = false;
  }
}

function _runsChanged(next) {
  if (next.length !== state.runs.length) return true;
  const cur = new Map(state.runs.map(r => [r.id, r.status + r.max_step]));
  return next.some(r => cur.get(r.id) !== r.status + r.max_step);
}

// ─── Load run list ───────────────────────────────

async function loadRuns() {
  try {
    const res  = await fetch('/api/runs', { cache: 'no-store' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const runs = await res.json();
    const changed = _runsChanged(runs);
    if (changed) {
      state.runs = runs;
      renderSidebar(runs);
    }

    const visibleRuns = filterRunsByProject(state.runs);

    // If selected run is not visible in the active project, clear selection
    if (state.activeRunId && !visibleRuns.some(r => r.id === state.activeRunId)) {
      state.activeRunId = null;
      document.getElementById('main').innerHTML = '<div class="placeholder-msg">Select an experiment run from the sidebar</div>';
    }

    // Auto-select most recent visible run on first load
    if (!state.activeRunId && visibleRuns.length) selectRun(visibleRuns[0].id);
    setConnState(true);
  } catch {
    document.getElementById('run-list').innerHTML = '<div class="placeholder-msg">Connection error</div>';
    setConnState(false);
  }
}

function setConnState(ok) {
  const dot   = document.getElementById('conn-dot');
  const label = document.getElementById('conn-label');
  if (!dot || !label) return;
  dot.className   = `conn-dot ${ok ? 'ok' : 'error'}`;
  label.textContent = ok ? 'Connected' : 'Disconnected';
}

// ─── Boot ────────────────────────────────────────

document.addEventListener('DOMContentLoaded', async () => {
  initTheme();

  try {
    state.projects = await fetchProjects();
    renderProjectDropdown();
  } catch (e) {
    console.error('Failed to load projects:', e);
  }

  await loadRuns();

  const themeBtn = document.getElementById('btn-theme');
  themeBtn?.addEventListener('click', () => {
    const current = document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
    applyTheme(current === 'dark' ? 'light' : 'dark');
  });

  const projectSelect = document.getElementById('project-select');
  projectSelect?.addEventListener('change', async (e) => {
    const value = e.target.value;
    state.activeProjectId = value ? parseInt(value, 10) : null;
    renderSidebar(state.runs);

    const visibleRuns = filterRunsByProject(state.runs);
    if (!visibleRuns.some(r => r.id === state.activeRunId)) {
      if (visibleRuns.length) {
        selectRun(visibleRuns[0].id);
      } else {
        state.activeRunId = null;
        document.getElementById('main').innerHTML = '<div class="placeholder-msg">No runs for this project</div>';
      }
    }
  });

  const createBtn = document.getElementById('btn-new-project');
  createBtn?.addEventListener('click', () => showProjectModal(true));

  const modalClose = document.getElementById('close-project-modal');
  modalClose?.addEventListener('click', () => showProjectModal(false));

  const projectForm = document.getElementById('project-form');
  projectForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const nameEl = document.getElementById('project-name');
    const descEl = document.getElementById('project-desc');
    const errorEl = document.getElementById('project-form-error');
    const name = nameEl?.value?.trim() || '';
    const description = descEl?.value?.trim() || '';

    if (!name) {
      if (errorEl) errorEl.textContent = 'Project name is required';
      return;
    }

    try {
      const project = await createProject(name, description);
      state.projects.push(project);
      state.projects.sort((a, b) => a.name.localeCompare(b.name));
      state.activeProjectId = project.id;
      renderProjectDropdown();
      showProjectModal(false);
      renderSidebar(state.runs);

      const visibleRuns = filterRunsByProject(state.runs);
      if (!visibleRuns.length) {
        state.activeRunId = null;
        document.getElementById('main').innerHTML = '<div class="placeholder-msg">No runs for this project</div>';
      }
    } catch (err) {
      if (errorEl) errorEl.textContent = err.message;
    }
  });

  const projectModal = document.getElementById('project-modal');
  projectModal?.addEventListener('click', (e) => {
    if (e.target === projectModal) showProjectModal(false);
  });

  document.getElementById('btn-refresh').addEventListener('click', () => {
    loadRuns();
    refreshActiveRun();
  });
  setInterval(loadRuns, RUNS_POLL_MS);
  setInterval(refreshActiveRun, ACTIVE_RUN_POLL_MS);
});
