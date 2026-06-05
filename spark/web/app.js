/* Spark dashboard — vanilla SPA, no build step. */
'use strict';

// --------------------------------------------------------------------------- //
// tiny helpers
// --------------------------------------------------------------------------- //
const $ = (sel, root = document) => root.querySelector(sel);
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') n.className = v;
    else if (k === 'html') n.innerHTML = v;
    else if (k.startsWith('on') && typeof v === 'function') n.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined) n.setAttribute(k, v);
  }
  for (const kid of kids.flat()) {
    if (kid == null) continue;
    n.appendChild(typeof kid === 'string' ? document.createTextNode(kid) : kid);
  }
  return n;
};
const fmtNum = (n) => (n == null ? '—' : Number(n).toLocaleString());
const esc = (s) => (s == null ? '' : String(s).replace(/[&<>"]/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])));

const STATE = { health: null, profile: null, currency: '₹' };

async function api(path, opts = {}) {
  const res = await fetch('/api' + path, {
    headers: opts.body && !(opts.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {},
    ...opts,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || (await res.json()).message || detail; } catch (e) {}
    throw new Error(detail);
  }
  return res.status === 204 ? null : res.json();
}
const j = (body) => ({ body: JSON.stringify(body) });

function toast(msg, isErr = false) {
  const t = $('#toast');
  t.textContent = msg;
  t.className = 'toast show' + (isErr ? ' err' : '');
  setTimeout(() => (t.className = 'toast'), 3200);
}
const cur = (n) => (n == null ? '—' : STATE.currency + Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 }));

// --------------------------------------------------------------------------- //
// navigation
// --------------------------------------------------------------------------- //
const VIEWS = [
  { id: 'briefing', icon: '◈', label: 'Daily Briefing', render: renderBriefing },
  { id: 'watchlist', icon: '◎', label: 'Watchlist', render: renderWatchlist },
  { id: 'tasks', icon: '✓', label: 'Tasks', render: renderTasks },
  { id: 'finance', icon: '₹', label: 'Finance', render: renderFinance },
  { id: 'health', icon: '♥', label: 'Health', render: renderHealth },
  { id: 'intake', icon: '⬆', label: 'Image Intake', render: renderIntake },
  { id: 'profile', icon: '☺', label: 'Profile & Onboarding', render: renderProfile },
  { id: 'approvals', icon: '⏻', label: 'Approvals', render: renderApprovals, badge: 'approvalsCount' },
  { id: 'privacy', icon: '⚿', label: 'Privacy & Consent', render: renderPrivacy },
];
let activeView = 'briefing';
const badges = {};

function buildNav() {
  const nav = $('#nav');
  nav.innerHTML = '';
  for (const v of VIEWS) {
    const item = el('div', { class: 'nav-item' + (v.id === activeView ? ' active' : ''),
      onclick: () => go(v.id) },
      el('span', { class: 'ico' }, v.icon), el('span', {}, v.label));
    if (v.badge && badges[v.badge]) item.appendChild(el('span', { class: 'nav-badge' }, String(badges[v.badge])));
    nav.appendChild(item);
  }
}
function go(id) { activeView = id; buildNav(); renderActive(); }
function renderActive() {
  const v = VIEWS.find((x) => x.id === activeView);
  const view = $('#view');
  view.innerHTML = '';
  view.appendChild(el('div', { class: 'loading' }, el('span', { class: 'spinner' }), ' Loading…'));
  Promise.resolve(v.render(view)).catch((e) => {
    view.innerHTML = '';
    view.appendChild(el('div', { class: 'notice danger' }, 'Error: ' + e.message));
  });
}

// --------------------------------------------------------------------------- //
// view: Daily Briefing
// --------------------------------------------------------------------------- //
async function renderBriefing(view) {
  const data = await api('/briefing/latest');
  view.innerHTML = '';
  view.appendChild(el('h2', {}, "Today's Briefing"));
  view.appendChild(el('div', { class: 'lede' },
    'Three layers — global context, your watchlists, and personal action — composed into one daily object.'));

  if (!data.briefing) {
    view.appendChild(el('div', { class: 'card' },
      el('div', { class: 'empty' }, 'No briefing yet.'),
      el('div', { style: 'text-align:center' },
        el('button', { class: 'btn btn-primary', onclick: runBriefing }, '⚡ Run your first briefing'))));
    return;
  }
  const b = data.briefing.payload;
  // narrative card
  view.appendChild(el('div', { class: 'card' },
    el('h3', {}, 'Executive brief', capTag(b.capabilities && b.capabilities.llm ? 'live' : 'sample',
      b.capabilities && b.capabilities.llm ? 'AI-written' : 'offline synth')),
    el('div', { class: 'narrative', html: esc(b.narrative).replace(/\n/g, '<br>') }),
    el('div', { class: 'faint', style: 'margin-top:12px' }, 'Profile: ' + esc(b.profile_summary || '—'))));

  // LAYER 1
  layerHead(view, 1, 'Global context — world, business, markets');
  const gc = b.layers.global_context || {};
  view.appendChild(el('div', { class: 'grid grid-2' },
    cardHeadlines(gc), cardMarkets(gc)));

  // LAYER 2
  layerHead(view, 2, 'Your watchlists — competitors, employers, launches, holdings');
  const w = b.layers.watchlist || {};
  view.appendChild(el('div', { class: 'grid grid-2' },
    cardJobs(w), cardLaunches(w)));

  // LAYER 3
  layerHead(view, 3, 'Personal action — tasks, finance, health, routines');
  const pa = b.layers.personal_action || {};
  view.appendChild(el('div', { class: 'grid grid-2' },
    cardWorkspace(pa.workspace || {}), cardRoutines(pa.routines || {})));
  view.appendChild(el('div', { class: 'grid grid-2', style: 'margin-top:18px' },
    cardFinanceBrief(pa.finance || {}), cardHealthBrief(pa.health || {})));

  // approvals teaser
  const appr = b.approvals || [];
  if (appr.length) {
    view.appendChild(el('div', { class: 'notice info', style: 'margin-top:22px' },
      `${appr.length} proposed action(s) are waiting in Approvals — nothing is sent or scheduled without your go-ahead.`));
  }
}

function layerHead(view, num, title) {
  view.appendChild(el('div', { class: 'layer-head' },
    el('div', { class: 'num' }, String(num)), el('h3', {}, title)));
}
function capTag(kind, label) {
  return el('span', { class: 'tag ' + (kind === 'live' ? 'tag-live' : 'tag-sample') }, label);
}
function cardHeadlines(gc) {
  const c = el('div', { class: 'card' },
    el('h3', {}, 'Headlines', capTag(gc.headlines_live ? 'live' : 'sample', gc.headlines_live ? 'live' : 'sample')));
  const items = gc.headlines || [];
  if (!items.length) c.appendChild(el('div', { class: 'empty' }, 'No headlines.'));
  items.slice(0, 5).forEach((h) => c.appendChild(el('div', { class: 'row' },
    el('div', { class: 'r-main' },
      el('div', { class: 'r-title' }, h.title || '—'),
      el('div', { class: 'r-sub' }, (h.source || '') + (h.summary ? ' · ' + h.summary : ''))))));
  if (!gc.headlines_live && gc.headlines_note) c.appendChild(el('div', { class: 'faint', style: 'margin-top:10px' }, gc.headlines_note));
  return c;
}
function cardMarkets(gc) {
  const c = el('div', { class: 'card' },
    el('h3', {}, 'Markets', capTag(gc.markets_live ? 'live' : 'sample', gc.markets_live ? 'live' : 'sample')));
  (gc.markets || []).slice(0, 6).forEach((m) => {
    const up = (m.change_pct || 0) >= 0;
    c.appendChild(el('div', { class: 'row' },
      el('div', { class: 'r-main' }, el('div', { class: 'r-title' }, m.symbol)),
      el('div', { class: 'r-meta' },
        m.price == null ? 'n/a' : fmtNum(m.price),
        m.change_pct == null ? '' : ' ',
        m.change_pct == null ? '' : el('span', { class: 'delta ' + (up ? 'up' : 'down') },
          (up ? '▲ ' : '▼ ') + Math.abs(m.change_pct) + '%'))));
  });
  if (!gc.markets_live && gc.markets_note) c.appendChild(el('div', { class: 'faint', style: 'margin-top:10px' }, gc.markets_note));
  return c;
}
function cardJobs(w) {
  const c = el('div', { class: 'card' },
    el('h3', {}, 'Roles & employers', capTag(w.jobs_live ? 'live' : 'sample', w.jobs_live ? 'live' : 'sample')));
  const items = w.jobs || [];
  if (!items.length) c.appendChild(el('div', { class: 'empty' }, 'Add employers/roles to your watchlist.'));
  items.slice(0, 5).forEach((jb) => c.appendChild(el('div', { class: 'row' },
    el('div', { class: 'r-main' },
      el('div', { class: 'r-title' }, jb.title || '—'),
      el('div', { class: 'r-sub' }, [jb.company, jb.location, jb.watch_label].filter(Boolean).join(' · '))))));
  return c;
}
function cardLaunches(w) {
  const c = el('div', { class: 'card' },
    el('h3', {}, 'Launches & competitors', capTag(w.launches_live ? 'live' : 'sample', w.launches_live ? 'live' : 'sample')));
  const items = w.launches || [];
  if (!items.length) c.appendChild(el('div', { class: 'empty' }, 'Add a launch category to watch.'));
  items.slice(0, 5).forEach((p) => c.appendChild(el('div', { class: 'row' },
    el('div', { class: 'r-main' },
      el('div', { class: 'r-title' }, p.name || '—'),
      el('div', { class: 'r-sub' }, p.tagline || '')),
    el('div', { class: 'r-meta' }, p.votes ? '▲ ' + p.votes : ''))));
  return c;
}
function cardWorkspace(ws) {
  const c = el('div', { class: 'card' }, el('h3', {}, 'What matters today'));
  (ws.today || []).slice(0, 6).forEach((t) => c.appendChild(el('div', { class: 'row' },
    el('div', { class: 'r-main' }, el('div', { class: 'r-title' }, t.title),
      el('div', { class: 'r-sub' }, 'P' + t.priority + (t.due_date ? ' · due ' + t.due_date : ''))),
    el('div', { class: 'r-meta' }, t.effort_min ? t.effort_min + 'm' : ''))));
  if (!(ws.today || []).length) c.appendChild(el('div', { class: 'empty' }, 'No tasks. Nice.'));
  if (ws.batch_hint) c.appendChild(el('div', { class: 'faint', style: 'margin-top:10px' }, '💡 ' + ws.batch_hint));
  return c;
}
function cardRoutines(r) {
  const c = el('div', { class: 'card' }, el('h3', {}, 'Suggested day shape',
    el('span', { class: 'tag tag-sample' }, r.chronotype || '')));
  (r.blocks || []).forEach((bl) => c.appendChild(el('div', { class: 'row' },
    el('div', { class: 'r-main' }, el('div', { class: 'r-title' }, bl.label),
      el('div', { class: 'r-sub' }, bl.type)),
    el('div', { class: 'r-meta' }, bl.start + ' · ' + bl.minutes + 'm'))));
  if (r.advice) c.appendChild(el('div', { class: 'faint', style: 'margin-top:10px' }, '🧭 ' + r.advice));
  return c;
}
function cardFinanceBrief(f) {
  const c = el('div', { class: 'card' }, el('h3', {}, 'Finance — planning only'));
  c.appendChild(el('div', { class: 'metric' },
    el('div', { class: 'big' }, cur(f.spending_30d_total)), el('div', { class: 'muted' }, 'spent / 30d')));
  const sc = (f.scenarios || {}).sip_10y;
  if (sc) c.appendChild(el('div', { class: 'row' },
    el('div', { class: 'r-main' }, el('div', { class: 'r-title' }, `Illustrative SIP ${cur(sc.monthly)}/mo · 10y`),
      el('div', { class: 'r-sub' }, `assumes ${sc.assumed_annual_rate_pct}% (${sc.risk_band})`)),
    el('div', { class: 'r-meta' }, '→ ' + cur(sc.projected_value))));
  if (f.runway && f.runway.months != null) c.appendChild(el('div', { class: 'faint', style: 'margin-top:8px' },
    `Runway ≈ ${f.runway.months} months at current spend.`));
  if (f.disclaimer) c.appendChild(el('div', { class: 'notice', style: 'margin-top:12px' }, f.disclaimer));
  return c;
}
function cardHealthBrief(h) {
  const c = el('div', { class: 'card' }, el('h3', {}, 'Health — awareness only'));
  c.appendChild(el('div', { class: 'metric' },
    el('div', { class: 'big' }, fmtNum(h.calories_today || 0)), el('div', { class: 'muted' }, 'kcal today'),
    el('div', { class: 'pill' }, (h.protein_today_g || 0) + 'g protein')));
  if (h.nudge) c.appendChild(el('div', { class: 'faint', style: 'margin-top:10px' }, '🌱 ' + h.nudge));
  if (h.disclaimer) c.appendChild(el('div', { class: 'notice', style: 'margin-top:12px' }, h.disclaimer));
  return c;
}

async function runBriefing() {
  const btn = $('#run-briefing');
  const prev = btn.textContent; btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Running agents…';
  try {
    const res = await api('/briefing/run', { method: 'POST' });
    toast('Briefing composed (' + (res.trace ? res.trace.length : 0) + ' steps).');
    await refreshBadges();
    if (activeView === 'briefing') renderActive(); else go('briefing');
  } catch (e) { toast('Failed: ' + e.message, true); }
  finally { btn.disabled = false; btn.textContent = prev; }
}

// --------------------------------------------------------------------------- //
// view: Watchlist
// --------------------------------------------------------------------------- //
async function renderWatchlist(view) {
  const data = await api('/watchlist');
  view.innerHTML = '';
  view.appendChild(el('h2', {}, 'Watchlist — concepts you enable'));
  view.appendChild(el('div', { class: 'lede' },
    'One engine powers founder-mode and job-seeker-mode. Add topics, employers, competitors, holdings and launch categories.'));

  // add form
  const kind = el('select', {}, ...['topic', 'employer', 'competitor', 'role', 'holding', 'launch_category']
    .map((k) => el('option', { value: k }, k)));
  const label = el('input', { placeholder: 'Label (e.g. "Anthropic", "AI agents")' });
  const cfg = el('input', { placeholder: 'optional config: ticker=RELIANCE.NS  OR  greenhouse=stripe  OR  lever=notion' });
  const addBtn = el('button', { class: 'btn btn-primary', onclick: async () => {
    if (!label.value.trim()) return toast('Label required', true);
    const config = parseKV(cfg.value);
    try {
      await api('/watchlist', { method: 'POST', ...j({ kind: kind.value, label: label.value.trim(), config }) });
      toast('Added.'); renderActive();
    } catch (e) { toast(e.message, true); }
  } }, '+ Add');

  view.appendChild(el('div', { class: 'card' },
    el('h3', {}, 'Add a watch item'),
    el('div', { class: 'form-row' },
      el('div', { class: 'field' }, el('label', {}, 'Kind'), kind),
      el('div', { class: 'field', style: 'flex:2' }, el('label', {}, 'Label'), label)),
    el('div', { class: 'field' }, el('label', {}, 'Config (key=value, space-separated)'), cfg),
    el('div', { class: 'section-actions' }, addBtn)));

  // grouped list
  const byKind = {};
  (data.items || []).forEach((it) => (byKind[it.kind] ||= []).push(it));
  const grid = el('div', { class: 'grid grid-2', style: 'margin-top:18px' });
  Object.entries(byKind).forEach(([k, items]) => {
    const c = el('div', { class: 'card' }, el('h3', {}, k.replace('_', ' ')));
    items.forEach((it) => c.appendChild(el('div', { class: 'row' },
      el('div', { class: 'r-main' }, el('div', { class: 'r-title' }, it.label),
        el('div', { class: 'r-sub' }, Object.keys(it.config || {}).length ? JSON.stringify(it.config) : '—')),
      el('button', { class: 'btn btn-sm btn-danger', onclick: async () => {
        await api('/watchlist/' + it.id, { method: 'DELETE' }); toast('Removed'); renderActive();
      } }, 'Remove'))));
    grid.appendChild(c);
  });
  if (!(data.items || []).length) grid.appendChild(el('div', { class: 'card' }, el('div', { class: 'empty' }, 'No watch items yet.')));
  view.appendChild(grid);
}
function parseKV(s) {
  const out = {};
  (s || '').trim().split(/\s+/).filter(Boolean).forEach((tok) => {
    const [k, ...rest] = tok.split('=');
    if (k && rest.length) out[k] = rest.join('=');
  });
  return out;
}

// --------------------------------------------------------------------------- //
// view: Tasks
// --------------------------------------------------------------------------- //
async function renderTasks(view) {
  const data = await api('/tasks');
  view.innerHTML = '';
  view.appendChild(el('h2', {}, 'Tasks'));
  view.appendChild(el('div', { class: 'lede' }, 'Your sovereign task list — the workspace agent ranks these into "what matters today".'));

  const title = el('input', { placeholder: 'New task…' });
  const pri = el('select', {}, ...[1, 2, 3, 4, 5].map((p) => el('option', { value: p }, 'P' + p)));
  pri.value = 3;
  const due = el('input', { type: 'date' });
  const eff = el('input', { type: 'number', placeholder: 'min', style: 'max-width:90px' });
  const add = el('button', { class: 'btn btn-primary', onclick: async () => {
    if (!title.value.trim()) return;
    await api('/tasks', { method: 'POST', ...j({ title: title.value.trim(), priority: +pri.value,
      due_date: due.value || null, effort_min: eff.value ? +eff.value : null }) });
    toast('Added'); renderActive();
  } }, '+ Add');
  view.appendChild(el('div', { class: 'card' }, el('h3', {}, 'Add task'),
    el('div', { class: 'form-row' },
      el('div', { class: 'field', style: 'flex:3' }, el('label', {}, 'Title'), title),
      el('div', { class: 'field' }, el('label', {}, 'Priority'), pri),
      el('div', { class: 'field' }, el('label', {}, 'Due'), due),
      el('div', { class: 'field' }, el('label', {}, 'Effort'), eff)),
    el('div', { class: 'section-actions' }, add)));

  const card = el('div', { class: 'card', style: 'margin-top:18px' }, el('h3', {}, 'All tasks'));
  (data.tasks || []).forEach((t) => {
    const done = t.status === 'done';
    card.appendChild(el('div', { class: 'row' },
      el('button', { class: 'btn btn-sm ' + (done ? 'btn-good' : 'btn-ghost'),
        onclick: async () => { await api('/tasks/' + t.id, { method: 'PATCH', ...j({ status: done ? 'open' : 'done' }) }); renderActive(); } },
        done ? '✓' : '○'),
      el('div', { class: 'r-main' },
        el('div', { class: 'r-title', style: done ? 'text-decoration:line-through;opacity:.5' : '' }, t.title),
        el('div', { class: 'r-sub' }, 'P' + t.priority + (t.due_date ? ' · due ' + t.due_date : '') + (t.effort_min ? ' · ' + t.effort_min + 'm' : ''))),
      el('span', { class: 'pill' }, t.status)));
  });
  if (!(data.tasks || []).length) card.appendChild(el('div', { class: 'empty' }, 'No tasks yet.'));
  view.appendChild(card);
}

// --------------------------------------------------------------------------- //
// view: Finance
// --------------------------------------------------------------------------- //
async function renderFinance(view) {
  const [tx, hold] = await Promise.all([api('/transactions'), api('/holdings')]);
  view.innerHTML = '';
  view.appendChild(el('h2', {}, 'Finance — planning & scenarios'));
  view.appendChild(el('div', { class: 'lede' }, 'Education and illustration only. Trading is kept in a separate, explicitly high-risk bucket.'));
  view.appendChild(el('div', { class: 'notice', style: 'margin-bottom:18px' },
    'Not investment advice. Projections assume a fixed rate and are not predictions; market returns are not fixed or predictable.'));

  view.appendChild(el('div', { class: 'grid grid-2' }, financeCalc(), holdingsCard(hold.holdings || [])));
  view.appendChild(el('div', { class: 'card', style: 'margin-top:18px' }, txCard(tx.transactions || [])));
}

function financeCalc() {
  const out = el('div', { class: 'narrative', style: 'margin-top:14px' });
  const monthly = el('input', { type: 'number', value: 10000 });
  const rate = el('input', { type: 'number', value: 10 });
  const years = el('input', { type: 'number', value: 10 });
  const kind = el('select', {}, ...[['sip', 'SIP future value'], ['goal_sip', 'SIP needed for goal'],
    ['swp', 'SWP drawdown'], ['lumpsum', 'Lumpsum growth'], ['bond_current', 'Bond current yield']]
    .map(([v, l]) => el('option', { value: v }, l)));
  const extra = el('input', { type: 'number', value: 1000000, placeholder: 'target/corpus/principal/price' });
  const run = el('button', { class: 'btn btn-primary', onclick: async () => {
    const body = { kind: kind.value, monthly: +monthly.value, annual_rate_pct: +rate.value, years: +years.value,
      target: +extra.value, corpus: +extra.value, principal: +extra.value, withdrawal: +monthly.value,
      price: +extra.value, face_value: +extra.value, coupon_rate_pct: +rate.value };
    try {
      const r = await api('/finance/calculate', { method: 'POST', ...j(body) });
      out.innerHTML = '<strong>Result</strong><br>' + Object.entries(r.result)
        .filter(([k]) => k !== 'schedule').map(([k, v]) => `${k}: ${typeof v === 'number' ? v.toLocaleString() : v}`).join('<br>');
    } catch (e) { toast(e.message, true); }
  } }, 'Calculate');
  return el('div', { class: 'card' }, el('h3', {}, 'Scenario calculator'),
    el('div', { class: 'field' }, el('label', {}, 'Calculator'), kind),
    el('div', { class: 'form-row' },
      el('div', { class: 'field' }, el('label', {}, 'Monthly / withdrawal'), monthly),
      el('div', { class: 'field' }, el('label', {}, 'Rate % p.a.'), rate),
      el('div', { class: 'field' }, el('label', {}, 'Years'), years)),
    el('div', { class: 'field' }, el('label', {}, 'Target / corpus / principal / price'), extra),
    el('div', { class: 'section-actions' }, run), out);
}
function holdingsCard(holdings) {
  const c = el('div', { class: 'card' }, el('h3', {}, 'Holdings'));
  const at = el('select', {}, ...['equity', 'etf', 'mutual_fund', 'gold', 'bond', 'cash'].map((x) => el('option', {}, x)));
  const label = el('input', { placeholder: 'Label' });
  const ticker = el('input', { placeholder: 'Ticker (optional)' });
  const units = el('input', { type: 'number', placeholder: 'Units' });
  const price = el('input', { type: 'number', placeholder: 'Avg price' });
  c.appendChild(el('div', { class: 'form-row', style: 'margin-bottom:10px' },
    el('div', { class: 'field' }, at), el('div', { class: 'field' }, label),
    el('div', { class: 'field' }, ticker)));
  c.appendChild(el('div', { class: 'form-row' },
    el('div', { class: 'field' }, units), el('div', { class: 'field' }, price),
    el('div', { class: 'field' }, el('button', { class: 'btn btn-primary', onclick: async () => {
      try {
        await api('/holdings', { method: 'POST', ...j({ asset_type: at.value, label: label.value || ticker.value,
          ticker: ticker.value || null, units: +units.value || 0, avg_price: +price.value || 0 }) });
        toast('Added'); renderActive();
      } catch (e) { toast(e.message, true); }
    } }, '+ Add'))));
  holdings.forEach((h) => c.appendChild(el('div', { class: 'row' },
    el('div', { class: 'r-main' }, el('div', { class: 'r-title' }, h.label),
      el('div', { class: 'r-sub' }, h.asset_type + (h.ticker ? ' · ' + h.ticker : ''))),
    el('div', { class: 'r-meta' }, cur(h.units * h.avg_price)))));
  if (!holdings.length) c.appendChild(el('div', { class: 'empty' }, 'No holdings.'));
  return c;
}
function txCard(txs) {
  const wrap = el('div', {});
  wrap.appendChild(el('h3', {}, 'Recent spending'));
  const m = el('input', { placeholder: 'Merchant' });
  const cat = el('input', { placeholder: 'Category', value: 'food' });
  const amt = el('input', { type: 'number', placeholder: 'Amount' });
  wrap.appendChild(el('div', { class: 'form-row', style: 'margin-bottom:12px' },
    el('div', { class: 'field' }, m), el('div', { class: 'field' }, cat),
    el('div', { class: 'field' }, amt),
    el('div', { class: 'field' }, el('button', { class: 'btn btn-primary', onclick: async () => {
      try {
        await api('/transactions', { method: 'POST', ...j({ merchant: m.value, category: cat.value || 'uncategorised', amount: +amt.value || 0 }) });
        toast('Added'); renderActive();
      } catch (e) { toast(e.message, true); }
    } }, '+ Add'))));
  const t = el('table', {}, el('thead', {}, el('tr', {},
    el('th', {}, 'Date'), el('th', {}, 'Merchant'), el('th', {}, 'Category'), el('th', {}, 'Amount'), el('th', {}, 'Src'))));
  const tb = el('tbody', {});
  txs.forEach((x) => tb.appendChild(el('tr', {},
    el('td', {}, x.occurred_on), el('td', {}, x.merchant || '—'), el('td', {}, el('span', { class: 'pill' }, x.category)),
    el('td', {}, cur(x.amount)), el('td', {}, el('span', { class: 'faint' }, x.source === 'receipt_ocr' ? '📷' : '✎')))));
  t.appendChild(tb);
  wrap.appendChild(txs.length ? t : el('div', { class: 'empty' }, 'No transactions.'));
  return wrap;
}

// --------------------------------------------------------------------------- //
// view: Health
// --------------------------------------------------------------------------- //
async function renderHealth(view) {
  const data = await api('/health-logs');
  view.innerHTML = '';
  view.appendChild(el('h2', {}, 'Health & nutrition'));
  view.appendChild(el('div', { class: 'lede' }, 'Awareness, not diagnosis. Every entry is editable and shows a confidence score.'));

  const food = el('input', { placeholder: 'Food item' });
  const cals = el('input', { type: 'number', placeholder: 'kcal' });
  const prot = el('input', { type: 'number', placeholder: 'protein g' });
  view.appendChild(el('div', { class: 'card' }, el('h3', {}, 'Log a meal manually'),
    el('div', { class: 'form-row' },
      el('div', { class: 'field', style: 'flex:2' }, food),
      el('div', { class: 'field' }, cals), el('div', { class: 'field' }, prot),
      el('div', { class: 'field' }, el('button', { class: 'btn btn-primary', onclick: async () => {
        if (!food.value.trim()) return;
        try {
          await api('/health-logs', { method: 'POST', ...j({ food_item: food.value.trim(),
            calories: cals.value ? +cals.value : null, protein_g: prot.value ? +prot.value : null }) });
          toast('Logged'); renderActive();
        } catch (e) { toast(e.message, true); }
      } }, '+ Log'))),
    el('div', { class: 'faint' }, 'Tip: use Image Intake to log from a photo (grounded against USDA data).')));

  const card = el('div', { class: 'card', style: 'margin-top:18px' }, el('h3', {}, 'Recent logs'));
  (data.logs || []).forEach((l) => {
    const conf = l.confidence == null ? null : Math.round(l.confidence * 100);
    card.appendChild(el('div', { class: 'row' },
      el('div', { class: 'r-main' }, el('div', { class: 'r-title' }, l.food_item || '—'),
        el('div', { class: 'r-sub' }, [l.portion, (l.calories || 0) + ' kcal', (l.protein_g || 0) + 'g P',
          conf != null ? conf + '% conf' : ''].filter(Boolean).join(' · '))),
      l.source === 'photo' ? el('span', { class: 'pill' }, '📷') : el('span', { class: 'faint' }, ''),
      conf != null && conf < 60 ? el('span', { class: 'tag tag-warn' }, 'review') : null));
  });
  if (!(data.logs || []).length) card.appendChild(el('div', { class: 'empty' }, 'No logs yet.'));
  view.appendChild(card);
}

// --------------------------------------------------------------------------- //
// view: Image Intake
// --------------------------------------------------------------------------- //
async function renderIntake(view) {
  view.innerHTML = '';
  view.appendChild(el('h2', {}, 'Image intake'));
  view.appendChild(el('div', { class: 'lede' }, 'Snap a receipt → structured expense. Snap a meal → grounded nutrition. Both stay fully editable.'));
  if (!STATE.health.capabilities.ocr) {
    view.appendChild(el('div', { class: 'notice', style: 'margin-bottom:18px' },
      'No vision provider configured — uploads still work, but fields come back blank for you to fill. Add OPENAI_API_KEY or Azure Document Intelligence for auto-extraction.'));
  }
  view.appendChild(el('div', { class: 'grid grid-2' },
    uploadCard('Receipt → expense', '/intake/receipt', 'receipt', renderReceiptResult),
    uploadCard('Meal → nutrition', '/intake/meal', 'meal', renderMealResult)));
}
function uploadCard(title, endpoint, kind, renderResult) {
  const result = el('div', { style: 'margin-top:14px' });
  const fileInput = el('input', { type: 'file', accept: 'image/*', style: 'display:none' });
  const dz = el('div', { class: 'dropzone', onclick: () => fileInput.click() },
    '📷 Click to choose a ' + kind + ' photo');
  fileInput.addEventListener('change', async () => {
    const f = fileInput.files[0]; if (!f) return;
    dz.innerHTML = ''; dz.appendChild(el('span', { class: 'spinner' })); dz.appendChild(document.createTextNode(' Extracting…'));
    const fd = new FormData(); fd.append('file', f);
    try {
      const res = await fetch('/api' + endpoint, { method: 'POST', body: fd });
      const data = await res.json();
      if (!res.ok) { dz.textContent = '📷 Click to choose a ' + kind + ' photo';
        return result.replaceChildren(el('div', { class: 'notice danger' }, data.message || data.detail || 'Failed. Did you enable the data category?')); }
      dz.textContent = '📷 Upload another ' + kind;
      result.replaceChildren(renderResult(data));
      toast('Extracted from ' + kind + '.');
    } catch (e) { dz.textContent = '📷 Click to choose a ' + kind + ' photo'; toast(e.message, true); }
  });
  return el('div', { class: 'card' }, el('h3', {}, title), dz, fileInput, result);
}
function renderReceiptResult(data) {
  const ex = data.extracted || {};
  return el('div', {},
    data.needs_review ? el('div', { class: 'notice', style: 'margin-bottom:12px' }, 'Low confidence — please verify the amount/merchant in Finance.') : null,
    kvRows({ Merchant: ex.merchant, Amount: cur(ex.amount), Category: ex.category,
      Date: ex.occurred_on, Confidence: ex.confidence != null ? Math.round(ex.confidence * 100) + '%' : '—',
      Source: ex.source }),
    el('div', { class: 'faint', style: 'margin-top:8px' }, 'Saved to your spending ledger (editable in Finance).'));
}
function renderMealResult(data) {
  const ex = data.extracted || {};
  return el('div', {},
    data.needs_review ? el('div', { class: 'notice', style: 'margin-bottom:12px' }, 'Estimate — correct portion/ingredients in Health.') : null,
    kvRows({ Food: ex.food_item, Portion: ex.portion, Calories: ex.calories,
      Protein: ex.protein_g != null ? ex.protein_g + 'g' : '—',
      'Grounded by': ex.grounded_by, Confidence: ex.confidence != null ? Math.round(ex.confidence * 100) + '%' : '—' }),
    data.note ? el('div', { class: 'faint', style: 'margin-top:8px' }, data.note) : null);
}
function kvRows(obj) {
  const wrap = el('div', {});
  Object.entries(obj).forEach(([k, v]) => wrap.appendChild(el('div', { class: 'row' },
    el('div', { class: 'r-main' }, el('div', { class: 'r-sub' }, k)),
    el('div', { class: 'r-meta' }, v == null || v === '' ? '—' : String(v)))));
  return wrap;
}

// --------------------------------------------------------------------------- //
// view: Profile & Onboarding
// --------------------------------------------------------------------------- //
async function renderProfile(view) {
  const [prof, inst] = await Promise.all([api('/profile'), api('/onboarding/instruments')]);
  STATE.profile = prof.profile;
  view.innerHTML = '';
  view.appendChild(el('h2', {}, 'Profile & onboarding'));
  view.appendChild(el('div', { class: 'lede' }, 'Short, opt-in preference modelling — never diagnosis. Separates work-style, energy, well-being and risk comfort.'));

  // profile summary
  const p = prof.profile || {};
  const traitsWrap = el('div', {});
  (prof.traits || []).forEach((t) => traitsWrap.appendChild(
    el('span', { class: 'pill' }, `${t.trait}: ${t.band || t.value}`)));
  view.appendChild(el('div', { class: 'card' }, el('h3', {}, 'Your model'),
    el('div', { class: 'narrative' }, p.summary || 'No profile yet.'),
    el('div', { style: 'margin-top:12px' }, traitsWrap)));

  // editable identity
  const name = el('input', { value: prof.user.name || '' });
  const email = el('input', { value: prof.user.email || '' });
  view.appendChild(el('div', { class: 'card', style: 'margin-top:18px' }, el('h3', {}, 'Identity'),
    el('div', { class: 'form-row' },
      el('div', { class: 'field' }, el('label', {}, 'Name'), name),
      el('div', { class: 'field' }, el('label', {}, 'Email'), email),
      el('div', { class: 'field' }, el('label', {}, ' '),
        el('button', { class: 'btn btn-primary', onclick: async () => {
          await api('/profile', { method: 'POST', ...j({ name: name.value, email: email.value }) });
          toast('Saved'); loadHeader();
        } }, 'Save')))));

  // questionnaires
  (inst.instruments || []).forEach((q) => view.appendChild(questionnaireCard(q)));
}
function questionnaireCard(q) {
  const answers = {};
  const card = el('div', { class: 'card', style: 'margin-top:18px' });
  card.appendChild(el('h3', {}, q.title, q.optional ? el('span', { class: 'tag tag-sample' }, 'optional') : null));
  card.appendChild(el('div', { class: 'faint', style: 'margin-bottom:6px' }, q.intro || ''));
  q.items.forEach((item) => {
    const qi = el('div', { class: 'q-item' }, el('div', { class: 'q-text' }, item.text));
    const scale = el('div', { class: 'scale' });
    for (let v = q.scale.min; v <= q.scale.max; v++) {
      const btn = el('button', { onclick: () => {
        answers[item.id] = v;
        [...scale.children].forEach((c) => c.classList.remove('sel'));
        btn.classList.add('sel');
      } }, String(v));
      scale.appendChild(btn);
    }
    qi.appendChild(scale);
    qi.appendChild(el('div', { class: 'scale-labels' },
      el('span', {}, q.scale.labels[0]), el('span', {}, q.scale.labels[1])));
    card.appendChild(qi);
  });
  card.appendChild(el('div', { class: 'section-actions' },
    el('button', { class: 'btn btn-primary', onclick: async () => {
      try {
        const r = await api('/onboarding/' + q.id, { method: 'POST', ...j({ answers }) });
        toast('Scored: ' + Object.entries(r.scored).map(([k, v]) => `${k}=${v.band || v.value}`).join(', '));
        renderActive();
      } catch (e) { toast(e.message, true); }
    } }, 'Save & score')));
  return card;
}

// --------------------------------------------------------------------------- //
// view: Approvals
// --------------------------------------------------------------------------- //
async function renderApprovals(view) {
  const data = await api('/approvals');
  view.innerHTML = '';
  view.appendChild(el('h2', {}, 'Approval queue'));
  view.appendChild(el('div', { class: 'lede' }, 'Nothing outward-facing — email, calendar, finance actions — runs without your explicit go-ahead.'));
  const card = el('div', { class: 'card' }, el('h3', {}, 'Pending'));
  (data.approvals || []).forEach((a) => card.appendChild(el('div', { class: 'row' },
    el('div', { class: 'r-main' }, el('div', { class: 'r-title' }, a.summary),
      el('div', { class: 'r-sub' }, a.action_type)),
    el('button', { class: 'btn btn-sm btn-good', onclick: () => resolveApproval(a.id, 'approved') }, 'Approve'),
    el('button', { class: 'btn btn-sm btn-danger', onclick: () => resolveApproval(a.id, 'rejected') }, 'Reject'))));
  if (!(data.approvals || []).length) card.appendChild(el('div', { class: 'empty' }, 'Nothing pending. ✨'));
  view.appendChild(card);
}
async function resolveApproval(id, status) {
  try {
    const r = await api('/approvals/' + id + '/resolve', { method: 'POST', ...j({ status }) });
    toast(status === 'approved' ? ('Approved · ' + (r.status || '')) : 'Rejected');
    await refreshBadges(); renderActive();
  } catch (e) { toast(e.message, true); }
}

// --------------------------------------------------------------------------- //
// view: Privacy
// --------------------------------------------------------------------------- //
async function renderPrivacy(view) {
  const data = await api('/privacy');
  view.innerHTML = '';
  view.appendChild(el('h2', {}, 'Privacy & consent'));
  view.appendChild(el('div', { class: 'lede' }, 'Privacy is part of the architecture, not an afterthought. Local-first, consent-gated, fully erasable.'));

  // principles
  const pc = el('div', { class: 'card' }, el('h3', {}, 'How Spark handles your data'));
  (data.notice.principles || []).forEach((pr) => pc.appendChild(el('div', { class: 'row' },
    el('div', { class: 'r-main' }, el('div', { class: 'r-title', style: 'font-weight:400' }, '• ' + pr)))));
  pc.appendChild(el('div', { class: 'faint', style: 'margin-top:10px' },
    'Frameworks considered: ' + (data.notice.frameworks_considered || []).join(' · ')));
  view.appendChild(pc);

  // consents
  const cc = el('div', { class: 'card', style: 'margin-top:18px' }, el('h3', {}, 'Data categories & consent'));
  (data.consents || []).forEach((c) => {
    const toggle = el('div', { class: 'toggle' + (c.granted ? ' on' : ''), onclick: async () => {
      await api('/consents', { method: 'POST', ...j({ category: c.category, granted: !c.granted }) });
      toast((c.granted ? 'Revoked ' : 'Granted ') + c.category); renderActive();
    } });
    cc.appendChild(el('div', { class: 'consent-row' }, toggle,
      el('div', { class: 'c-main' }, el('div', { class: 'r-title' }, c.category),
        el('div', { class: 'r-sub' }, c.purpose || ''))));
  });
  view.appendChild(cc);

  // erasure
  const ec = el('div', { class: 'card', style: 'margin-top:18px' }, el('h3', {}, 'Right to erasure'));
  ec.appendChild(el('div', { class: 'notice danger', style: 'margin-bottom:12px' },
    'Permanently deletes all rows in a category and logs the purge. This cannot be undone.'));
  const sel = el('select', {}, ...(data.notice.erasable_categories || []).map((c) => el('option', {}, c)));
  ec.appendChild(el('div', { class: 'form-row' },
    el('div', { class: 'field' }, sel),
    el('div', { class: 'field' }, el('button', { class: 'btn btn-danger', onclick: async () => {
      if (!confirm('Erase all "' + sel.value + '" data? This cannot be undone.')) return;
      const r = await api('/privacy/erase', { method: 'POST', ...j({ category: sel.value }) });
      toast('Erased ' + r.deleted_rows + ' rows from ' + r.category); renderActive();
    } }, 'Erase category'))));
  view.appendChild(ec);

  // audit
  const ac = el('div', { class: 'card', style: 'margin-top:18px' }, el('h3', {}, 'Recent audit log'));
  const trace = el('div', { class: 'trace' });
  (data.audit_tail || []).forEach((a) => trace.appendChild(
    document.createTextNode(`${a.created_at}  ${a.event_type}  ${a.category || ''}  ${a.detail || ''}\n`)));
  ac.appendChild((data.audit_tail || []).length ? trace : el('div', { class: 'empty' }, 'No audit events yet.'));
  view.appendChild(ac);
}

// --------------------------------------------------------------------------- //
// header / capabilities / boot
// --------------------------------------------------------------------------- //
async function loadHeader() {
  const prof = await api('/profile');
  $('#greeting').textContent = greet(prof.user.name || 'there');
  STATE.profile = prof.profile;
}
function greet(name) {
  const h = new Date().getHours();
  const part = h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
  return `${part}, ${name}.`;
}
function renderCapBanner() {
  const caps = STATE.health.capabilities;
  STATE.currency = STATE.health.currency_symbol || '₹';
  const banner = $('#cap-banner'); banner.innerHTML = '';
  const live = Object.entries(caps).filter(([, v]) => v).map(([k]) => k);
  const sample = Object.entries(caps).filter(([, v]) => !v).map(([k]) => k);
  banner.appendChild(el('div', {}, el('strong', {}, live.length + ' live'), ' · ' + sample.length + ' on sample data'));
  const mini = $('#cap-mini'); mini.innerHTML = '';
  mini.appendChild(el('div', {}, 'Integrations'));
  live.forEach((k) => mini.appendChild(el('span', { class: 'cap-pill cap-live' }, k)));
  sample.forEach((k) => mini.appendChild(el('span', { class: 'cap-pill cap-sample' }, k)));
  $('#version').textContent = STATE.health.product + ' v' + STATE.health.version;
}
async function refreshBadges() {
  try { const a = await api('/approvals'); badges.approvalsCount = (a.approvals || []).length; buildNav(); } catch (e) {}
}

async function boot() {
  $('#today-date').textContent = new Date().toLocaleDateString(undefined,
    { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
  $('#run-briefing').addEventListener('click', runBriefing);
  try {
    STATE.health = await api('/health');
    renderCapBanner();
    await loadHeader();
    await refreshBadges();
  } catch (e) {
    $('#greeting').textContent = 'Spark';
    toast('API not reachable: ' + e.message, true);
  }
  buildNav();
  renderActive();
}
boot();
