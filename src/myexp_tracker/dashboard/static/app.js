/* ═══════════════════════════════════
  MyExpTracker — Dashboard JS
═══════════════════════════════════ */

const state = {
  runs: [],
  runsByProject: new Map(),
  activeRunId: null,
  activeRunStatus: null,
  activeRunStartTime: null,
  series: {},       // { metricName: [{step, value, timestamp}, ...] }
  sweeps: [],
  sweepsByProject: new Map(),
  activeSweepId: null,
  activeSweepStatus: null,
  activeSweepStartTime: null,
  sweepSeriesByRun: {},
  sweepRuns: [],
  _durTicker: null,
  _activeFetchInFlight: false,
  _selectFetchInFlight: false,
  collapsedSections: new Set(['config']),
  projects: [],
  activeProjectId: null,
};

const RUNS_POLL_MS = 1500;
const ACTIVE_RUN_POLL_MS = 100;
const ACTIVE_SWEEP_POLL_MS = 1500;
const THEME_STORAGE_KEY = 'myexp_tracker.dashboard.theme';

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

function _requestByKind(kind, id) {
  return kind === 'sweep'
    ? fetch(`/api/sweeps/${id}`, { cache: 'no-store' })
    : fetch(`/api/runs/${id}`, { cache: 'no-store' });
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

function runColor(runId) {
  const numericId = Number.parseInt(runId, 10);
  if (Number.isFinite(numericId)) {
    return COLORS[Math.abs(numericId) % COLORS.length];
  }

  let h = 0;
  for (const c of String(runId)) h = (h * 31 + c.charCodeAt(0)) & 0xffff;
  return COLORS[h % COLORS.length];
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

function normalizeSeriesByRun(metricsByRun = {}) {
  const seriesByRun = {};
  for (const [runId, metricsByName] of Object.entries(metricsByRun)) {
    const series = {};
    for (const [metricName, metricData] of Object.entries(metricsByName || {})) {
      if (Array.isArray(metricData)) {
        series[metricName] = metricData.map(point => ({
          step: point.step,
          value: point.value,
          timestamp: point.timestamp ?? null,
        }));
        continue;
      }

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

      series[metricName] = points;
    }

    seriesByRun[runId] = series;
  }
  return seriesByRun;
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

function sweepMetricNames(seriesByRun = {}) {
  const names = new Set();
  for (const runSeries of Object.values(seriesByRun)) {
    for (const name of Object.keys(runSeries || {})) names.add(name);
  }
  return [...names];
}

function sweepHasMetrics(seriesByRun = {}) {
  return sweepMetricNames(seriesByRun).length > 0;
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

function sweepTraces(metricName, runs) {
  return runs.flatMap(run => {
    const runSeries = state.sweepSeriesByRun[String(run.id)] || {};
    const data = runSeries[metricName] || [];
    if (!data.length) return [];
    return [{
      x: data.map(p => p.step),
      y: data.map(p => p.value),
      name: `run_id ${run.id}`,
      type: 'scatter',
      mode: 'lines+markers',
      line:   { color: runColor(run.id), width: 2, shape: 'spline', smoothing: 0.7 },
      marker: { color: runColor(run.id), size: 3 },
    }];
  });
}

function mountChart(group, names) {
  const el = document.getElementById(`chart-${group}`);
  if (el) Plotly.newPlot(el, traces(names), buildLayout(), PCONFIG);
}

function updateChart(group, names) {
  const el = document.getElementById(`chart-${group}`);
  if (el) Plotly.react(el, traces(names), buildLayout(), PCONFIG);
}

function mountSweepChart(metricName, runs) {
  const el = document.getElementById(`chart-${metricName}`);
  if (el) Plotly.newPlot(el, sweepTraces(metricName, runs), buildLayout(), PCONFIG);
}

function updateSweepChart(metricName, runs) {
  const el = document.getElementById(`chart-${metricName}`);
  if (el) Plotly.react(el, sweepTraces(metricName, runs), buildLayout(), PCONFIG);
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

function renderSweepNoMetrics(status) {
  return `
    <div class="section">
      <div class="section-title">Charts</div>
      <div class="no-items">${status === 'RUNNING' ? '⌛ Waiting for sweep runs to log metrics…' : 'No run metrics available for this sweep yet.'}</div>
    </div>`;
}

function renderSweepChartsSection(seriesByRun) {
  const metricNames = sweepMetricNames(seriesByRun);
  if (!metricNames.length) return '';

  return `
    <div class="section" data-section="charts">
      <div class="section-title" onclick="toggleSection('charts')">
        <span class="collapse-btn" aria-label="Toggle charts">▼</span>
        Charts
      </div>
      <div class="section-content" ${state.collapsedSections.has('charts') ? 'style="display:none"' : ''}>
        <div class="charts-grid" id="charts-grid">
          ${metricNames.map(metricName => `
            <div class="chart-card">
              <div class="chart-title">${esc(metricName)}</div>
              <div class="chart-wrap" id="chart-${esc(metricName)}"></div>
            </div>`).join('')}
        </div>
      </div>
    </div>`;
}

function renderSweepRunsSection(runs) {
  if (!runs.length) {
    return `
      <div class="section" data-section="sweep-runs">
        <div class="section-title" onclick="toggleSection('sweep-runs')">
          <span class="collapse-btn" aria-label="Toggle runs">▼</span>
          Runs
        </div>
        <div class="section-content">
          <div class="no-items">No runs have been attached to this sweep yet.</div>
        </div>
      </div>`;
  }

  return `
    <div class="section" data-section="sweep-runs">
      <div class="section-title" onclick="toggleSection('sweep-runs')">
        <span class="collapse-btn" aria-label="Toggle runs">▼</span>
        Runs
      </div>
      <div class="section-content" ${state.collapsedSections.has('sweep-runs') ? 'style="display:none"' : ''}>
        <div class="sweep-runs-list">
          ${runs.map(run => `
            <div class="run-card${run.id === state.activeRunId ? ' active' : ''}" data-kind="run" data-id="${run.id}" onclick="selectRun(${run.id})">
              <div class="run-card-name" title="${esc(run.name)}">${esc(run.name)}</div>
              <div class="run-card-meta">
                ${badge(run.status)}
                <span class="run-card-steps">step&nbsp;${run.max_step}</span>
              </div>
              <div class="run-card-time">${fmtDate(run.start_time)} · ${fmtDur(run.start_time, run.end_time)}</div>
            </div>`).join('')}
        </div>
      </div>
    </div>`;
}

function renderSweepDetail(sweep) {
  const hasMetrics = sweepHasMetrics(state.sweepSeriesByRun);
  const runCount = state.sweepRuns.length;

  document.getElementById('main').innerHTML = `
    <div class="run-detail sweep-detail" id="sweep-detail">
      <div class="run-header">
        <div class="run-title-row">
          <h1 class="run-name">${esc(sweep.name)}</h1>
          <span id="sweep-badge">${badge(sweep.status)}</span>
          ${sweep.status === 'RUNNING' ? '<span class="live-badge" id="live-badge"><span class="live-dot"></span>Live</span>' : ''}
        </div>
        <div class="run-meta-row">
          <span>▶ ${fmtDate(sweep.created_at)}</span>
          <span>⚙ ${esc(sweep.method || 'grid')}</span>
          <span>${runCount} run${runCount === 1 ? '' : 's'}</span>
          <span class="run-id">sweep #${sweep.id}</span>
        </div>
      </div>

      <div id="sweep-metrics-section">
        ${hasMetrics ? renderSweepChartsSection(state.sweepSeriesByRun) : renderSweepNoMetrics(sweep.status)}
      </div>

      ${renderSweepRunsSection(state.sweepRuns)}

      ${renderConfigSectionFor('sweep', sweep.id, sweep.config)}
    </div>`;

  if (hasMetrics) {
    for (const metricName of sweepMetricNames(state.sweepSeriesByRun)) {
      mountSweepChart(metricName, state.sweepRuns);
    }
  }

  if (sweep.status === 'RUNNING') {
    _startDurTicker(sweep.created_at);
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
        <button class="copy-btn" onclick="copyConfig('run', ${runId}); event.stopPropagation();" title="Copy JSON">Copy</button>
      </div>
      <div class="section-content" ${state.collapsedSections.has('config') ? 'style="display:none"' : ''}>
        <pre class="config-json">${highlightJson(config)}</pre>
      </div>
    </div>`;
}

function renderConfigSectionFor(kind, id, config) {
  if (!config || !Object.keys(config).length) return '';
  return `
    <div class="section" data-section="config">
      <div class="section-title" onclick="toggleSection('config')">
        <span class="collapse-btn" aria-label="Toggle configuration">▼</span>
        Configuration
        <button class="copy-btn" onclick="copyConfig('${kind}', ${id}); event.stopPropagation();" title="Copy JSON">Copy</button>
      </div>
      <div class="section-content" ${state.collapsedSections.has('config') ? 'style="display:none"' : ''}>
        <pre class="config-json">${highlightJson(config)}</pre>
      </div>
    </div>`;
}

function copyConfig(kind, itemId) {
  const source = kind === 'sweep'
    ? state.sweeps.find(item => item.id === itemId)
    : state.runs.find(item => item.id === itemId);
  if (!source?.config) return;
  const text = JSON.stringify(source.config, null, 2);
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
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return await res.json();
}

async function fetchSweeps() {
  const res = await fetch('/api/sweeps', { cache: 'no-store' });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return await res.json();
}

function _rebuildRunsByProject() {
  const grouped = new Map();
  for (const run of state.runs) {
    if (!run.project_id) continue;
    if (!grouped.has(run.project_id)) grouped.set(run.project_id, []);
    grouped.get(run.project_id).push(run);
  }
  state.runsByProject = grouped;
}

function _rebuildSweepsByProject() {
  const grouped = new Map();
  for (const sweep of state.sweeps) {
    if (!sweep.project_id) continue;
    if (!grouped.has(sweep.project_id)) grouped.set(sweep.project_id, []);
    grouped.get(sweep.project_id).push(sweep);
  }
  state.sweepsByProject = grouped;
}

function getExperimentsForActiveProject() {
  if (!state.activeProjectId) return [];
  const runs = (state.runsByProject.get(state.activeProjectId) || []).map(run => ({ ...run, kind: 'run', sortTime: run.start_time }));
  const sweeps = (state.sweepsByProject.get(state.activeProjectId) || []).map(sweep => ({ ...sweep, kind: 'sweep', sortTime: sweep.created_at }));
  return [...runs, ...sweeps].sort((a, b) => new Date(b.sortTime || 0) - new Date(a.sortTime || 0));
}

function renderSidebarHeader() {
  const titleEl = document.getElementById('sidebar-title');
  const contextEl = document.getElementById('sidebar-context');
  if (!titleEl || !contextEl) return;

  if (!state.activeProjectId) {
    titleEl.textContent = 'Projects';
    contextEl.style.display = 'none';
    contextEl.innerHTML = '';
    return;
  }

  const project = state.projects.find(p => p.id === state.activeProjectId);
  titleEl.textContent = 'Experiments';
  contextEl.style.display = 'flex';
  contextEl.innerHTML = `
    <span class="sidebar-context-title" title="${esc(project?.name || 'Unknown project')}">${esc(project?.name || 'Unknown project')}</span>
    <button class="sidebar-context-back" type="button" onclick="showProjectsList()">Back</button>
  `;
}

// ─── Sidebar render ──────────────────────────────

function renderProjectsSidebar() {
  const el = document.getElementById('run-list');
  const projects = state.projects;
  if (!projects.length) {
    el.innerHTML = '<div class="placeholder-msg">No projects yet</div>';
    return;
  }

  const prevScroll = el.scrollTop;
  el.innerHTML = projects.map(project => {
    const projectRuns = state.runsByProject.get(project.id) || [];
    const projectSweeps = state.sweepsByProject.get(project.id) || [];
    const runningCount = projectRuns.filter(r => r.status === 'RUNNING').length;
    return `
      <div class="project-card" data-project-id="${project.id}" onclick="selectProject(${project.id})">
        <div class="project-card-name" title="${esc(project.name)}">${esc(project.name)}</div>
        <div class="project-card-meta">
          <span>${projectRuns.length + projectSweeps.length} experiment${projectRuns.length + projectSweeps.length === 1 ? '' : 's'}</span>
          <span>${projectSweeps.length} sweep${projectSweeps.length === 1 ? '' : 's'}</span>
          <span>${runningCount} running</span>
        </div>
      </div>`;
  }).join('');
  el.scrollTop = prevScroll;
}

function renderExperimentsSidebar() {
  const experiments = getExperimentsForActiveProject();
  const el = document.getElementById('run-list');
  if (!experiments.length) {
    el.innerHTML = '<div class="placeholder-msg">No experiments in this project</div>';
    return;
  }

  const prevScroll = el.scrollTop;
  el.innerHTML = experiments.map(item => `
    <div class="run-card ${item.kind === 'sweep' ? 'sweep-card' : ''}${item.kind === 'run' && item.id === state.activeRunId ? ' active' : ''}${item.kind === 'sweep' && item.id === state.activeSweepId ? ' active' : ''}"
         data-kind="${item.kind}" data-id="${item.id}"
         onclick="${item.kind === 'sweep' ? `selectSweep(${item.id})` : `selectRun(${item.id})`}">
      <div class="run-card-name" title="${esc(item.name)}">${esc(item.name)}</div>
      <div class="run-card-meta">
        ${badge(item.status)}
        <span class="run-card-steps">${item.kind === 'sweep' ? `${item.run_count || 0} run${(item.run_count || 0) === 1 ? '' : 's'}` : `step&nbsp;${item.max_step}`}</span>
      </div>
      <div class="run-card-time">${fmtDate(item.kind === 'sweep' ? item.created_at : item.start_time)} · ${item.kind === 'sweep' ? esc(item.method || 'grid') : fmtDur(item.start_time, item.end_time)}</div>
    </div>`).join('');
  el.scrollTop = prevScroll;
}

function renderSidebar() {
  renderSidebarHeader();
  if (state.activeProjectId) {
    renderExperimentsSidebar();
  } else {
    renderProjectsSidebar();
  }
}

function showProjectsList() {
  state.activeProjectId = null;
  state.activeRunId = null;
  state.activeSweepId = null;
  renderSidebar();
  _stopDurTicker();
  document.getElementById('main').innerHTML = '<div class="placeholder-msg">Select a project from the sidebar</div>';
}

function selectProject(projectId) {
  state.activeProjectId = projectId;
  renderSidebar();

  const visibleExperiments = getExperimentsForActiveProject();
  if (!visibleExperiments.length) {
    state.activeRunId = null;
    state.activeSweepId = null;
    _stopDurTicker();
    document.getElementById('main').innerHTML = '<div class="placeholder-msg">No experiments for this project</div>';
    return;
  }

  const selectedStillVisible = visibleExperiments.some(item => (item.kind === 'run' && item.id === state.activeRunId) || (item.kind === 'sweep' && item.id === state.activeSweepId));
  if (!selectedStillVisible) {
    if (visibleExperiments[0].kind === 'sweep') {
      selectSweep(visibleExperiments[0].id);
    } else {
      selectRun(visibleExperiments[0].id);
    }
  }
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

async function refreshActiveSweep() {
  if (state._activeFetchInFlight || state._selectFetchInFlight) return;
  if (!state.activeSweepId) return;
  if (state.activeSweepStatus && state.activeSweepStatus !== 'RUNNING') return;

  state._activeFetchInFlight = true;
  try {
    const sweepId = state.activeSweepId;
    const res = await fetch(`/api/sweeps/${sweepId}`, { cache: 'no-store' });
    if (!res.ok) {
      setConnState(false);
      return;
    }
    setConnState(true);

    const payload = await res.json();
    if (state.activeSweepId !== sweepId) return;

    state.activeSweepStatus = payload.sweep.status;
    state.activeSweepStartTime = payload.sweep.created_at;
    state.sweepRuns = payload.runs || [];
    state.sweepSeriesByRun = normalizeSeriesByRun(payload.metrics_by_run || {});

    const detail = document.getElementById('sweep-detail');
    if (detail) {
      renderSweepDetail(payload.sweep);
    }
  } catch (e) {
    console.error('Sweep state fetch failed:', e);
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
  state.activeSweepId     = null;
  state.activeRunStatus   = null;
  state.activeRunStartTime = null;
  state.activeSweepStatus  = null;
  state.activeSweepStartTime = null;
  state.series            = {};
  state.sweepRuns         = [];
  state.sweepSeriesByRun  = {};

  document.querySelectorAll('.run-card').forEach(el => {
    const kind = el.dataset.kind || 'run';
    const active = kind === 'run' && parseInt(el.dataset.id, 10) === runId;
    el.classList.toggle('active', active);
  });
  document.querySelectorAll('.sweep-card').forEach(el => el.classList.remove('active'));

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

async function selectSweep(sweepId) {
  if (state._selectFetchInFlight) return;
  state._selectFetchInFlight = true;
  _stopDurTicker();
  state.activeSweepId     = sweepId;
  state.activeRunId       = null;
  state.activeSweepStatus  = null;
  state.activeSweepStartTime = null;
  state.activeRunStatus   = null;
  state.activeRunStartTime = null;
  state.series            = {};
  state.sweepRuns         = [];
  state.sweepSeriesByRun  = {};

  document.querySelectorAll('.run-card, .sweep-card').forEach(el => {
    const kind = el.dataset.kind || 'run';
    const id = parseInt(el.dataset.id, 10);
    const active = kind === 'sweep' && id === sweepId;
    el.classList.toggle('active', active);
  });

  document.getElementById('main').innerHTML = '<div class="loading">Loading…</div>';

  try {
    const res = await fetch(`/api/sweeps/${sweepId}`, { cache: 'no-store' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const payload = await res.json();

    if (state.activeSweepId !== sweepId) return;

    state.sweepRuns = payload.runs || [];
    state.sweepSeriesByRun = normalizeSeriesByRun(payload.metrics_by_run || {});
    state.activeSweepStatus = payload.sweep.status;
    state.activeSweepStartTime = payload.sweep.created_at;

    renderSweepDetail(payload.sweep);
  } catch (e) {
    if (state.activeSweepId !== sweepId) return;
    document.getElementById('main').innerHTML = `<div class="error-msg">Failed to load sweep: ${esc(e.message)}</div>`;
  } finally {
    state._selectFetchInFlight = false;
  }
}

function _runsChanged(next) {
  if (next.length !== state.runs.length) return true;
  const cur = new Map(state.runs.map(r => [r.id, `${r.status}|${r.max_step}|${r.project_id}`]));
  return next.some(r => cur.get(r.id) !== `${r.status}|${r.max_step}|${r.project_id}`);
}

function _sweepsChanged(next) {
  if (next.length !== state.sweeps.length) return true;
  const cur = new Map(state.sweeps.map(s => [s.id, `${s.status}|${s.run_count || 0}|${s.latest_run_time || ''}|${s.project_id}`]));
  return next.some(s => cur.get(s.id) !== `${s.status}|${s.run_count || 0}|${s.latest_run_time || ''}|${s.project_id}`);
}

function _projectsChanged(next) {
  if (next.length !== state.projects.length) return true;
  const cur = new Map(state.projects.map(p => [p.id, `${p.name}|${p.description || ''}`]));
  return next.some(p => cur.get(p.id) !== `${p.name}|${p.description || ''}`);
}

// ─── Load run list ───────────────────────────────

async function loadRuns() {
  try {
    const runsReq = fetch('/api/runs', { cache: 'no-store' });
    const sweepsReq = fetchSweeps().catch((err) => {
      console.error('Failed to refresh sweeps:', err);
      return null;
    });
    const projectsReq = fetchProjects().catch((err) => {
      console.error('Failed to refresh projects:', err);
      return null;
    });

    const [res, sweeps, projects] = await Promise.all([runsReq, sweepsReq, projectsReq]);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);

    const runs = await res.json();
    let rerenderSidebar = false;

    if (projects) {
      projects.sort((a, b) => a.name.localeCompare(b.name));
      if (_projectsChanged(projects)) {
        state.projects = projects;
        rerenderSidebar = true;

        if (state.activeProjectId && !state.projects.some(p => p.id === state.activeProjectId)) {
          showProjectsList();
          rerenderSidebar = false;
        }
      }
    }

    const changed = _runsChanged(runs);
    if (changed) {
      state.runs = runs;
      _rebuildRunsByProject();
      rerenderSidebar = true;
    }

    if (sweeps) {
      sweeps.sort((a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0));
      if (_sweepsChanged(sweeps)) {
        state.sweeps = sweeps;
        _rebuildSweepsByProject();
        rerenderSidebar = true;
      }
    }

    if (rerenderSidebar) {
      renderSidebar();
    }

    const visibleExperiments = getExperimentsForActiveProject();

    // If currently in a project view and selected experiment disappeared, clear selection.
    if (state.activeProjectId && (
      (state.activeRunId && !visibleExperiments.some(item => item.kind === 'run' && item.id === state.activeRunId)) ||
      (state.activeSweepId && !visibleExperiments.some(item => item.kind === 'sweep' && item.id === state.activeSweepId))
    )) {
      state.activeRunId = null;
      state.activeSweepId = null;
      state.activeRunStatus = null;
      state.activeSweepStatus = null;
      _stopDurTicker();
      document.getElementById('main').innerHTML = '<div class="placeholder-msg">Select an experiment from the sidebar</div>';
    }

    // Auto-select most recent experiment on first load only when a project is selected.
    if (state.activeProjectId && !state.activeRunId && !state.activeSweepId && visibleExperiments.length) {
      if (visibleExperiments[0].kind === 'sweep') {
        selectSweep(visibleExperiments[0].id);
      } else {
        selectRun(visibleExperiments[0].id);
      }
    }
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
    state.projects.sort((a, b) => a.name.localeCompare(b.name));
  } catch (e) {
    console.error('Failed to load projects:', e);
  }

  renderSidebar();
  await loadRuns();

  const themeBtn = document.getElementById('btn-theme');
  themeBtn?.addEventListener('click', () => {
    const current = document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
    applyTheme(current === 'dark' ? 'light' : 'dark');
  });
  setInterval(loadRuns, RUNS_POLL_MS);
  setInterval(refreshActiveRun, ACTIVE_RUN_POLL_MS);
  setInterval(refreshActiveSweep, ACTIVE_SWEEP_POLL_MS);
});
