/* ═══════════════════════════════════
   ESP Experiments — Dashboard JS
═══════════════════════════════════ */

const state = {
  runs: [],
  activeRunId: null,
  activeRunStatus: null,
  metrics: {},   // { metricName: { steps: [], values: [] } }
  eventSource: null,
};

// ─── Plotly theme ───────────────────────────────

const LAYOUT = {
  paper_bgcolor: 'transparent',
  plot_bgcolor:  'transparent',
  font: { color: '#94a3b8', family: 'Inter, system-ui, sans-serif', size: 11 },
  margin: { t: 8, b: 44, l: 54, r: 12, pad: 0 },
  xaxis: {
    gridcolor: '#1e2d3d',
    linecolor: '#1e2d3d',
    tickcolor: '#1e2d3d',
    tickfont:  { color: '#475569', size: 10 },
    title: { text: 'Step', font: { color: '#475569', size: 10 }, standoff: 6 },
    zeroline: false,
    showspikes: false,
  },
  yaxis: {
    gridcolor: '#1e2d3d',
    linecolor: '#1e2d3d',
    tickcolor: '#1e2d3d',
    tickfont:  { color: '#475569', size: 10 },
    zeroline: false,
    showspikes: false,
  },
  legend: {
    bgcolor:     'transparent',
    font:        { color: '#94a3b8', size: 11 },
    orientation: 'h',
    y: -0.22, x: 0,
  },
  hovermode: 'x unified',
  hoverlabel: {
    bgcolor:    '#111827',
    bordercolor:'#1e2d3d',
    font:       { color: '#f1f5f9', family: '"JetBrains Mono", monospace', size: 11 },
    namelength: -1,
  },
};

const PCONFIG = { responsive: true, displayModeBar: false };

const COLORS = ['#22c55e', '#4ade80', '#86efac', '#bef264', '#a3e635', '#84cc16', '#65a30d'];

