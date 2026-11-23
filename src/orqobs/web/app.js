(() => {
  // I18N lo inyecta la app (web/i18n.json); acá no hay datos de ejemplo: todo viene de snapshot().
  const dict = window.__I18N;
  const prefs = { lang: 'es', privacy: false, compact: false, closed: false, pin: false };
  const t = (k, vars) => (dict[prefs.lang][k] ?? dict.es[k] ?? k)
    .replace(/\{(\w+)\}/g, (_, n) => (vars && vars[n] != null ? vars[n] : ''));
  const cap = (k) => k.charAt(0).toUpperCase() + k.slice(1);
  const $ = (id) => document.getElementById(id);
  const api = () => (window.pywebview && window.pywebview.api) || null;

  const E = {
    trabajando: { c: 'c-blue', g: 'activas', live: true },
    comando: { c: 'c-blue2', g: 'activas', live: true },
    esperando: { c: 'c-orange', g: 'esperando' },
    inactiva: { c: 'c-grey', g: 'inactiva' },
    cerrada: { c: 'c-grey2', g: 'cerrada' },
    otro: { c: 'c-grey', g: 'otro' },
  };
  const KNOWN = ['trabajando', 'comando', 'esperando', 'inactiva', 'cerrada'];
  const label = (s) => (s.state === 'otro' ? s.label : t(`s${cap(s.state)}`));
  const labelK = (k) => t(`s${cap(k)}`);
  const MIN = 60000, WIN = 30 * MIN;

  const ui = { f: null, tool: '', q: '' };
  let snap = null;
  let S = [];

  const secs = (s) => (s.since == null ? null : Math.max(0, Math.floor((Date.now() - s.since) / 1000)));
  const fmt = (x) => (x == null ? '—' : x < 60 ? `${x}s` : x < 3600
    ? `${Math.floor(x / 60)}m ${String(x % 60).padStart(2, '0')}s`
    : `${Math.floor(x / 3600)}h ${String(Math.floor(x % 3600 / 60)).padStart(2, '0')}m`);
  const hhmmss = (ms) => new Date(ms).toLocaleTimeString(prefs.lang, { hour12: false });
  const hhmm = (ms) => new Date(ms).toLocaleTimeString(prefs.lang, { hour12: false, hour: '2-digit', minute: '2-digit' });
  const alertS = () => (snap ? snap.wait_alert_s : 300);

  function el(tag, cls, text) { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }

  function aplicarTextos() {
    document.documentElement.lang = prefs.lang;
    for (const n of document.querySelectorAll('[data-i18n]')) n.textContent = t(n.dataset.i18n);
    for (const n of document.querySelectorAll('[data-i18n-ph]')) n.placeholder = t(n.dataset.i18nPh);
    for (const n of document.querySelectorAll('[data-i18n-aria]')) n.setAttribute('aria-label', t(n.dataset.i18nAria));
    for (const n of document.querySelectorAll('[data-i18n-title]')) n.title = t(n.dataset.i18nTitle);
    for (const b of document.querySelectorAll('.lang button')) b.setAttribute('aria-pressed', String(b.dataset.lang === prefs.lang));
    $('legend').replaceChildren(...KNOWN.map((k) => { const s = el('span', E[k].c); s.append(el('i'), document.createTextNode(labelK(k))); return s; }));
    for (const [id, key] of [['tPriv', 'privacy'], ['tCompact', 'compact'], ['tClosed', 'closed'], ['tPin', 'pin']]) $(id).setAttribute('aria-pressed', String(prefs[key]));
  }

  // ---------- toasts ----------
  let toastK;
  function aviso(msg) {
    $('toastT').textContent = msg; const n = $('toast'); n.classList.add('on');
    clearTimeout(toastK); toastK = setTimeout(() => n.classList.remove('on'), 2400);
  }

  async function foco(s) {
    if (s.state === 'cerrada') { aviso(t('toastClosed')); return; }
    const a = api();
    if (!a) { aviso(t('toastFail', { x: t('err_bridge') })); return; }
    try {
      const r = await a.focus(s.key);
      aviso(r.ok ? t('toastFocus', { x: r.title || s.title }) : t('toastFail', { x: t(`err_${r.code}`) }));
    } catch (e) { aviso(t('toastFail', { x: t('err_bridge') })); }
  }

  function visibles() {
    const q = ui.q.trim().toLowerCase();
    return S.filter((s) => (prefs.closed || ui.f === 'cerrada' || s.state !== 'cerrada')
      && (!ui.f || E[s.state].g === ui.f)
      && (!ui.tool || s.tool === ui.tool)
      && (!q || `${s.title} ${s.alias} ${s.tool}`.toLowerCase().includes(q)));
  }

  function fila(s) {
    const e = E[s.state];
    const tr = el('tr', `${e.live ? 'live-row' : ''}${s.state === 'cerrada' ? ' closed' : ''}`);
    tr.tabIndex = 0; tr.dataset.id = s.key;
    const st = el('span', `st ${e.c}`); st.append(el('i'), document.createTextNode(label(s)));
    const td1 = el('td'); td1.append(st);
    const td2 = el('td', 'ses');
    const b = el('b'); b.append(el('span', 'tool', s.tool), document.createTextNode(s.title));
    td2.append(b, el('small', null, s.alias));
    const td3 = el('td', 'ped');
    const td4 = el('td', 'now');
    if (snap && snap.private) { td3.append(el('span', 'oc', t('hidden'))); td4.append(el('span', 'oc', t('hidden'))); }
    else {
      td3.textContent = s.prompt || ''; td3.title = s.prompt || '';
      if (!s.action) td4.textContent = '';
      else if (s.action.name === 'respondió') td4.textContent = t('replied');   // el adaptador lo emite en español
      else {
        td4.append(el('b', null, s.action.name), document.createTextNode(s.action.target ? ` ${s.action.target}` : ''));
        td4.title = `${s.action.name} ${s.action.target}`.trim();
      }
    }
    const x = secs(s);
    const td5 = el('td', `num${s.state === 'esperando' && x != null && x > alertS() ? ' warn' : ''}`, fmt(x)); td5.dataset.age = s.key;
    const td6 = el('td', 'num', s.pid ?? '—');
    const td7 = el('td');
    const go = el('button', 'go'); go.type = 'button'; go.title = t('bring'); go.setAttribute('aria-label', t('bringX', { x: s.title }));
    go.disabled = s.state === 'cerrada';
    go.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>';
    go.addEventListener('click', (ev) => { ev.stopPropagation(); foco(s); });
    td7.append(go);
    tr.append(td1, td2, td3, td4, td5, td6, td7);
    tr.addEventListener('click', () => foco(s));
    tr.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') foco(s); });
    return tr;
  }

  function spark(id, serie) {
    const n = serie.length;
    const vals = serie.filter((v) => v != null);
    const max = Math.max(1, ...vals);
    const pts = [];
    serie.forEach((v, i) => { if (v != null) pts.push([(i / (n - 1)) * 100, 28 - (v / max) * 24]); });
    // con menos de 3 puntos de historia no hay curva que mostrar (evita una barra vertical en el borde)
    if (pts.length < 3) { $(id).innerHTML = ''; return; }
    const line = pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(2)},${p[1].toFixed(2)}`).join('');
    $(id).innerHTML = `<path class="area" d="${line}L100,30L${pts[0][0].toFixed(2)},30Z"/><path class="line" d="${line}"/>`;
  }

  function renderKpis() {
    const ser = snap ? snap.series : null;
    const n = (g) => S.filter((s) => E[s.state].g === g).length;
    const act = S.filter((s) => E[s.state].g === 'activas');
    $('kAct').textContent = act.length;
    const bt = snap ? snap.by_tool : { claude: 0, codex: 0 };
    $('kActS').textContent = `${bt.claude} Claude · ${bt.codex} Codex`;
    const esp = S.filter((s) => s.state === 'esperando' && s.since != null).sort((a, b) => a.since - b.since);
    $('kWait').textContent = S.filter((s) => s.state === 'esperando').length;
    $('kWaitS').textContent = esp.length ? t('oldest', { x: esp[0].title }) : t('noneWaiting');
    $('kIdle').textContent = n('inactiva');
    $('kIdleS').textContent = t('kIdleS', { n: snap ? snap.idle_after_min : 30 });
    $('kClosed').textContent = n('cerrada');
    const max = esp.length ? secs(esp[0]) : 0;
    const mins = Math.round(alertS() / 60);
    $('kMax').textContent = fmt(max);
    $('kMaxBox').className = `kpi static ${max > alertS() ? 'c-orange' : 'c-fg'}`;
    $('kMaxS').textContent = max > alertS() ? t('over', { n: mins }) : t('threshold', { n: mins });
    $('kRate').textContent = snap ? snap.rate_now : 0;
    if (ser) {
      spark('spAct', ser.activas); spark('spWait', ser.esperando); spark('spIdle', ser.inactiva);
      spark('spClosed', ser.cerrada); spark('spMax', ser.maxwait); spark('spRate', ser.rate);
    }
    $('liveT').textContent = t('live', { n: snap ? snap.refresh : 2 });
    for (const k of document.querySelectorAll('.kpi[data-f]')) k.setAttribute('aria-pressed', String(ui.f === k.dataset.f));
  }

  function renderTabla() {
    const fid = document.activeElement?.closest?.('tr')?.dataset?.id;
    const vs = visibles();
    const rows = $('rows');
    if (!vs.length) {
      const tr = el('tr', 'empty'); const td = el('td', null, snap ? t('empty') : t('loading')); td.colSpan = 7; tr.append(td); rows.replaceChildren(tr);
    } else rows.replaceChildren(...vs.map(fila));
    $('tbl').classList.toggle('compact', prefs.compact);
    $('tMeta').textContent = t('meta', { n: vs.length, m: S.length });
    const chip = $('chip');
    if (ui.f) { chip.hidden = false; chip.textContent = `${t('filter', { f: t(`f${cap(ui.f)}`) })}  ×`; } else chip.hidden = true;
    if (fid) { const r = [...rows.querySelectorAll('tr[data-id]')].find((x) => x.dataset.id === fid); if (r) r.focus({ preventScroll: true }); }
  }

  function renderTimeline() {
    const now = Date.now(), from = now - WIN;
    const tl = snap ? snap.timeline : {};
    $('tl').replaceChildren(...visibles().map((s) => {
      const hist = tl[s.key] || [];
      const row = el('div', 'tl-row');
      const tr = el('div', 'track');
      hist.forEach(([e, t0], i) => {
        const a = Math.max(t0, from), b = i + 1 < hist.length ? hist[i + 1][1] : now;
        if (b <= from) return;
        const seg = el('div', `seg-s ${E[e].c}`);
        seg.style.left = `${((a - from) / WIN) * 100}%`;
        seg.style.width = `${Math.max(0, ((b - a) / WIN) * 100)}%`;
        seg.title = t('since', { e: e === 'otro' ? s.label : labelK(e), t: hhmmss(t0) });
        tr.append(seg);
      });
      row.append(el('span', null, s.title), tr);
      return row;
    }));
    const short = snap && snap.started > from;
    $('tlMeta').textContent = short ? t('sinceHist', { h: hhmm(snap.started) }) : t('last30');
  }

  function renderEventos() {
    const ev = snap ? snap.events : [];
    $('ev').replaceChildren(...ev.slice(0, 16).map((v) => {
      const li = el('li');
      const st = el('span', `st ${E[v.state].c}`); st.append(el('i'), document.createTextNode(v.state === 'otro' ? '?' : labelK(v.state)));
      li.append(el('time', null, hhmmss(v.t)), st, el('span', 't', v.title));
      return li;
    }));
  }

  const todo = () => { renderKpis(); renderTabla(); renderTimeline(); renderEventos(); };

  // ---------- datos ----------
  let timer;
  async function tick() {
    clearTimeout(timer);
    const a = api();
    if (a) {
      try {
        snap = await a.snapshot();
        S = snap.sessions;
        $('clock').textContent = hhmmss(snap.now);
        todo();
      } catch (e) { /* se conserva la última foto y se reintenta */ }
    }
    timer = setTimeout(tick, ((snap && snap.refresh) || 2) * 1000);
  }

  async function setPref(name, value) {
    prefs[name] = value;
    const a = api();
    if (a) { try { await a.set_pref(name, value); } catch (e) { /* queda en memoria */ } }
  }

  // ---------- controles ----------
  for (const b of document.querySelectorAll('.lang button')) b.addEventListener('click', async () => {
    await setPref('lang', b.dataset.lang);
    aplicarTextos(); todo();
  });
  for (const k of document.querySelectorAll('.kpi[data-f]')) k.addEventListener('click', () => { ui.f = ui.f === k.dataset.f ? null : k.dataset.f; todo(); });
  $('chip').addEventListener('click', () => { ui.f = null; todo(); });
  for (const b of document.querySelectorAll('.seg [data-tool]')) b.addEventListener('click', () => {
    ui.tool = b.dataset.tool;
    for (const o of document.querySelectorAll('.seg [data-tool]')) o.setAttribute('aria-pressed', String(o === b));
    todo();
  });
  $('q').addEventListener('input', (ev) => { ui.q = ev.target.value; renderTabla(); renderTimeline(); });
  const toggle = (id, key, after) => $(id).addEventListener('click', async () => {
    await setPref(key, !prefs[key]);
    $(id).setAttribute('aria-pressed', String(prefs[key]));
    after && after();
  });
  // con privacidad, el pedido y el objetivo dejan de cruzar el puente: se pide una foto nueva ya
  toggle('tPriv', 'privacy', () => tick());
  toggle('tCompact', 'compact', renderTabla);
  toggle('tClosed', 'closed', () => { renderTabla(); renderTimeline(); });
  toggle('tPin', 'pin', () => aviso(prefs.pin ? t('pinOn') : t('pinOff')));
  $('tCfg').addEventListener('click', async () => {
    const a = api(); if (!a) return;
    try { const r = await a.open_config(); if (!r.ok) aviso(t('cfgMissing', { x: r.path })); } catch (e) { /* sin acción */ }
  });
  $('rows').addEventListener('keydown', (ev) => {
    if (ev.key !== 'ArrowDown' && ev.key !== 'ArrowUp') return;
    const rs = [...$('rows').querySelectorAll('tr[data-id]')]; const i = rs.indexOf(document.activeElement);
    if (i < 0) return; ev.preventDefault();
    rs[ev.key === 'ArrowDown' ? Math.min(i + 1, rs.length - 1) : Math.max(i - 1, 0)].focus();
  });

  // contador "Hace" cada segundo, sin esperar al siguiente refresco
  setInterval(() => {
    for (const n of document.querySelectorAll('[data-age]')) {
      const s = S.find((x) => x.key === n.dataset.age); if (!s) continue;
      const x = secs(s); n.textContent = fmt(x); n.classList.toggle('warn', s.state === 'esperando' && x != null && x > alertS());
    }
  }, 1000);

  async function init() {
    const a = api();
    if (a) {
      try { Object.assign(prefs, await a.prefs()); } catch (e) { /* defaults */ }
    }
    aplicarTextos();
    todo();
    tick();
  }
  aplicarTextos();
  todo();
  if (api()) init(); else window.addEventListener('pywebviewready', init);
})();
