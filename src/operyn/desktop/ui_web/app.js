'use strict';
/* Operyn Elite — Native Desktop UI client wired to real OperynService loopback API.
 * Zero fake live data: every task, plan, diff, test, audit event, VM probe, vault ref,
 * and provider test comes directly from the authenticated local Python backend.
 */
const $ = s => document.querySelector(s);
const icon = n => `<svg aria-hidden="true"><use href="#i-${n}"/></svg>`;
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const TOKEN = document.querySelector('meta[name="operyn-token"]')?.content || '';

let S = null;            // Latest authoritative snapshot from /api/state
let VIEW = 'workspace';  // Current active view key
let TAB = 'conversation';
let OPEN_WORKER = '';
let FILTER = 'all';
let TRACE_MODE = 'activity';
let ATTACH_NAME = '';
let SELECTED_PROVIDER_TYPE = 'openai';
let EDITING_PROVIDER_ID = null;
let SELECTED_FILE = null;
let SELECTED_FILE_CONTENT = '';
let SELECTED_VM_ID = null;
let VC_TAB = 'screen'; // 'screen' | 'console' | 'backends'
let VC_VIEWER_SESSIONS = {}; // { [vm_id]: { viewer_token, lease_id, controller, seq } }
let VC_STREAM_TIMER = null;
let VC_LAST_FRAME_URL = null;
let VC_FRAME_META = null;
let VC_CLIPBOARD_OK = false;
let VC_FIT_MODE = 'contain';
let SEARCH_RESULTS = null;
let OLLAMA_MODELS = null;
let LAST_TEST_RESULT = null;
let MOTION = 'smooth';

try {
  const savedTrace = localStorage.getItem('operyn-trace-mode');
  if (savedTrace === 'activity' || savedTrace === 'console') TRACE_MODE = savedTrace;
  const savedMotion = localStorage.getItem('operyn-motion');
  if (savedMotion === 'smooth' || savedMotion === 'reduced' || savedMotion === 'off') MOTION = savedMotion;
} catch {}

async function api(path, body = null) {
  const opts = {
    method: body === null ? 'GET' : 'POST',
    headers: { 'X-Operyn-Token': TOKEN },
  };
  if (body !== null) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const resp = await fetch(path, opts);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.error || `HTTP ${resp.status}`);
  }
  if (data && data.state) S = data.state;
  else if (path === '/api/state' || path === '/api/probe') S = data;
  return data;
}

function toast(msg, tone = 'success') {
  const wrap = $('#toast');
  const warn = tone === 'warn' || tone === 'warning' || tone === 'error';
  wrap.innerHTML = `<div class="toast ${warn ? 'warn' : ''}">${icon(warn ? 'warning' : 'check')}<div>${esc(msg)}</div><button class="icon" data-action="dismiss-toast" aria-label="Dismiss">${icon('x')}</button></div>`;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => { wrap.innerHTML = ''; }, 4400);
}

function notify(tone, source, title, detail, ico = 'activity') {
  const stack = $('#notifications');
  if (!stack) return;
  const isHuman = tone === 'team';
  const card = document.createElement('section');
  card.className = `notice-card ${tone} ${isHuman ? 'human-notice' : 'agent-notice'}`;
  card.setAttribute('role', 'status');
  card.innerHTML = `<div class="notice-icon">${icon(ico)}</div><div class="notice-body"><div class="notice-meta">${esc(source)}</div><strong>${esc(title)}</strong><p>${esc(detail)}</p></div><button class="icon notice-close" aria-label="Dismiss notification">${icon('x')}</button><div class="notice-life"></div>`;
  stack.prepend(card);
  while (stack.children.length > 3) stack.lastElementChild.remove();
  let timer;
  const dismiss = () => {
    clearTimeout(timer);
    card.classList.add('leaving');
    setTimeout(() => card.remove(), 180);
  };
  card.querySelector('.notice-close').addEventListener('click', dismiss);
  timer = setTimeout(dismiss, 6200);
}

function applyMotion() {
  const m = S?.settings?.motion_mode || MOTION || 'smooth';
  MOTION = m;
  document.documentElement.dataset.motion = m;
  try { localStorage.setItem('operyn-motion', m); } catch {}
}

function fmtTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return String(iso).slice(11, 16);
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
}

function statusBadge(label, cls = 'gray') {
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}

function planStatusBadge() {
  const p = S?.plan;
  if (!p) return statusBadge('No active plan', 'gray');
  const map = { APPROVED: 'pass', AWAITING_APPROVAL: 'warn', REJECTED: 'gray' };
  const tasks = S?.tasks || [];
  if (tasks.length && tasks.every(t => t.status === 'DONE')) return statusBadge('Complete', 'pass');
  if (tasks.some(t => t.status === 'FAILED')) return statusBadge('Failed', 'warn');
  if (tasks.some(t => t.status === 'RUNNING')) return statusBadge('Running', '');
  return statusBadge(p.status.replace(/_/g, ' '), map[p.status] || 'gray');
}

function header(title, desc, right = '', eyebrow = 'LOCAL WORKSPACE') {
  return `<div class="page-header"><div><div class="eyebrow">${esc(eyebrow)}</div><h1 class="title">${esc(title)}</h1><p class="sub">${esc(desc)}</p></div>${right}</div>`;
}

function btn(label, action, cls = '', ico = '', extra = '') {
  return `<button class="button ${cls}" data-action="${action}" ${extra}>${ico ? icon(ico) : ''}${esc(label)}</button>`;
}

function tabs(items, active) {
  return `<div class="tabs">${items.map(([k, l]) => `<button class="tab ${k === active ? 'active' : ''}" data-tab="${k}">${esc(l)}</button>`).join('')}</div>`;
}

/* ---------------- Chrome, Sidebar, Inspector ---------------- */
function updateChrome() {
  if (!S) return;
  applyMotion();
  const proj = S.active_project;
  $('#nav-active-project').textContent = proj ? proj.name : 'No project';
  $('#proj-count').textContent = String(S.projects.length);
  const openTasks = S.tasks.filter(t => t.status !== 'DONE').length;
  $('#task-count').textContent = String(openTasks);
  $('#approval-count').textContent = String(S.pending_approvals);
  $('#vm-count').textContent = String(S.vm_instances.length);

  // Recent projects list
  $('#recent-projects').innerHTML = S.projects.slice(0, 4).map(p =>
    `<button class="recent" data-project="${esc(p.project_id)}">${esc(p.name)}</button>`
  ).join('') || '<div class="caption" style="padding:2px 0">None yet</div>';

  // Local box
  const off = S.flags.offline_mode;
  const estop = S.flags.emergency_stopped;
  $('#local-dot').className = `dot ${estop ? 'muted' : 'green'}`;
  $('#local-net-badge').textContent = estop ? 'HALTED' : (off ? 'OFFLINE' : 'LOCAL+NET');
  const res = S.resources;
  if (res?.inventory) {
    const mem = res.inventory.memory || {};
    const used = ((mem.total_ram_mib - mem.avail_ram_mib) / 1024).toFixed(1);
    const tot = (mem.total_ram_mib / 1024).toFixed(0);
    $('#local-meter-text').textContent = `RAM ${used}/${tot} GB · Disk ${res.inventory.disk_free_gb} GB`;
  } else {
    $('#local-meter-text').textContent = 'Host probe pending…';
  }

  // Topbar
  const am = S.active_model;
  $('#topbar-mode').innerHTML = estop
    ? `<i class="dot muted"></i> Emergency halted`
    : am.status === 'LIVE' || am.status === 'LIVE_LOCAL'
      ? `<i class="dot green"></i> Live · ${esc(am.status)}`
      : `<i class="dot green"></i> Local · FIXTURE`;
  $('#btn-estop').textContent = estop ? 'Reset' : 'Stop';
  $('#btn-estop').dataset.action = estop ? 'emergency-reset' : 'emergency-stop';
  $('#btn-estop').className = estop ? 'button primary' : 'button danger';

  // Governance pill
  const gov = S.governance;
  $('#ins-gov-pill').textContent = gov?.available
    ? `Release blocked · ${gov.locked} locked`
    : 'Governance offline';

  // Computers mini card
  const vc = S.vm_caps;
  if (vc) {
    $('#ins-host-sub').textContent = vc.kernel_vm_supported ? `${vc.selected_vm_backend} ready` : 'No kernel VM installed';
    $('#ins-host-dot').className = `dot ${vc.kernel_vm_supported && vc.kernel_vm_capacity_now > 0 ? 'green' : 'muted'}`;
    $('#ins-vm-cap').textContent = String(vc.kernel_vm_capacity_now);
    $('#ins-vm-bar').style.width = vc.kernel_vm_capacity_now > 0 ? '35%' : '0%';
    $('#ins-vm-caption').textContent = vc.kernel_vm_supported
      ? `RAM ${vc.avail_ram_mib.toFixed(0)} MiB · Disk ${vc.disk_free_gb} GB`
      : `Kernel VM cap 0 · Disk ${vc.disk_free_gb} GB (<${vc.owner_disk_reserve_gb} GB reserve)`;
  }

  // Execution Trace (Waterfall vs Console)
  updateTrace();
  $('#crumb').textContent = pageTitle(VIEW);
  document.querySelectorAll('.nav-item[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === VIEW));
}

function mapEventKind(action) {
  const a = String(action || '').toLowerCase();
  if (a.includes('plan') || a.includes('model') || a.includes('prompt') || a.includes('provider') || a.includes('role')) return 'agent';
  if (a.includes('task') || a.includes('finalizer') || a.includes('worker') || a.includes('commit')) return 'task';
  return 'system';
}

function updateTrace() {
  if (!S) return;
  const trace = $('#trace-console');
  $('#timeline').hidden = TRACE_MODE === 'console';
  $('#activity-filters').hidden = TRACE_MODE === 'console';
  trace.hidden = TRACE_MODE !== 'console';
  document.querySelectorAll('[data-trace-mode]').forEach(b => b.classList.toggle('selected', b.dataset.traceMode === TRACE_MODE));
  $('#trace-mode-badge').textContent = S.flags.offline_mode ? 'OFFLINE' : 'LOCAL';

  const events = S.audit_events || [];
  // Console view
  const cLines = events.slice(0, 24).reverse().map(ev => {
    const kind = mapEventKind(ev.action);
    const lvl = kind === 'system' ? 'W' : kind === 'agent' ? 'D' : 'I';
    const ts = ev.ts ? new Date(ev.ts * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }) : '--:--';
    return `<div class="term-line level-${lvl.toLowerCase()}"><span class="term-time">${esc(ts)}</span><span class="term-level">${lvl}/Operyn</span><span class="term-message">${esc(ev.action)}</span><small>${esc(ev.detail || ev.actor)}</small></div>`;
  }).join('');
  trace.innerHTML = `<div class="terminal-head"><span class="terminal-dot"></span><span>operyn / runtime</span><span class="term-offline">${S.flags.offline_mode ? 'OFFLINE' : 'LOCAL'}</span></div><div class="terminal-body"><div class="terminal-command"><span>$</span> operyn audit --chain ${S.audit_intact ? 'INTACT' : 'BROKEN'}</div>${cLines}<div class="terminal-command terminal-end"><span>$</span><i></i></div></div>`;

  // Waterfall view
  const filtered = events.filter(ev => FILTER === 'all' || mapEventKind(ev.action) === FILTER).slice(0, 10);
  $('#timeline').innerHTML = filtered.map(ev => {
    const kind = mapEventKind(ev.action);
    const ico = kind === 'task' ? 'check' : kind === 'agent' ? 'network' : 'shield';
    const ts = ev.ts ? new Date(ev.ts * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false }) : '';
    return `<div class="event ${kind}"><div class="event-icon ${kind}">${icon(ico)}</div><div class="event-content"><div><strong>${esc(ev.action)}</strong><time>${esc(ts)}</time></div><p>${esc(ev.detail || ev.actor)}</p></div></div>`;
  }).join('') || '<div class="caption">No matching events.</div>';
  document.querySelectorAll('[data-filter]').forEach(b => b.classList.toggle('selected', b.dataset.filter === FILTER));
}