function lineColor(name) {
  const pre = name.split('/')[0].toLowerCase();
  if (pre === 'train')                      return COLORS[0];
  if (pre === 'val' || pre === 'validation') return COLORS[1];
  if (pre === 'test')                        return COLORS[2];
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

// group metric names by base label (after last /)
function groupByBase(metrics) {
  const g = {};
  for (const name of Object.keys(metrics)) {
    const parts = name.split('/');
    const base  = parts.length > 1 ? parts[parts.length - 1] : name;
    (g[base] = g[base] || []).push(name);
  }
  return g;
}

// ─── Plotly helpers ─────────────────────────────

function traces(names) {
  return names.map(name => ({
    x:    state.metrics[name]?.steps  || [],
    y:    state.metrics[name]?.values || [],
    name,
    type: 'scatter',
    mode: 'lines+markers',
    line:   { color: lineColor(name), width: 2, shape: 'spline', smoothing: 0.7 },
    marker: { color: lineColor(name), size: 3 },
  }));
}

function mountChart(group, names) {
  const el = document.getElementById(`chart-${group}`);
  if (el) Plotly.newPlot(el, traces(names), LAYOUT, PCONFIG);
}

function refreshChart(group, names) {
  const el = document.getElementById(`chart-${group}`);
  if (el) Plotly.react(el, traces(names), LAYOUT, PCONFIG);
}

// ─── Render helpers ─────────────────────────────

function renderStatCards() {
  return Object.entries(state.metrics).map(([name, d]) => {
    const last = d.values[d.values.length - 1];
    const step = d.steps[d.steps.length - 1];
    return `
      <div class="stat-card">
        <div class="stat-name" title="${esc(name)}">${esc(name)}</div>
        <div class="stat-val" style="color:${lineColor(name)}">${fmtVal(last)}</div>
        <div class="stat-step">step ${step}</div>
      </div>`;
  }).join('');
}

function renderChartsSection(groups) {
  return `
    <div class="section">
      <div class="section-title">Latest Values</div>
      <div class="metric-stats" id="metric-stats">${renderStatCards()}</div>
    </div>
    <div class="section">
      <div class="section-title">Charts</div>
      <div class="charts-grid" id="charts-grid">
        ${Object.keys(groups).map(g => `
          <div class="chart-card">
            <div class="chart-title">${esc(g)}</div>
            <div class="chart-wrap" id="chart-${esc(g)}"></div>
          </div>`).join('')}
      </div>
    </div>`;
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
  const groups     = groupByBase(state.metrics);
  const hasMetrics = Object.keys(state.metrics).length > 0;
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

      ${renderConfigSection(run.config)}

      <div id="metrics-section">
        ${hasMetrics ? renderChartsSection(groups) : renderNoMetrics(run.status)}
      </div>
    </div>`;

  if (hasMetrics) {
    for (const [g, names] of Object.entries(groups)) mountChart(g, names);
  }
}

function renderConfigSection(config) {
  if (!config || !Object.keys(config).length) return '';
  return `
    <div class="section">
      <div class="section-title">Configuration</div>
      <div class="config-grid">
        ${Object.entries(config).map(([k, v]) => `
          <div class="config-item">
            <div class="config-key">${esc(String(k))}</div>
            <div class="config-val">${esc(String(v))}</div>
          </div>`).join('')}
      </div>
    </div>`;
}

// ─── Sidebar render ──────────────────────────────

function renderSidebar(runs) {
  const el = document.getElementById('run-list');
  if (!runs.length) {
    el.innerHTML = '<div class="placeholder-msg">No experiments yet</div>';
    return;
  }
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
}

// ─── SSE streaming ───────────────────────────────

function startStream(runId) {
  if (state.eventSource) { state.eventSource.close(); state.eventSource = null; }

  const es = new EventSource(`/api/runs/${runId}/stream`);
  state.eventSource = es;

  es.onmessage = (ev) => {
    const data = JSON.parse(ev.data);
    if (data.error) { es.close(); state.eventSource = null; return; }

    // Merge new metric data into state
    let changed = false;
    for (const [name, md] of Object.entries(data.new_metrics || {})) {
      if (!state.metrics[name]) state.metrics[name] = { steps: [], values: [] };
      state.metrics[name].steps.push(...md.steps);
      state.metrics[name].values.push(...md.values);
      changed = true;
    }

    if (changed) {
      const placeholder = document.getElementById('no-metrics-ph');
      if (placeholder) {
        // First metrics arriving — rebuild section
        const section = document.getElementById('metrics-section');
        const groups  = groupByBase(state.metrics);
        section.innerHTML = renderChartsSection(groups);
        for (const [g, names] of Object.entries(groups)) mountChart(g, names);
      } else {
        // Ensure new chart cards exist for new metric names
        const groups = groupByBase(state.metrics);
        const grid   = document.getElementById('charts-grid');
        if (grid) {
          for (const [g, names] of Object.entries(groups)) {
            if (!document.getElementById(`chart-${g}`)) {
              const card = document.createElement('div');
              card.className = 'chart-card';
              card.innerHTML = `<div class="chart-title">${esc(g)}</div><div class="chart-wrap" id="chart-${esc(g)}"></div>`;
              grid.appendChild(card);
              mountChart(g, names);
            } else {
              refreshChart(g, names);
            }
          }
        }
        const statsEl = document.getElementById('metric-stats');
        if (statsEl) statsEl.innerHTML = renderStatCards();
      }
    }

    if (data.status !== 'RUNNING') {
      es.close();
      state.eventSource = null;
      state.activeRunStatus = data.status;
      document.getElementById('live-badge')?.remove();
      const b = document.getElementById('run-badge');
      if (b) b.innerHTML = badge(data.status);
      loadRuns();  // refresh sidebar
    }
  };

  es.onerror = () => {
    es.close();
    state.eventSource = null;
    document.getElementById('live-badge')?.remove();
    const b = document.getElementById('run-badge');
    if (b) b.insertAdjacentHTML('afterend', '<span class="stream-error" style="color:#f87171;font-size:0.8em;margin-left:6px">⚠ stream disconnected</span>');
  };
}

// ─── Select a run ────────────────────────────────

async function selectRun(runId) {
  if (state.eventSource) { state.eventSource.close(); state.eventSource = null; }
  state.activeRunId     = runId;
  state.activeRunStatus = null;
  state.metrics         = {};

  document.querySelectorAll('.run-card').forEach(el =>
    el.classList.toggle('active', parseInt(el.dataset.id) === runId));

  document.getElementById('main').innerHTML = '<div class="loading">Loading…</div>';

  try {
    const res = await fetch(`/api/runs/${runId}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const run = await res.json();

    if (state.activeRunId !== runId) return;  // user switched while fetching

    for (const [name, d] of Object.entries(run.metrics || {})) {
      state.metrics[name] = { steps: [...d.steps], values: [...d.values] };
    }

    state.activeRunStatus = run.status;
    renderDetail(run);
    if (run.status === 'RUNNING') startStream(runId);
  } catch (e) {
    if (state.activeRunId !== runId) return;
    document.getElementById('main').innerHTML = `<div class="error-msg">Failed to load run: ${esc(e.message)}</div>`;
  }
}

// ─── Soft-refresh active run (no full re-render) ─

async function refreshActiveRun() {
  if (!state.activeRunId || state.eventSource) return;
  if (state.activeRunStatus === 'FINISHED' || state.activeRunStatus === 'FAILED') return;
  const runId = state.activeRunId;
  try {
    const res = await fetch(`/api/runs/${runId}`);
    if (!res.ok) return;
    const run = await res.json();
    if (state.activeRunId !== runId) return;  // user switched while fetching

    for (const [name, d] of Object.entries(run.metrics || {})) {
      state.metrics[name] = { steps: [...d.steps], values: [...d.values] };
    }

    const hasMetrics = Object.keys(state.metrics).length > 0;
    const placeholder = document.getElementById('no-metrics-ph');

    if (hasMetrics && placeholder) {
      const section = document.getElementById('metrics-section');
      const groups  = groupByBase(state.metrics);
      section.innerHTML = renderChartsSection(groups);
      for (const [g, names] of Object.entries(groups)) mountChart(g, names);
    } else if (hasMetrics) {
      const groups = groupByBase(state.metrics);
      for (const [g, names] of Object.entries(groups)) refreshChart(g, names);
      const statsEl = document.getElementById('metric-stats');
      if (statsEl) statsEl.innerHTML = renderStatCards();
    }

    const b = document.getElementById('run-badge');
    if (b) b.innerHTML = badge(run.status);

    const durEl = document.getElementById('dur-val');
    if (durEl) durEl.textContent = fmtDur(run.start_time, run.end_time);

    state.activeRunStatus = run.status;
    if (run.status === 'RUNNING') startStream(run.id);
  } catch { /* ignore */ }
}

function _runsChanged(next) {
  if (next.length !== state.runs.length) return true;
  const cur = new Map(state.runs.map(r => [r.id, r.status + r.max_step]));
  return next.some(r => cur.get(r.id) !== r.status + r.max_step);
}

// ─── Load run list ───────────────────────────────

async function loadRuns() {
  try {
    const res  = await fetch('/api/runs');
    const runs = await res.json();
    if (_runsChanged(runs)) {
      state.runs = runs;
      renderSidebar(runs);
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

document.addEventListener('DOMContentLoaded', () => {
  loadRuns();
  document.getElementById('btn-refresh').addEventListener('click', () => {
    loadRuns();
    if (state.activeRunId) selectRun(state.activeRunId);
  });
  setInterval(loadRuns, 5000);
  setInterval(refreshActiveRun, 2000);
});