/* ---------------- Shared DAG & Worker Rows ---------------- */
function dagHtml() {
  const tasks = S?.tasks || [];
  const plan = S?.plan;
  const pDone = plan && plan.status === 'APPROVED';
  const t1 = tasks[0], t2 = tasks[1], t3 = tasks[2];
  const allDone = tasks.length > 0 && tasks.every(t => t.status === 'DONE');
  const dotCls = st => st === 'DONE' ? 'done' : st === 'RUNNING' ? '' : 'wait';
  const dotIco = st => st === 'DONE' ? icon('check') : '';
  return `<div class="dag" aria-label="Master Planner to parallel workers to Finalizer">
    <svg class="wires" viewBox="0 0 600 113" preserveAspectRatio="none">
      <path d="M96 53H183 C213 53 228 16 258 16H300M183 53C213 53 228 84 258 84H300M300 16H347C377 16 393 53 423 53H504M300 84H347C377 84 393 53 423 53" fill="none"/>
    </svg>
    <div class="dag-node"><span class="dag-dot ${pDone ? 'done' : plan ? '' : 'wait'}">${pDone ? icon('check') : ''}</span><strong class="agent-name">Master Planner</strong><small>${plan ? esc(plan.status) : 'Idle'}</small></div>
    <div class="workers">
      <div class="dag-node"><span class="dag-dot ${t1 ? dotCls(t1.status) : 'wait'}">${t1 ? dotIco(t1.status) : ''}</span><strong class="agent-name">${t1 ? esc(t1.worker_id) : 'Worker 01'}</strong><small>${t1 ? `${esc(t1.status)} · w${t1.wave}` : 'Ready'}</small></div>
      <div class="dag-node"><span class="dag-dot ${t2 ? dotCls(t2.status) : 'wait'}">${t2 ? dotIco(t2.status) : ''}</span><strong class="agent-name">${t2 ? esc(t2.worker_id) : 'Worker 02'}</strong><small>${t2 ? `${esc(t2.status)} · w${t2.wave}` : 'Ready'}</small></div>
    </div>
    <div class="dag-node"><span class="dag-dot ${allDone ? 'done' : t3 ? dotCls(t3.status) : 'wait'}">${allDone ? icon('check') : ''}</span><strong class="agent-name">Finalizer</strong><small>${allDone ? 'Complete' : t3 ? esc(t3.status) : 'Waiting'}</small></div>
  </div>`;
}

function planControlsHtml() {
  const plan = S?.plan;
  const tasks = S?.tasks || [];
  if (!S?.active_project) return btn('Create disposable demo', 'create-demo', 'primary', 'plus');
  if (!plan) return btn('Create plan', 'plan-create', 'primary', 'network');
  if (plan.status === 'AWAITING_APPROVAL') return btn('Approve plan', 'plan-approve', 'primary', 'check') + btn('Reject plan', 'plan-reject', 'danger');
  if (tasks.every(t => t.status === 'DONE')) return btn('Run finalizer', 'finalizer-run', 'primary', 'check') + btn('Commit worker/*', 'finalizer-commit');
  if (S.flags.paused) return btn('Resume queue', 'orch-resume', 'primary') + btn('Cancel', 'orch-cancel', 'danger');
  return btn('Run all ready', 'orch-run-all', 'primary', 'check') + btn('Run next', 'orch-run-next') + btn('Pause', 'orch-pause') + btn('Cancel', 'orch-cancel', 'danger');
}

function workerRowsHtml() {
  const tasks = S?.tasks || [];
  const logs = S?.build_logs || [];
  if (!tasks.length) return '<div class="caption">No tasks planned yet.</div>';
  return tasks.map(t => {
    const done = t.status === 'DONE';
    const taskLogs = logs.filter(l => l.task_id === t.task_id);
    const open = OPEN_WORKER === t.task_id;
    return `<div class="worker-row">
      <button class="worker-head" data-worker="${esc(t.task_id)}" aria-expanded="${open}">
        <span class="state-icon ${done ? 'greenish' : ''}">${icon(done ? 'check' : 'clock')}</span>
        <span class="worker-title">
          <strong class="agent-name">${esc(t.worker_id)} · ${esc(t.title)}</strong>
          <span class="worker-status">· ${esc(t.status)}</span>
          <small>files: ${esc(t.owned_files.join(', '))} · attempt ${t.attempt}</small>
        </span>
        ${icon('chevron')}
      </button>
      ${open ? `<div class="worker-body">
        <div class="log-line"><time>acc</time><code>${esc(t.acceptance)}</code></div>
        ${t.last_error ? `<div class="log-line"><time>err</time><code style="color:#f6a0a8">${esc(t.last_error)}</code></div>` : ''}
        ${taskLogs.map(l => `<div class="log-line"><time>${esc(fmtTime(l.created_at))}</time><code>${esc(l.content.slice(0, 320))}</code></div>`).join('') || '<div class="log-line"><time>--:--</time><code>No subprocess logs yet.</code></div>'}
        ${t.status === 'FAILED' || t.status === 'CANCELLED' ? `<div class="action-strip">${btn('Retry task', 'orch-retry', 'primary', '', `data-task-id="${esc(t.task_id)}"`)}</div>` : ''}
      </div>` : ''}
    </div>`;
  }).join('');
}

function composerHtml() {
  const models = S?.model_catalog || [];
  const activeId = S?.active_model?.id;
  return `<div class="composer">
    <form id="prompt-form" class="composer-shell">
      <textarea id="prompt" rows="2" placeholder="Ask Operyn anything…" aria-label="Task prompt"></textarea>
      <div class="composer-bottom">
        <label class="icon" style="cursor:pointer" title="Attach file name">${icon('clip')}<input type="file" id="attachment" hidden></label>
        <span id="attachment-label" class="attachment">${esc(ATTACH_NAME)}</span>
        <select aria-label="Model" id="composer-model">
          ${models.map(m => `<option value="${esc(m.id)}" ${m.id === activeId ? 'selected' : ''}>${esc(m.label)}</option>`).join('')}
        </select>
        <button class="send" type="submit" aria-label="Submit task">${icon('send')}</button>
      </div>
    </form>
    <div class="caption">${S?.flags.offline_mode ? 'Offline local mode' : 'Online routing enabled'} · Ctrl + Enter to send · Zero fake responses.</div>
  </div>`;
}

/* ---------------- Screens ---------------- */
function viewWorkspace() {
  const proj = S.active_project;
  const title = proj ? proj.name : 'Operyn Elite';
  const desc = proj ? `Branch ${proj.branch} · ${proj.is_disposable ? 'Disposable fixture workspace' : 'Local project'}` : 'Create a disposable demo project or open a local folder to begin.';
  let body = '';
  if (TAB === 'files') {
    body = `<div class="panel"><h3>Files &amp; evidence</h3><div class="table">
      ${(S.artifacts || []).map(a => `<div class="table-row"><span>${icon('code')} ${esc(a.name)}</span><small>${a.bytes} B · ${esc(a.sha256.slice(0, 14))}</small><span class="badge pass">v${a.version}</span></div>`).join('') || '<div class="caption">No artifacts recorded yet.</div>'}
    </div></div>`;
  } else if (TAB === 'plan') {
    body = `<div class="panel"><h3>Execution graph</h3>${dagHtml()}${workerRowsHtml()}<div class="action-strip">${planControlsHtml()}</div></div>`;
  } else {
    const msgs = S.messages || [];
    const msgHtml = msgs.map(m => {
      if (m.role === 'user') {
        return `<div class="message human-message"><span class="avatar">AS</span><div class="message-body"><div class="message-meta"><strong class="human-name">Aditya Sharma</strong><time>#${m.seq}</time></div><div class="message-text">${esc(m.content)}</div></div></div>`;
      }
      return `<div class="message agent-message"><span class="orb"></span><div class="message-body"><div class="message-meta"><strong class="agent-name">Operyn · ${esc(m.provenance)}</strong><time>#${m.seq}</time></div><div class="message-text">${esc(m.content)}</div></div></div>`;
    }).join('');
    body = `<div class="workspace-layout">
      ${!proj ? `<div class="empty">${icon('folder')}<h3>No project open</h3><p>Create an isolated disposable demo repository on a worker/* branch or open a local folder.</p><div class="action-strip" style="justify-content:center">${btn('Create disposable demo', 'create-demo', 'primary', 'plus')}${btn('Open local folder', 'open-folder-modal')}</div></div>` : ''}
      ${msgHtml}
      ${proj ? `<div class="message agent-message"><span class="orb"></span><div class="message-body">
        <div class="message-meta"><strong class="agent-name">Operyn · Master Planner</strong><time>${S.plan ? esc(fmtTime(S.plan.created_at)) : ''}</time></div>
        <div class="plan">
          <div class="plan-title">${icon('network')} Execution plan <span>${S.tasks.length} task(s) · ${S.artifacts.length} artifact(s)</span></div>
          ${dagHtml()}
          <div class="action-strip plan-controls">${planControlsHtml()}${btn('Evidence', 'goto-artifacts', '', 'clip')}</div>
          ${workerRowsHtml()}
        </div>
      </div></div>` : ''}
    </div>${composerHtml()}`;
  }
  return header(title, desc, planStatusBadge(), proj ? `WORKSPACE / ${proj.branch.toUpperCase()}` : 'LOCAL WORKSPACE')
    + tabs([['conversation', 'Conversation'], ['plan', 'Execution plan'], ['files', `Evidence (${S.artifacts.length})`]], TAB)
    + body;
}

function viewProjects() {
  return header('Projects', 'Persistent local workspaces stored in SQLite WAL.', btn('Disposable demo', 'create-demo', 'primary', 'plus') + btn('Open folder', 'open-folder-modal'))
    + `<div class="split">${S.projects.map(p => `<div class="panel"><h3>${icon('folder')} ${esc(p.name)}</h3><p>${esc(p.branch)} · ${p.is_disposable ? 'Disposable fixture' : 'Local folder'}</p><div class="action-strip"><button class="button ${S.active_project?.project_id === p.project_id ? 'primary' : ''}" data-project="${esc(p.project_id)}">${S.active_project?.project_id === p.project_id ? 'Active workspace' : 'Open workspace'}</button></div></div>`).join('') || '<div class="empty"><h3>No projects yet</h3><p>Click Disposable demo to seed an isolated Git repo on a worker/* branch.</p></div>'}</div>`;
}

function viewTasks() {
  const todo = [], prog = [], done = [];
  for (const t of S.tasks) {
    if (t.status === 'DONE') done.push(t);
    else if (t.status === 'RUNNING') prog.push(t);
    else todo.push(t);
  }
  const cols = [['To do', todo], ['In progress', prog], ['Complete', done]];
  return header('Tasks', 'Dependency-aware work packages backed by SQLite WAL queue.', planControlsHtml())
    + `<div class="board">${cols.map(([name, items], i) => `<div class="board-col stage-${i}"><h3><span class="board-status"></span>${name}<span class="board-count">${items.length}</span></h3>${items.map(t => `<button class="task-card" data-view="workers"><span class="task-meta">${esc(t.task_id.split('-').pop())} <span class="task-category">WAVE ${t.wave}</span></span><strong class="agent-name">${esc(t.worker_id)}</strong><span class="task-desc">${esc(t.title)}</span><span class="task-footer"><span class="task-assignee">W${t.wave}</span><span>${esc(t.status)}</span></span></button>`).join('') || '<div class="caption">No tasks</div>'}</div>`).join('')}</div>`
    + `<div class="panel"><h3>Queue &amp; recovery</h3><div class="action-strip">${planControlsHtml()}${btn('Inject failure (test retry)', 'orch-sim-fail', 'danger')}</div></div>`;
}

function viewArtifacts() {
  return header('Files & evidence', 'Secret-safe workspace explorer (.env/.pem/.key blocked) and SHA-256 artifacts.', btn('Refresh', 'refresh'))
    + `<div class="split">
        <div class="panel"><h3>Workspace files</h3><div class="table">${S.files.map(f => `<div class="table-row"><span>${icon('code')} ${esc(f)}</span><small>safe</small><button class="button" data-file="${esc(f)}">View</button></div>`).join('') || '<div class="caption">No files in active workspace.</div>'}</div></div>
        <div class="panel"><h3>${SELECTED_FILE ? esc(SELECTED_FILE) : 'File preview'}</h3><pre style="white-space:pre-wrap;overflow:auto;max-height:280px;font-size:11px;color:#c6c4ce;margin:0">${esc(SELECTED_FILE_CONTENT || 'Select a file to inspect safely.')}</pre></div>
       </div>`
    + `<div class="panel"><h3>Registered artifacts (SHA-256)</h3><div class="table">${S.artifacts.map(a => `<div class="table-row"><span>${esc(a.name)}</span><small>${a.bytes} B · ${esc(a.sha256.slice(0, 20))}…</small><span class="badge pass">v${a.version}</span></div>`).join('') || '<div class="caption">No artifacts yet.</div>'}</div></div>`;
}

function viewAgents() {
  return header('Agent overview', 'Master Planner, Orchestrator, parallel Workers, and Finalizer roles.', planStatusBadge())
    + `<div class="panel"><h3>Role orchestration</h3>${dagHtml()}${workerRowsHtml()}<div class="action-strip">${planControlsHtml()}<button class="button" data-view="api">Configure models</button></div></div>`
    + `<div class="panel"><h3>Per-role model routing</h3><div class="table">${S.roles.map(r => `<div class="table-row"><span class="agent-name">${esc(r.role.toUpperCase())}</span><small>${esc(r.primary_label)} · calls=${r.calls} live=${r.live_calls} fix=${r.fixture_calls}</small><span class="badge ${r.last_mode === 'LIVE' ? 'pass' : 'gray'}">${esc(r.last_mode)}</span></div>`).join('')}</div></div>`;
}

function viewFinalize() {
  const lt = S.flags.last_test_result;
  return header('Finalizer', 'Integration conflict detection, real subprocess test gate, unified diff & worker/* commit.', btn('Run finalizer', 'finalizer-run', 'primary', 'check') + btn('Commit worker/*', 'finalizer-commit'))
    + `<div class="panel"><h3>Protected main policy</h3><p>${esc(S.protected_main_policy)}</p><div class="table"><div class="table-row"><span>Latest unit test</span><small>${lt ? `exit_code=${lt.exit_code} · sha256=${esc((lt.stdout_sha256 || '').slice(0, 16))}` : 'Not run yet'}</small>${statusBadge(lt ? (lt.exit_code === 0 ? 'PASS' : 'FAIL') : 'PENDING', lt?.exit_code === 0 ? 'pass' : 'warn')}</div></div></div>`
    + `<div class="panel"><h3>Unified diff</h3><pre style="white-space:pre-wrap;overflow:auto;max-height:320px;font-size:11px;color:#d8d5de;background:#0b0b0d;padding:12px;border-radius:6px;border:1px solid #29292d">${esc(S.diff || '(No uncommitted diff yet.)')}</pre></div>`;
}

function vcStopPolling() {
  if (VC_STREAM_TIMER) { clearInterval(VC_STREAM_TIMER); VC_STREAM_TIMER = null; }
}

async function vcEnsureViewer(vmId) {
  if (!vmId) return null;
  if (VC_VIEWER_SESSIONS[vmId]?.viewer_token) return VC_VIEWER_SESSIONS[vmId];
  const r = await api('/api/vm/viewer/open', { vm_id: vmId, ttl_s: 90 });
  if (r?.viewer) {
    VC_VIEWER_SESSIONS[vmId] = { ...r.viewer, seq: 0 };
    return VC_VIEWER_SESSIONS[vmId];
  }
  return null;
}

async function vcPullFrame(vmId) {
  if (VIEW !== 'computers' || VC_TAB !== 'screen' || !vmId) return;
  const vm = (S?.vm_instances || []).find(v => v.vm_id === vmId);
  if (!vm || !vm.supports_visual_stream || vm.state !== 'RUNNING') return;
  const sess = await vcEnsureViewer(vmId).catch(() => null);
  if (!sess) return;
  try {
    const resp = await fetch(`/api/vm/viewer/frame?vm_id=${encodeURIComponent(vmId)}&viewer_token=${encodeURIComponent(sess.viewer_token)}`, {
      headers: { 'X-Operyn-Token': TOKEN, 'X-Operyn-Viewer-Token': sess.viewer_token },
      cache: 'no-store',
    });
    if (resp.status === 204 || !resp.ok) return;
    const blob = await resp.blob();
    const img = $('#vc-screen-img');
    if (img) {
      const nextUrl = URL.createObjectURL(blob);
      img.onload = () => {
        if (VC_LAST_FRAME_URL && VC_LAST_FRAME_URL !== nextUrl) URL.revokeObjectURL(VC_LAST_FRAME_URL);
        VC_LAST_FRAME_URL = nextUrl;
      };
      img.src = nextUrl;
    }
    VC_FRAME_META = {
      seq: resp.headers.get('X-Operyn-Frame-Seq') || '0',
      digest: (resp.headers.get('X-Operyn-Frame-Digest') || '').slice(0, 12),
      w: resp.headers.get('X-Operyn-Width') || '?',
      h: resp.headers.get('X-Operyn-Height') || '?',
      fps: resp.headers.get('X-Operyn-FPS') || '0',
      lat: resp.headers.get('X-Operyn-Latency-Ms') || '0',
      controller: resp.headers.get('X-Operyn-Controller') || vm.controller,
      source: resp.headers.get('X-Operyn-Source') || '',
    };
    const metaEl = $('#vc-frame-meta');
    if (metaEl) metaEl.textContent = `${VC_FRAME_META.w}×${VC_FRAME_META.h} · ${VC_FRAME_META.fps} FPS · ${VC_FRAME_META.lat} ms · seq #${VC_FRAME_META.seq} · sha ${VC_FRAME_META.digest} · ${VC_FRAME_META.source}`;
    const ctrlEl = $('#vc-ctrl-badge');
    if (ctrlEl) {
      ctrlEl.textContent = VC_FRAME_META.controller === 'HUMAN' ? 'HUMAN CONTROLLING' : 'AGENT CONTROLLING';
      ctrlEl.className = `badge ${VC_FRAME_META.controller === 'HUMAN' ? 'warn' : 'pass'}`;
    }
  } catch {}
}

function vcStartPollingIfNeeded() {
  vcStopPolling();
  if (VIEW !== 'computers' || VC_TAB !== 'screen') return;
  const vms = S?.vm_instances || [];
  const activeVm = vms.find(v => v.vm_id === SELECTED_VM_ID) || vms[0];
  if (!activeVm || !activeVm.supports_visual_stream || activeVm.state !== 'RUNNING') return;
  vcPullFrame(activeVm.vm_id);
  VC_STREAM_TIMER = setInterval(() => vcPullFrame(activeVm.vm_id), 900);
}

async function vcSendInput(vmId, event) {
  const sess = await vcEnsureViewer(vmId);
  if (!sess) return;
  sess.seq = (sess.seq || 0) + 1;
  try {
    await api('/api/vm/viewer/input', {
      vm_id: vmId,
      viewer_token: sess.viewer_token,
      lease_id: sess.lease_id,
      seq: sess.seq,
      event,
    });
    setTimeout(() => vcPullFrame(vmId), 80);
  } catch (err) {
    toast(err.message, 'warn');
  }
}

function viewComputers() {
  const caps = S.vm_caps;
  const backends = caps?.backends || [];
  const vms = S.vm_instances || [];
  const activeVm = vms.find(v => v.vm_id === SELECTED_VM_ID) || vms[0];
  if (activeVm) SELECTED_VM_ID = activeVm.vm_id;
  setTimeout(vcStartPollingIfNeeded, 60);

  const tabsHtml = `<div class="vc-tabs">
    <button class="vc-tab ${VC_TAB==='screen'?'active':''}" data-vc-tab="screen">Live Desktop</button>
    <button class="vc-tab ${VC_TAB==='console'?'active':''}" data-vc-tab="console">Console &amp; Logs</button>
    <button class="vc-tab ${VC_TAB==='backends'?'active':''}" data-vc-tab="backends">Runtime Backends (${backends.length})</button>
  </div>`;

  const wsStrip = `<div class="vc-ws-strip">${vms.map(v => `<button class="vc-ws-chip ${activeVm && v.vm_id===activeVm.vm_id?'active':''}" data-vm-select="${esc(v.vm_id)}"><span class="vc-dot ${v.state==='RUNNING'?'on':''}"></span><strong>${esc(v.name)}</strong><small>${esc(v.mode==='BROWSER_WORKSPACE'?'BROWSER':'SBX')}</small></button>`).join('') || '<span class="caption">No active workspaces yet — launch an Isolated Browser Workspace (live GUI) or Process Sandbox (CLI only).</span>'}</div>`;

  let bodyHtml = '';
  if (VC_TAB === 'backends') {
    bodyHtml = `<div class="panel"><h3>Runtime Backend Registry (honest isolation classification)</h3><div class="table">${backends.map(b => `<div class="table-row"><span><strong>${esc(b.display_name)}</strong><br><small>${esc(b.tier)} · kernel_vm=${b.kernel_vm_isolated?'YES':'NO'} · gui=${b.supports_gui?'YES':'NO'} · min ${b.min_guest_ram_mib} MiB / ${b.min_guest_disk_gb} GB</small><br><small>${esc(b.isolation_note)}</small>${b.blockers?.length ? `<br><small style="color:#f59e0b">Blocker: ${esc(b.blockers.join(' | '))}</small>` : ''}</span><small>cap: ${b.capacity_now}</small>${statusBadge(b.status, b.ready?'pass':'warn')}</div>`).join('') || '<div class="caption">Click Probe host to inspect backends.</div>'}</div></div>`
      + (caps?.owner_action_options?.length ? `<div class="panel"><h3>Host setup checklist for kernel VM (no privileged changes made automatically)</h3>${caps.owner_action_options.map(o => `<p>• ${esc(o)}</p>`).join('')}</div>` : '');
  } else if (VC_TAB === 'console') {
    const ru = activeVm?.resource_usage || {};
    const ne = activeVm?.network_events || [];
    bodyHtml = activeVm
      ? `<div class="panel"><h3>Console &amp; Activity (${esc(activeVm.vm_id)} · ${esc(activeVm.mode)})</h3>`
        + (ru.rss_mib !== undefined ? `<p style="font-size:11px;color:#b8b5c0;margin:0 0 8px">RSS ${ru.rss_mib}/${ru.max_ram_mib} MiB (${ru.process_count} procs) · Profile disk ${ru.profile_disk_mib}/${ru.max_disk_mib} MiB · Blocked reqs: <strong>${ru.blocked_requests || 0}</strong> · Allowed reqs: ${ru.allowed_requests || 0}</p>` : '')
        + `<pre class="vc-console">${esc((activeVm.logs || []).join('\n') || 'No console output yet.')}</pre>
         <form id="vm-exec-form" style="display:flex;gap:8px;margin-top:8px"><input id="vm-cmd" value="python -c &quot;print('isolated sandbox ok')&quot;" style="flex:1"><button class="button primary" type="submit">Run</button></form>`
        + (ne.length ? `<h3 style="margin-top:12px">Network Policy Events (sanitized)</h3><pre class="vc-console" style="max-height:140px">${esc(ne.slice(-15).map(e => `[${e.ts}] ${e.decision} ${e.resource_type} ${e.url} (${e.reason})`).join('\n'))}</pre>` : '')
        + `</div>`
      : `<div class="panel"><div class="caption">Create or select a workspace to inspect console logs.</div></div>`;
  } else {
    const isHuman = activeVm?.controller === 'HUMAN';
    const isVisual = Boolean(activeVm?.supports_visual_stream && activeVm?.state === 'RUNNING');
    bodyHtml = `<div class="vc-stage-card">
      <div class="vc-stage-bar">
        <span id="vc-ctrl-badge" class="badge ${isHuman?'warn':'pass'}">${activeVm ? (isHuman?'HUMAN CONTROLLING':'AGENT CONTROLLING') : 'NO WORKSPACE'}</span>
        ${activeVm ? `<span class="badge gray">${esc(activeVm.mode)}</span><span class="badge gray">kernel_vm=${activeVm.kernel_vm_isolated?'YES':'NO'}</span>` : ''}
        <span id="vc-frame-meta" class="vc-meta">${isVisual ? 'Connecting live CDP frame stream…' : 'No live visual stream'}</span>
        <div class="vc-bar-actions">
          ${activeVm && isVisual ? (isHuman
            ? `<button class="button primary" data-vc-return="${esc(activeVm.vm_id)}">Return control</button>`
            : `<button class="button primary" data-vc-takeover="${esc(activeVm.vm_id)}">Take over</button>`) : ''}
          ${activeVm && isVisual ? `<button class="button" data-vc-refresh="${esc(activeVm.vm_id)}">Refresh</button><button class="button" data-vc-fs="1">Fullscreen</button>` : ''}
        </div>
      </div>
      <div class="vc-viewport" id="vc-viewport" tabindex="0" aria-label="Isolated guest desktop viewport">
        ${isVisual
          ? `<img id="vc-screen-img" alt="Live isolated guest viewport" style="object-fit:${VC_FIT_MODE}" draggable="false" />`
          : `<div class="vc-empty"><strong>${activeVm ? (activeVm.supports_visual_stream ? `Workspace is ${esc(activeVm.state)}` : 'No visual display on PROCESS_SANDBOX_NOT_VM') : 'No visual guest running'}</strong><p>${activeVm && !activeVm.supports_visual_stream ? 'Process sandboxes execute CLI commands only. Click <b>Browser Workspace (Live)</b> for a real isolated visual guest.' : 'Click <b>Browser Workspace (Live)</b> to launch a real isolated Chromium guest with live frame streaming &amp; keyboard/mouse control. Zero host desktop capture.'}</p></div>`}
      </div>
      ${activeVm && isVisual ? `<div class="vc-controls-bar">
        <form id="vc-nav-form" style="display:flex;gap:6px;flex:1"><input id="vc-nav-url" placeholder="Navigate inside guest (egress policy: ${esc(activeVm.network_mode)})" style="flex:1"><button class="button" type="submit">Go</button></form>
        <label class="vc-clip"><input type="checkbox" id="vc-clip-ok" ${VC_CLIPBOARD_OK?'checked':''}> Clipboard</label>
        <button class="button" data-vc-resize="1024x640" data-vm-id="${esc(activeVm.vm_id)}">1024×640</button>
        <button class="button" data-vc-resize="1280x720" data-vm-id="${esc(activeVm.vm_id)}">1280×720</button>
        <button class="button" data-vm-act="stop" data-vm-id="${esc(activeVm.vm_id)}">Stop</button>
        <button class="button danger" data-vm-act="destroy" data-vm-id="${esc(activeVm.vm_id)}">Destroy</button>
      </div>` : (activeVm ? `<div class="action-strip" style="padding:10px">${['start','pause','resume','stop','takeover','return_control','destroy'].map(a => `<button class="button ${a==='destroy'?'danger':''}" data-vm-act="${a}" data-vm-id="${esc(activeVm.vm_id)}">${esc(a.replace('_',' '))}</button>`).join('')}<button class="button" data-vm-snap="${esc(activeVm.vm_id)}">Snapshot</button></div>` : '')}
    </div>`;
  }

  return `<div class="vc-page-head"><div class="vc-head-top"><div><div class="eyebrow">LOCAL WORKSPACE</div><h1>Virtual computers</h1><p class="subtitle" style="margin:2px 0 0">Live isolated visual guest viewer, exclusive takeover leases &amp; honest Baymax VM registry.</p></div></div><div class="vc-head-actions">${btn('Probe host', 'vm-probe')}${btn('Browser Workspace (Live)', 'vm-create-browser', 'primary', 'plus')}${btn('Kernel VM', 'vm-create-kernel')}${btn('Process Sandbox', 'vm-create-sbx')}</div></div>`
    + `<div class="split" style="margin-bottom:10px">
        <div class="metric"><small>Kernel VM capacity now</small><strong>${caps ? caps.kernel_vm_capacity_now : '—'}</strong><div class="caption">${caps ? (caps.kernel_vm_supported ? esc(caps.selected_vm_backend) : 'HOST_BLOCKED · No hypervisor on Baymax') : 'Click Probe host'}</div></div>
        <div class="metric"><small>Free disk / RAM (reserve-adjusted)</small><strong>${caps ? `${caps.disk_free_gb} GB` : '—'}</strong><div class="caption">${caps ? `RAM ${caps.avail_ram_mib.toFixed(0)} MiB · usable ${caps.usable_ram_above_reserve_mib} MiB above ${caps.owner_ram_reserve_mib} MiB reserve` : 'Not sampled yet'}</div></div>
       </div>`
    + wsStrip + tabsHtml + bodyHtml;
}

function viewMesh() {
  const t = S.team;
  return header('Team & compute mesh', 'Local simulation of invites, separate device consent & revocation.', statusBadge('SIMULATION ONLY', 'warn'))
    + `<div class="panel"><h3>Simulated cluster nodes (no remote compute connected)</h3><div class="table">${t.cluster_nodes.map(n => `<div class="table-row"><span>${esc(n.node_id)}</span><small>${n.cpu_cores} cores · RAM ${n.usable_ram_mib}/${n.avail_ram_mib} MiB · VRAM ${n.vram_free_mib} MiB</small><span class="badge gray">${esc(n.locality_tag)}</span></div>`).join('')}</div><div class="action-strip">${btn('Create sim team', 'team-create', 'primary')}${btn('Sim invite + join', 'team-add')}${btn('Toggle device consent', 'team-consent')}${btn('Revoke sim member', 'team-revoke', 'danger')}</div></div>`
    + `<div class="panel"><h3>Teams &amp; consent state</h3><pre style="white-space:pre-wrap;font-size:11px;color:#c4c1c8">${esc(JSON.stringify(t.teams, null, 2))}</pre></div>`;
}

function viewKnowledge() {
  return header('CCE / Knowledge', 'Persistent decisions, SHA-256 checkpoints & AST symbol retrieval.', btn('Verify backup/restore', 'cce-backup', 'primary'))
    + `<div class="panel"><form id="cce-search-form" style="display:flex;gap:8px"><input id="cce-q" placeholder="Search messages, decisions, Python symbols…" style="flex:1"><button class="button primary" type="submit">Search</button></form>${SEARCH_RESULTS ? `<div style="margin-top:10px;font-size:11px;color:#c4c1c8"><div>Packed tokens: ${SEARCH_RESULTS.packed_tokens} · Symbols: ${esc((SEARCH_RESULTS.symbols || []).join(', ') || 'none')}</div>${(SEARCH_RESULTS.matches || []).map(m => `<div style="margin-top:4px">• ${esc(m)}</div>`).join('')}</div>` : ''}</div>`
    + `<div class="split">
        <div class="panel"><h3>Decision ledger</h3><div class="table">${S.decisions.map(d => `<div class="table-row"><span>${esc(d.topic)}</span><small>${esc(d.rationale.slice(0, 70))}</small><span class="badge gray">${esc(fmtTime(d.created_at))}</span></div>`).join('') || '<div class="caption">No decisions yet.</div>'}</div></div>
        <div class="panel"><h3>Checkpoints (SHA-256)</h3><div class="table">${S.checkpoints.map(c => `<div class="table-row"><span>${esc(c.cp_id)}</span><small>${esc(c.state?.label || '')} · ${esc(c.sha256.slice(0, 12))}</small><span class="badge ${c.verified ? 'pass' : 'warn'}">${c.verified ? 'VERIFIED' : 'CORRUPT'}</span></div>`).join('') || '<div class="caption">No checkpoints yet.</div>'}</div></div>
       </div>`;
}

function viewApprovals() {
  return header('Approvals & audit', 'Explicit approval gates and tamper-evident SHA-256 hash-chained audit trail.', btn('Verify hash chain', 'audit-verify', 'primary', 'shield'))
    + `<div class="panel"><h3>Approval queue</h3><div class="table">${S.approvals.map(a => `<div class="table-row"><span>${esc(a.action)}<br><small>${esc(a.summary)}</small></span><small>${esc(a.approval_id)}</small><span>${a.status === 'PENDING' ? `<button class="button primary" data-ap-id="${esc(a.approval_id)}" data-ap-allow="1">Approve</button> <button class="button danger" data-ap-id="${esc(a.approval_id)}" data-ap-allow="0">Deny</button>` : statusBadge(a.status, a.status === 'APPROVED' ? 'pass' : 'gray')}</span></div>`).join('') || '<div class="caption">No approvals recorded.</div>'}</div></div>`
    + `<div class="panel"><h3>Audit trail (${S.audit_events.length} events · chain ${S.audit_intact ? 'VERIFIED INTACT' : 'BROKEN'})</h3><div class="table">${S.audit_events.slice(0, 25).map(e => `<div class="table-row"><span>${esc(e.action)}</span><small>${esc(e.detail)}</small><span class="badge gray">#${e.seq}</span></div>`).join('')}</div></div>`;
}

function viewSettings(isApi = false) {
  const tpls = S.provider_templates || {};
  const tpl = tpls[SELECTED_PROVIDER_TYPE] || tpls.openai || {};
  const ep = EDITING_PROVIDER_ID ? (S.providers.find(p => p.profile_id === EDITING_PROVIDER_ID) || {}) : {};
  const pvName = ep.name || tpl.display_name || SELECTED_PROVIDER_TYPE;
  const pvEndpoint = ep.endpoint || tpl.default_endpoint || 'https://';
  const pvModel = ep.model_id || (tpl.models || [])[0] || '';
  const pvAuth = ep.auth_mode || tpl.auth_mode || 'bearer';

  return header(isApi ? 'API & model management' : 'Settings', `Secrets stored ONLY in ${S.vault_backend} — zero plaintext keys in SQLite or logs.`, statusBadge(S.vault_backend, 'pass'))
    + `<div class="panel"><h3>Model providers</h3>
        <div class="provider-grid">${Object.entries(tpls).map(([k, v]) => `<button class="provider ${SELECTED_PROVIDER_TYPE === k ? 'active' : ''}" data-ptype="${esc(k)}"><span>${esc(v.display_name)}</span><small>${k === 'ollama' ? 'Loopback' : 'HTTPS'}</small></button>`).join('')}</div>
        <form id="provider-form" style="margin-top:14px">
          <div class="form-grid">
            <label class="field">Profile name<input id="pv-name" value="${esc(pvName)}" required></label>
            <label class="field">Model ID<input id="pv-model" list="pv-models" value="${esc(pvModel)}" required><datalist id="pv-models">${(tpl.models || []).map(m => `<option value="${esc(m)}">`).join('')}</datalist></label>
            <label class="field full">Endpoint (HTTPS remotely; HTTP loopback only)<input id="pv-endpoint" value="${esc(pvEndpoint)}" required></label>
            <label class="field">API key (masked · stored in OS vault)<input id="pv-key" type="password" placeholder="Enter new key to save or rotate" autocomplete="off"></label>
            <label class="field">Auth mode<select id="pv-auth">${['bearer','x-api-key','x-goog-api-key','none'].map(m => `<option ${pvAuth===m?'selected':''}>${m}</option>`).join('')}</select></label>
            <label class="field">Timeout (s)<input id="pv-timeout" type="number" value="${ep.timeout_s || 20}" min="1" max="180"></label>
            <label class="field">Spending cap ($ USD)<input id="pv-cap" type="number" step="0.1" value="${ep.spending_cap_usd ?? 1.0}" min="0"></label>
          </div>
          <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;color:#d6c08b;margin-bottom:8px"><input type="checkbox" id="pv-private" ${ep.allow_private_context ? 'checked' : ''}> Allow private project context to this provider</label>
          <div class="action-strip">
            <button class="button primary" type="submit">Save profile + key</button>
            ${btn('Scan Ollama', 'ollama-scan')}
            ${EDITING_PROVIDER_ID ? btn('Test connection (may bill)', 'provider-test', '', 'activity') + btn('Delete key', 'provider-del-key') + btn('Delete profile', 'provider-del', 'danger') : ''}
          </div>
        </form>
        ${OLLAMA_MODELS ? `<div class="caption" style="margin-top:8px">Ollama scan: ${esc(OLLAMA_MODELS.length ? OLLAMA_MODELS.join(', ') : 'not reachable on http://127.0.0.1:11434')}</div>` : ''}
        ${LAST_TEST_RESULT ? `<div class="panel" style="margin-top:10px"><pre style="white-space:pre-wrap;font-size:11px;margin:0">${esc(LAST_TEST_RESULT)}</pre></div>` : ''}
        <div class="table" style="margin-top:12px">${S.providers.map(p => `<div class="table-row"><span><strong>${esc(p.name)}</strong> · ${esc(p.model_id)}</span><small>${esc(p.endpoint)} · ${p.has_key ? 'KEY STORED' : (p.is_local ? 'NO KEY' : 'KEY MISSING')}</small><button class="button" data-pedit="${esc(p.profile_id)}">Edit</button></div>`).join('') || '<div class="caption">No provider profiles saved yet.</div>'}</div>
      </div>`
    + `<div class="panel"><h3>Role routing &amp; budgets</h3><div class="table">${S.roles.map(r => `<div class="table-row"><span class="agent-name">${esc(r.role.toUpperCase())}</span><select data-role-sel="${esc(r.role)}"><option value="${esc(S.fixture_id)}" ${r.primary_id===S.fixture_id?'selected':''}>Local Deterministic (FIXTURE)</option>${S.providers.map(p => `<option value="${esc(p.profile_id)}" ${r.primary_id===p.profile_id?'selected':''}>${esc(p.name)} (${esc(p.model_id)})</option>`).join('')}</select><span class="badge gray">${r.calls} calls</span></div>`).join('')}</div></div>`
    + `<div class="panel motion-settings"><h3>Motion &amp; animation</h3><p>Fluid Apple-inspired motion preference (persisted).</p><div class="motion-options">${[['smooth','Smooth','Fluid transitions & tactile controls'],['reduced','Reduced','Gentle fades, minimal movement'],['off','Off','Instant state changes']].map(([k,l,d]) => `<button class="motion-option ${MOTION===k?'selected':''}" data-motion="${k}" aria-pressed="${MOTION===k}"><strong>${l}</strong><small>${d}</small></button>`).join('')}</div></div>`
    + `<div class="panel"><h3>Offline mode &amp; reserves</h3><div class="action-strip"><label style="display:inline-flex;align-items:center;gap:6px;font-size:12px"><input type="checkbox" id="toggle-offline" ${S.flags.offline_mode ? 'checked' : ''}> Offline local mode (blocks non-loopback calls)</label>${btn('Test notification', 'test-notification')}</div></div>`;
}

function viewHonestCapability(key) {
  const gov = S.governance || {};
  const map = {
    assistant: { title: 'Personal assistant', desc: 'Cross-project assistant powered by OperynService.', rows: [['Active project', S.active_project?.name || 'None', 'Local'], ['Conversation turns', String(S.messages.length), 'SQLite WAL'], ['Email identity', 'Not connected', 'OFFLINE']] },
    planner: { title: 'Master Planner', desc: 'DAG decomposition, acceptance criteria & owner approval gate.', rows: [['Active plan', S.plan?.plan_id || 'None', S.plan?.status || 'IDLE'], ['Tasks', String(S.tasks.length), 'SQLite WAL'], ['Provider', S.plan?.provider || 'local_deterministic', 'LOCAL']], extra: dagHtml() + workerRowsHtml() + `<div class="action-strip">${planControlsHtml()}</div>` },
    orchestrator: { title: 'Orchestrator', desc: 'Durable SQLite WAL queue, bounded execution & failure recovery.', rows: [['Queue state', S.flags.paused ? 'PAUSED' : (S.flags.cancelled ? 'CANCELLED' : 'READY'), S.flags.emergency_stopped ? 'HALTED' : 'LOCAL'], ['Tasks done', `${S.tasks.filter(t=>t.status==='DONE').length} / ${S.tasks.length}`, 'REAL'], ['Idempotent guard', 'Active', 'ENFORCED']], extra: `<div class="action-strip">${planControlsHtml()}${btn('Inject failure', 'orch-sim-fail', 'danger')}</div>` },
    workers: { title: 'Parallel workers', desc: 'Scoped workspaces, real subprocess output & policy-checked runner.', rows: S.tasks.map(t => [t.worker_id, t.title, t.status]), extra: `${workerRowsHtml()}<form id="runner-form" style="display:flex;gap:8px;margin-top:12px"><input id="runner-cmd" value="python -m unittest discover -v" style="flex:1"><button class="button primary" type="submit">Run in workspace</button></form>` },
    tools: { title: 'Tools & browser', desc: 'Controlled local runner active; browser & external actions offline.', rows: [['Controlled runner', 'Blocks rm/del/format/shutdown/curl/wget', 'ACTIVE'], ['Browser automation', 'Simulation only — no live browser control', 'OFFLINE'], ['Email / SMTP / OAuth', 'Simulation only — no live accounts', 'OFFLINE']] },
    automations: { title: 'Automations', desc: 'Scheduled jobs & triggers (deferred until owner approval).', rows: [['Background scheduler', 'Not active in local build', 'PLANNED'], ['Crash recovery', 'SQLite WAL + idempotent leases active', 'REAL']] },
    integrations: { title: 'Connections & email', desc: 'Authorized external accounts & connectors.', rows: [['Model providers', `${S.providers.length} configured profile(s)`, S.providers.length ? 'READY' : 'NONE'], ['Email / OAuth', 'Not connected', 'OFFLINE'], ['Remote mesh', 'Simulation only', 'SIM']] },
    checkpoints: { title: 'Memory & checkpoints', desc: 'SHA-256 verified project checkpoints stored in SQLite WAL.', rows: S.checkpoints.map(c => [c.cp_id, c.state?.label || '', c.verified ? 'VERIFIED' : 'CORRUPT']), extra: `<div class="action-strip">${btn('Verify backup/restore', 'cce-backup', 'primary')}</div>` },
    monitoring: { title: 'Monitoring & logs', desc: 'Live Baymax hardware telemetry & persisted build logs.', rows: S.resources?.inventory ? [['CPU cores', String(S.resources.inventory.cpu_logical_cores), 'LIVE'], ['RAM available', `${S.resources.inventory.memory.avail_ram_mib} MiB`, 'LIVE'], ['Disk free', `${S.resources.inventory.disk_free_gb} GB`, 'LIVE'], ['GPU', `${S.resources.gpu.name} (${S.resources.gpu.vram_free_mib} MiB free)`, S.resources.gpu.mode]] : [['Hardware probe', 'Click Probe host to sample Baymax', 'PENDING']], extra: `<div class="action-strip">${btn('Probe host', 'vm-probe', 'primary')}</div>` },
    security: { title: 'Security & privacy', desc: 'Governance gates, secret vault, redaction & protected main.', rows: [['OS secret vault', S.vault_backend, 'ACTIVE'], ['.brain governance', gov.available ? `${gov.finalized_local_pass} local / ${gov.review_pending} pending / ${gov.locked} locked` : 'Unavailable', 'RELEASE BLOCKED'], ['Audit hash chain', `${S.audit_events.length} events`, S.audit_intact ? 'INTACT' : 'BROKEN'], ['Protected main', 'Direct writes to main/master blocked', 'ENFORCED']] },
    usage: { title: 'Usage & budgets', desc: 'Real session token meter & per-role spend.', rows: [['Session tokens', String(S.meter.prompt_tokens + S.meter.completion_tokens), `$${S.meter.est_cost_usd.toFixed(6)}`], ...S.roles.map(r => [r.role.toUpperCase(), `${r.calls} calls (${r.live_calls} live, ${r.fixture_calls} fixture)`, `$${r.est_cost_usd.toFixed(5)}`])] },
  };
  const cfg = map[key];
  return header(cfg.title, cfg.desc, statusBadge(cfg.title === 'Security & privacy' ? 'HARD GATES LOCKED' : 'LOCAL', 'gray'))
    + `<div class="panel"><h3>Live status</h3><div class="table">${(cfg.rows || []).map(([a, b, c]) => `<div class="table-row"><span>${esc(a)}</span><small>${esc(b)}</small><span class="badge gray">${esc(c)}</span></div>`).join('') || '<div class="caption">No records yet.</div>'}</div>${cfg.extra || ''}</div>`;
}

const PAGES = {
  workspace: viewWorkspace, projects: viewProjects, tasks: viewTasks, artifacts: viewArtifacts,
  agents: viewAgents, finalize: viewFinalize, computers: viewComputers, mesh: viewMesh,
  knowledge: viewKnowledge, approvals: viewApprovals, settings: () => viewSettings(false), api: () => viewSettings(true),
  assistant: () => viewHonestCapability('assistant'), planner: () => viewHonestCapability('planner'),
  orchestrator: () => viewHonestCapability('orchestrator'), workers: () => viewHonestCapability('workers'),
  tools: () => viewHonestCapability('tools'), automations: () => viewHonestCapability('automations'),
  integrations: () => viewHonestCapability('integrations'), checkpoints: () => viewHonestCapability('checkpoints'),
  monitoring: () => viewHonestCapability('monitoring'), security: () => viewHonestCapability('security'),
  usage: () => viewHonestCapability('usage'),
};

function pageTitle(v) {
  if (v === 'workspace') return S?.active_project?.name || 'Operyn Elite';
  const labels = { projects:'Projects', tasks:'Tasks', artifacts:'Files & evidence', assistant:'Personal assistant', agents:'Agents', planner:'Master Planner', orchestrator:'Orchestrator', workers:'Parallel workers', finalize:'Finalizer', computers:'Virtual computers', mesh:'Team & compute mesh', tools:'Tools & browser', automations:'Automations', integrations:'Connections & email', knowledge:'CCE / Knowledge', checkpoints:'Memory & checkpoints', approvals:'Approvals & audit', monitoring:'Monitoring & logs', security:'Security & privacy', api:'API & model management', usage:'Usage & budgets', settings:'Settings' };
  return labels[v] || v;
}

function render() {
  if (!S) return;
  $('#content').innerHTML = (PAGES[VIEW] || viewWorkspace)();
  updateChrome();
}

function navigate(v) {
  if (!PAGES[v]) return;
  VIEW = v;
  $('#app').classList.remove('show-sidebar');
  render();
  $('#content').scrollTop = 0;
}

function modal(title, body) {
  $('#modal-title').textContent = title;
  $('#modal-body').innerHTML = body;
  $('#modal').hidden = false;
  setTimeout(() => $('#modal input')?.focus(), 10);
}
function closeModal() { $('#modal').hidden = true; }

function searchHtml(q = '') {
  return Object.keys(PAGES).filter(v => pageTitle(v).toLowerCase().includes(q.toLowerCase()))
    .map(v => `<button class="search-result" data-view="${v}">${icon('chevron')}${esc(pageTitle(v))}</button>`).join('') || '<p class="caption">No matches.</p>';
}

/* ---------------- Event Handlers ---------------- */
async function runAction(fn, okMsg = null) {
  try {
    const out = await fn();
    render();
    if (okMsg) toast(okMsg);
    return out;
  } catch (err) {
    toast(err.message || String(err), 'warn');
    notify('warning', 'Operyn · System', 'Action blocked / error', err.message || String(err), 'warning');
  }
}

document.addEventListener('click', async e => {
  if (e.target.id === 'vc-screen-img') {
    const img = e.target;
    const vm = (S?.vm_instances || []).find(v => v.vm_id === SELECTED_VM_ID);
    if (!vm || vm.controller !== 'HUMAN') { toast('Click Take over before interacting with the guest screen.', 'warn'); return; }
    const rect = img.getBoundingClientRect();
    const gx = Math.round(((e.clientX - rect.left) / Math.max(1, rect.width)) * (vm.width || 1024));
    const gy = Math.round(((e.clientY - rect.top) / Math.max(1, rect.height)) * (vm.height || 640));
    $('#vc-viewport')?.focus();
    await vcSendInput(vm.vm_id, { type: 'mousePressed', x: gx, y: gy, button: e.button === 2 ? 'right' : 'left', clickCount: e.detail || 1 });
    await vcSendInput(vm.vm_id, { type: 'mouseReleased', x: gx, y: gy, button: e.button === 2 ? 'right' : 'left', clickCount: e.detail || 1 });
    return;
  }
  const b = e.target.closest('button');
  if (!b) return;
  if (b.dataset.vcTab) { VC_TAB = b.dataset.vcTab; render(); return; }
  if (b.dataset.vcTakeover) {
    const id = b.dataset.vcTakeover;
    const r = await runAction(() => api('/api/vm/action', { vm_id: id, action: 'takeover' }), 'Exclusive HUMAN control lease granted.');
    if (r?.vm?.lease_status) VC_VIEWER_SESSIONS[id] = { ...(VC_VIEWER_SESSIONS[id] || {}), lease_id: r.vm.lease_status.lease_id, controller: 'HUMAN', seq: 0 };
    render(); return;
  }
  if (b.dataset.vcReturn) {
    const id = b.dataset.vcReturn;
    modal('Return control to Agent?', `<p>Revoke your exclusive human input lease and allow the Operyn agent to resume acting on <code>${esc(id)}</code>?</p><div class="modal-foot"><button class="button" data-action="close-modal">Keep control</button><button class="button primary" id="confirm-vc-return">Confirm &amp; return</button></div>`);
    $('#confirm-vc-return').onclick = async () => {
      closeModal();
      const r = await runAction(() => api('/api/vm/action', { vm_id: id, action: 'return_control' }), 'Control returned to AGENT.');
      if (r?.vm?.lease_status) VC_VIEWER_SESSIONS[id] = { ...(VC_VIEWER_SESSIONS[id] || {}), lease_id: r.vm.lease_status.lease_id, controller: 'AGENT', seq: 0 };
      render();
    };
    return;
  }
  if (b.dataset.vcRefresh) { await vcPullFrame(b.dataset.vcRefresh); return; }
  if (b.dataset.vcFs) { $('#vc-viewport')?.requestFullscreen?.().catch(() => {}); return; }
  if (b.dataset.vcResize) {
    const [w, h] = b.dataset.vcResize.split('x').map(Number);
    await runAction(() => api('/api/vm/viewer/resize', { vm_id: b.dataset.vmId, width: w, height: h }), `Resized guest to ${w}×${h}.`);
    await vcPullFrame(b.dataset.vmId); return;
  }
  if (b.dataset.view) { vcStopPolling(); closeModal(); navigate(b.dataset.view); return; }
  if (b.dataset.tab) { TAB = b.dataset.tab; render(); return; }
  if (b.dataset.worker) { OPEN_WORKER = OPEN_WORKER === b.dataset.worker ? '' : b.dataset.worker; render(); return; }
  if (b.dataset.traceMode) { TRACE_MODE = b.dataset.traceMode; try { localStorage.setItem('operyn-trace-mode', TRACE_MODE); } catch {} updateTrace(); return; }
  if (b.dataset.filter) { FILTER = b.dataset.filter; updateTrace(); return; }
  if (b.dataset.motion) { await runAction(() => api('/api/settings/save', { motion_mode: b.dataset.motion }), `Motion set to ${b.dataset.motion}`); return; }
  if (b.dataset.project) { await runAction(() => api('/api/projects/select', { project_id: b.dataset.project })); VIEW = 'workspace'; TAB = 'conversation'; render(); return; }
  if (b.dataset.file) {
    try {
      const r = await api('/api/files/read', { rel_path: b.dataset.file });
      SELECTED_FILE = r.rel_path; SELECTED_FILE_CONTENT = r.content; render();
    } catch (err) { toast(err.message, 'warn'); }
    return;
  }
  if (b.dataset.ptype) { SELECTED_PROVIDER_TYPE = b.dataset.ptype; EDITING_PROVIDER_ID = null; render(); return; }
  if (b.dataset.pedit) {
    EDITING_PROVIDER_ID = b.dataset.pedit;
    const p = S.providers.find(x => x.profile_id === EDITING_PROVIDER_ID);
    if (p) SELECTED_PROVIDER_TYPE = p.provider_type;
    render(); return;
  }
  if (b.dataset.apId) { await runAction(() => api('/api/approvals/resolve', { approval_id: b.dataset.apId, allow: b.dataset.apAllow === '1' }), 'Approval updated.'); return; }
  if (b.dataset.vmSelect) { SELECTED_VM_ID = b.dataset.vmSelect; render(); return; }
  if (b.dataset.vmAct) { await runAction(() => api('/api/vm/action', { vm_id: b.dataset.vmId, action: b.dataset.vmAct }), `VM → ${b.dataset.vmAct}`); return; }
  if (b.dataset.vmSnap) { await runAction(() => api('/api/vm/snapshot', { vm_id: b.dataset.vmSnap, label: 'ui' }), 'Snapshot saved.'); return; }

  const act = b.dataset.action;
  if (!act) return;
  if (act === 'toggle-sidebar') { $('#app').classList.toggle(innerWidth <= 650 ? 'show-sidebar' : 'collapsed-side'); return; }
  if (act === 'toggle-inspector') { $('#app').classList.toggle(innerWidth <= 920 ? 'show-inspector' : 'collapsed-inspector'); return; }
  if (act === 'close-modal') { closeModal(); return; }
  if (act === 'dismiss-toast') { $('#toast').innerHTML = ''; return; }
  if (act === 'search') { modal('Command palette', `<input id="global-search" placeholder="Search views…"><div id="search-results">${searchHtml()}</div>`); return; }
  if (act === 'new') { navigate('workspace'); TAB = 'conversation'; setTimeout(() => $('#prompt')?.focus(), 30); return; }
  if (act === 'goto-artifacts') { TAB = 'files'; navigate('workspace'); return; }
  if (act === 'refresh') { await runAction(() => api('/api/state')); return; }
  if (act === 'create-demo') {
    await runAction(() => api('/api/projects/demo', {}), 'Disposable demo created on worker/* branch.');
    VIEW = 'workspace'; TAB = 'conversation'; render();
    notify('success', 'Master Planner · Agent', 'Disposable workspace ready', 'Isolated Git fixture seeded with real calc.py test.', 'check');
    return;
  }
  if (act === 'open-folder-modal') {
    modal('Open local folder', `<form id="open-folder-form"><label class="field">Absolute folder path<input id="folder-path" placeholder="Path to local project" required></label><div class="modal-foot"><button class="button primary" type="submit">Open workspace</button></div></form>`);
    return;
  }
  if (act === 'plan-create') {
    await runAction(() => api('/api/plan/create', {}), 'Plan created — review & approve.');
    notify('info', 'Master Planner · Agent', 'Plan created', 'Review DAG and approve before running workers.', 'network');
    return;
  }
  if (act === 'plan-approve') { await runAction(() => api('/api/plan/approve', {}), 'Plan approved & queued.'); return; }
  if (act === 'plan-reject') { await runAction(() => api('/api/plan/reject', {}), 'Plan rejected.'); return; }
  if (act === 'orch-run-next') { await runAction(() => api('/api/orch/run-next', {}), 'Task step executed.'); return; }
  if (act === 'orch-run-all') {
    await runAction(() => api('/api/orch/run-all', {}), 'All ready tasks completed.');
    notify('success', 'Orchestrator · Agent', 'Run complete', 'Check Finalizer diff & test evidence.', 'check');
    return;
  }
  if (act === 'orch-pause') { await runAction(() => api('/api/orch/pause', { paused: true }), 'Queue paused.'); return; }
  if (act === 'orch-resume') { await runAction(() => api('/api/orch/pause', { paused: false }), 'Queue resumed.'); return; }
  if (act === 'orch-cancel') { await runAction(() => api('/api/orch/cancel', {}), 'Run cancelled.'); return; }
  if (act === 'orch-sim-fail') { await runAction(() => api('/api/orch/run-next', { simulate_failure: 'model_timeout' }), 'Failure injected for retry test.'); return; }
  if (act === 'orch-retry') { await runAction(() => api('/api/orch/retry', { task_id: b.dataset.taskId }), 'Task retried & reassigned.'); return; }
  if (act === 'finalizer-run') { await runAction(() => api('/api/finalizer/run', {}), 'Finalizer gate evaluated.'); return; }
  if (act === 'finalizer-commit') { await runAction(() => api('/api/finalizer/commit', {}), 'Committed cleanly on worker/* branch.'); return; }
  if (act === 'cce-backup') { await runAction(() => api('/api/cce/backup', {}), 'Backup/restore digest verified.'); return; }
  if (act === 'audit-verify') {
    const r = await api('/api/audit/verify', {});
    toast(`Audit chain: ${r.intact ? 'VERIFIED INTACT' : 'BROKEN'} (${r.count} events)`, r.intact ? 'success' : 'warn');
    return;
  }
  if (act === 'emergency-stop') {
    await runAction(() => api('/api/emergency/stop', {}), 'Emergency stop active.');
    notify('warning', 'Operyn · Safety', 'Emergency stop', 'All execution halted until Reset.', 'warning');
    return;
  }
  if (act === 'emergency-reset') { await runAction(() => api('/api/emergency/reset', {}), 'Emergency halt cleared.'); return; }
  if (act === 'vm-probe') { await runAction(() => api('/api/probe', {}), 'Baymax hardware & VM backend registry refreshed.'); return; }
  if (act === 'vm-create-kernel') { await runAction(() => api('/api/vm/create', { name: 'Kernel VM', require_kernel_vm: true })); return; }
  if (act === 'vm-create-browser') {
    const idx = (S.vm_instances || []).filter(v => v.mode === 'BROWSER_WORKSPACE').length + 1;
    const accent = idx % 2 === 1 ? '#a78bfa' : '#38bdf8';
    const r = await runAction(() => api('/api/vm/browser/create', { name: `Browser Guest ${idx}`, accent_hex: accent, network_mode: 'OFFLINE' }), 'Started live isolated BROWSER_WORKSPACE (NOT kernel VM).');
    if (r?.vm) { SELECTED_VM_ID = r.vm.vm_id; VC_TAB = 'screen'; }
    render(); return;
  }
  if (act === 'vm-create-sbx') {
    const r = await runAction(() => api('/api/vm/create', { name: 'Local Sandbox', require_kernel_vm: false }), 'Created PROCESS_SANDBOX_NOT_VM.');
    if (r?.vm) SELECTED_VM_ID = r.vm.vm_id;
    render(); return;
  }
  if (act === 'ollama-scan') {
    const r = await api('/api/providers/ollama-scan', {});
    OLLAMA_MODELS = r.models || [];
    render(); return;
  }
  if (act === 'provider-test') {
    modal('Confirm authorized API test', `<p>Send one minimal request (<code>"Reply with exactly: OK"</code>, max 16 tokens) to this provider? Remote calls may consume provider credits.</p><div class="modal-foot"><button class="button" data-action="close-modal">Cancel</button><button class="button primary" id="confirm-bill-test">Send 1 test request</button></div>`);
    $('#confirm-bill-test').onclick = async () => {
      closeModal();
      try {
        const r = await api('/api/providers/test', { profile_id: EDITING_PROVIDER_ID, confirmed_may_bill: true });
        LAST_TEST_RESULT = JSON.stringify(r.result, null, 2);
        render();
        toast(r.result.ok ? `LIVE OK (${r.result.latency_ms}ms)` : `Failed: ${r.result.error_kind}`, r.result.ok ? 'success' : 'warn');
      } catch (err) { toast(err.message, 'warn'); }
    };
    return;
  }
  if (act === 'provider-del-key') { await runAction(() => api('/api/providers/delete-key', { profile_id: EDITING_PROVIDER_ID }), 'API key removed from OS vault.'); return; }
  if (act === 'provider-del') { await runAction(() => api('/api/providers/delete', { profile_id: EDITING_PROVIDER_ID }), 'Profile deleted.'); EDITING_PROVIDER_ID = null; render(); return; }
  if (act === 'team-create') { await runAction(() => api('/api/team/create', {}), 'Simulated team created.'); return; }
  if (act === 'team-add') { await runAction(() => api('/api/team/add-member', {}), 'Simulated member added.'); return; }
  if (act === 'team-consent') {
    const tid = Object.keys(S.team.teams)[0];
    if (tid) await runAction(() => api('/api/team/toggle-consent', { team_id: tid }), 'Simulated device consent toggled.');
    return;
  }
  if (act === 'team-revoke') {
    const tid = Object.keys(S.team.teams)[0];
    if (tid) await runAction(() => api('/api/team/revoke', { team_id: tid }), 'Simulated member revoked.');
    return;
  }
  if (act === 'test-notification') {
    notify('success', 'Worker 01 · Agent', 'Notification check', 'Bottom-right toast aligned and contained.', 'check');
    return;
  }
});

document.addEventListener('submit', async e => {
  e.preventDefault();
  if (e.target.id === 'prompt-form') {
    const val = $('#prompt')?.value.trim();
    if (!val) { toast('Enter a task prompt.', 'warn'); return; }
    await runAction(() => api('/api/chat/send', { prompt: val + (ATTACH_NAME ? ` [Attached: ${ATTACH_NAME}]` : '') }), 'Prompt sent.');
    ATTACH_NAME = '';
    return;
  }
  if (e.target.id === 'open-folder-form') {
    const p = $('#folder-path')?.value.trim();
    closeModal();
    await runAction(() => api('/api/projects/open', { root_path: p }), 'Opened local project.');
    VIEW = 'workspace'; render(); return;
  }
  if (e.target.id === 'runner-form') {
    const cmd = $('#runner-cmd')?.value.trim();
    await runAction(() => api('/api/runner/exec', { command: cmd }), 'Command finished.');
    return;
  }
  if (e.target.id === 'vm-exec-form') {
    const cmd = $('#vm-cmd')?.value.trim();
    await runAction(() => api('/api/vm/exec', { vm_id: SELECTED_VM_ID || S.vm_instances[0]?.vm_id, command: cmd }), 'Workspace exec complete.');
    return;
  }
  if (e.target.id === 'vc-nav-form') {
    const u = $('#vc-nav-url')?.value.trim();
    if (u && SELECTED_VM_ID) await runAction(() => api('/api/vm/viewer/navigate', { vm_id: SELECTED_VM_ID, url: u }), 'Guest navigation complete.');
    await vcPullFrame(SELECTED_VM_ID);
    return;
  }
  if (e.target.id === 'cce-search-form') {
    const q = $('#cce-q')?.value || '';
    SEARCH_RESULTS = await api('/api/cce/search', { query: q });
    render(); return;
  }
  if (e.target.id === 'provider-form') {
    const r = await runAction(() => api('/api/providers/save', {
      profile_id: EDITING_PROVIDER_ID,
      name: $('#pv-name').value,
      provider_type: SELECTED_PROVIDER_TYPE,
      endpoint: $('#pv-endpoint').value,
      model_id: $('#pv-model').value,
      auth_mode: $('#pv-auth').value,
      api_key: $('#pv-key').value || null,
      timeout_s: Number($('#pv-timeout').value || 20),
      spending_cap_usd: Number($('#pv-cap').value || 1.0),
      allow_private_context: $('#pv-private').checked,
    }), 'Provider saved (key stored in OS vault).');
    if (r?.profile) EDITING_PROVIDER_ID = r.profile.profile_id;
    render(); return;
  }
});

document.addEventListener('change', async e => {
  if (e.target.id === 'composer-model') {
    await runAction(() => api('/api/models/select', { model_id: e.target.value }));
  } else if (e.target.id === 'attachment') {
    ATTACH_NAME = e.target.files[0]?.name || '';
    const el = $('#attachment-label'); if (el) el.textContent = ATTACH_NAME;
  } else if (e.target.dataset.roleSel) {
    await runAction(() => api('/api/routing/save', { role: e.target.dataset.roleSel, primary_id: e.target.value, fallback_ids: [] }), 'Role routing saved.');
  } else if (e.target.id === 'toggle-offline') {
    await runAction(() => api('/api/settings/save', { offline_mode: e.target.checked }), 'Offline mode updated.');
  } else if (e.target.id === 'vc-clip-ok') {
    VC_CLIPBOARD_OK = Boolean(e.target.checked);
  }
});

document.addEventListener('wheel', e => {
  if (e.target.id === 'vc-screen-img' && SELECTED_VM_ID) {
    const vm = (S?.vm_instances || []).find(v => v.vm_id === SELECTED_VM_ID);
    if (vm && vm.controller === 'HUMAN') {
      e.preventDefault();
      vcSendInput(vm.vm_id, { type: 'mouseWheel', x: 512, y: 320, deltaX: e.deltaX, deltaY: e.deltaY });
    }
  }
}, { passive: false });

document.addEventListener('paste', e => {
  if (document.activeElement?.id === 'vc-viewport' && SELECTED_VM_ID) {
    const vm = (S?.vm_instances || []).find(v => v.vm_id === SELECTED_VM_ID);
    if (vm && vm.controller === 'HUMAN') {
      const txt = e.clipboardData?.getData('text') || '';
      if (txt) {
        e.preventDefault();
        vcSendInput(vm.vm_id, { type: 'insertText', text: txt, source: 'clipboard', clipboard_allowed: VC_CLIPBOARD_OK });
      }
    }
  }
});

document.addEventListener('input', e => {
  if (e.target.id === 'global-search') $('#search-results').innerHTML = searchHtml(e.target.value);
});

document.addEventListener('keydown', e => {
  if (document.activeElement?.id === 'vc-viewport' && SELECTED_VM_ID && !e.ctrlKey && !e.metaKey) {
    const vm = (S?.vm_instances || []).find(v => v.vm_id === SELECTED_VM_ID);
    if (vm && vm.controller === 'HUMAN') {
      e.preventDefault();
      vcSendInput(vm.vm_id, { type: 'keyDown', key: e.key, code: e.code });
      vcSendInput(vm.vm_id, { type: 'keyUp', key: e.key, code: e.code });
      return;
    }
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault(); modal('Command palette', `<input id="global-search" placeholder="Search views…"><div id="search-results">${searchHtml()}</div>`);
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'n') {
    e.preventDefault(); navigate('workspace'); setTimeout(() => $('#prompt')?.focus(), 30);
  } else if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && $('#prompt')) {
    e.preventDefault(); $('#prompt-form')?.dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
  } else if (e.key === 'Escape') {
    closeModal();
  }
});

$('#modal').addEventListener('click', e => { if (e.target === $('#modal')) closeModal(); });

(async () => {
  try {
    await api('/api/state');
    // Optional hash route for deep links & deterministic screenshot verification
    if (location.hash && location.hash.length > 1) {
      const hp = new URLSearchParams(location.hash.slice(1));
      const v = hp.get('view');
      if (v && PAGES[v]) VIEW = v;
      if (hp.get('trace') === 'console') TRACE_MODE = 'console';
      if (hp.get('collapsed') === '1') $('#app')?.classList.add('collapsed-side');
      if (hp.get('tab')) TAB = hp.get('tab');
    }
    render();
    // Run real non-blocking Baymax resource & VM probe only if not already sampled
    if (!S?.resources || !S?.vm_caps) {
      setTimeout(() => api('/api/probe', {}).then(() => render()).catch(() => {}), 300);
    }
  } catch (err) {
    $('#content').innerHTML = `<div class="panel"><h3>Failed to connect to local OperynService</h3><p>${esc(err.message)}</p></div>`;
  }
})();
