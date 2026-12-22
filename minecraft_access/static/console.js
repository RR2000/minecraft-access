// Console page of the admin panel: new lines every 2 seconds (short polling, the server sends ready, escaped markup),
// filters without reloading, pause, follow the bottom, older lines, the two forms sent in the background with the
// plugin's answer shown under them. Without this script the page still works: the lines of the moment, filters and
// forms with a reload.
(() => {
  const box = document.querySelector('[data-console]');
  if (!box) return;
  const d = box.dataset;
  const body = box.querySelector('[data-console-body]');
  const list = box.querySelector('[data-console-lines]');
  const empty = box.querySelector('[data-console-empty]');
  const stateText = box.querySelector('[data-console-state-text]');
  const tools = box.querySelector('[data-console-tools]');
  const pauseBtn = box.querySelector('[data-console-pause]');
  const follow = box.querySelector('[data-console-follow]');
  const jump = box.querySelector('[data-console-jump]');
  const jumpText = box.querySelector('[data-console-jump-text]');
  const olderWrap = box.querySelector('[data-console-older-wrap]');
  const olderBtn = box.querySelector('[data-console-older]');
  const noOlder = box.querySelector('[data-console-no-older]');
  const announcer = box.querySelector('[data-console-announce]');
  const filters = document.querySelector('[data-console-filters]');
  const filtersBox = document.querySelector('[data-filters-box]');
  const MAX_LINES = 3000;
  const EVERY = 2000;
  const HIDDEN_EVERY = 15000;
  const TIMEOUT = 10000;
  const ANNOUNCE_EVERY = 10000;

  let last = Number(d.last) || 0;
  let first = Number(d.first) || 0;
  let paused = false;
  let unseen = 0;
  let queued = [];            // [{html, count}] while paused
  let queuedCount = 0;
  let timer = null;
  let busy = false;
  let generation = 0;
  let state = '';
  let failures = 0;
  let stale = false;          // the filters changed but their lines did not arrive: ask again
  let lastAnnounce = 0;

  tools.hidden = false;
  filters.querySelectorAll('[data-no-js]').forEach((el) => { el.hidden = true; });
  if (filtersBox && !filtersBox.hasAttribute('data-active') && window.matchMedia('(max-width: 40rem)').matches) {
    filtersBox.open = false;  // on a phone the console comes first; the summary says which filters are on
  }

  const plural = (n, one, many) => (n === 1 ? one : many.replace('{n}', n));
  const atBottom = () => body.scrollHeight - body.scrollTop - body.clientHeight < 40;
  const toBottom = () => { body.scrollTop = body.scrollHeight; };

  function announce(text) {
    announcer.textContent = '';
    setTimeout(() => { announcer.textContent = text; }, 50);
  }

  function setState(s) {
    if (s === state) return;
    state = s;
    box.dataset.state = s;
    stateText.textContent = { live: d.tLive, paused: d.tPaused, offline: d.tOffline, out: d.tSignedOut }[s];
  }

  function failed(e) {
    if (e.out) { setState('out'); stop(); return; }
    failures += 1;
    if (failures >= 2) setState('offline');     // one slow answer is not a lost connection
  }

  function showJump() {
    if (unseen > 0 && !follow.checked) {
      jumpText.textContent = plural(unseen, d.tNewOne, d.tNewMany);
      jump.hidden = false;
    } else {
      jump.hidden = true;
    }
    pauseBtn.textContent = paused
      ? (queuedCount ? `${d.tResume} (${plural(queuedCount, d.tNewOne, d.tNewMany)})` : d.tResume)
      : d.tPause;
    pauseBtn.dataset.paused = paused ? '1' : '';
  }

  // at most MAX_LINES in the page; while you read older lines (not following) the top is kept
  function trim() {
    const limit = follow.checked ? MAX_LINES : MAX_LINES * 2;
    let extra = list.children.length - limit;
    if (extra <= 0) return;
    while (extra-- > 0) list.firstElementChild.remove();
    first = Number(list.firstElementChild.dataset.id);
    olderWrap.hidden = false;
    olderBtn.hidden = false;
    noOlder.hidden = true;
  }

  function append(html) {
    if (!html.trim()) return;
    const stick = follow.checked;
    list.insertAdjacentHTML('beforeend', html);
    empty.hidden = true;
    trim();
    if (stick) toBottom();
  }

  function params(extra) {
    const p = new URLSearchParams(new FormData(filters));
    for (const [k, v] of [...p.entries()]) if (!v) p.delete(k);
    Object.entries(extra || {}).forEach(([k, v]) => p.set(k, v));
    return p;
  }

  async function getJson(url) {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), TIMEOUT);
    try {
      const r = await fetch(url, { headers: { Accept: 'application/json' }, credentials: 'same-origin', signal: ctl.signal });
      if (r.redirected || !(r.headers.get('Content-Type') || '').includes('application/json')) {
        const e = new Error('signed out');
        e.out = r.redirected || r.ok;
        throw e;
      }
      if (!r.ok) throw new Error(String(r.status));
      return await r.json();
    } finally {
      clearTimeout(t);
    }
  }

  const fetchLines = (extra) => getJson(`${d.linesUrl}?${params(extra)}`);

  async function poll() {
    if (busy) return;
    if (stale) { await refilter(); return; }
    busy = true;
    const gen = generation;
    try {
      let more = true;
      for (let round = 0; more && round < 20; round++) {   // a burst (a world booting) comes in pages
        const j = await fetchLines({ after: last });
        if (gen !== generation) return;
        failures = 0;
        if (j.online) showOnline(j.online);
        last = j.last;
        more = j.more;
        if (!j.count) continue;
        if (paused) {
          queued.push({ html: j.html, count: j.count });
          queuedCount += j.count;
          while (queued.length > 1 && queuedCount - queued[0].count >= MAX_LINES) queuedCount -= queued.shift().count;
        } else {
          if (!follow.checked) unseen += j.count;
          append(j.html);
        }
      }
      setState(paused ? 'paused' : 'live');
      showJump();
      // new lines while you read above: said aloud now and then, not at every poll
      if (unseen > 0 && !follow.checked && Date.now() - lastAnnounce > ANNOUNCE_EVERY) {
        lastAnnounce = Date.now();
        announce(plural(unseen, d.tNewOne, d.tNewMany));
      }
    } catch (e) {
      failed(e);
    } finally {
      busy = false;
    }
  }

  function stop() { clearTimeout(timer); timer = null; }
  function schedule() {
    stop();
    timer = setTimeout(async () => { await poll(); if (state !== 'out') schedule(); },
      document.hidden ? HIDDEN_EVERY : EVERY);
  }

  // follow the bottom: scrolling up stops it, coming back to the bottom starts it again
  body.addEventListener('scroll', () => {
    const bottom = atBottom();
    if (bottom !== follow.checked) follow.checked = bottom;
    if (bottom) unseen = 0;
    showJump();
  }, { passive: true });
  follow.addEventListener('change', () => { if (follow.checked) { unseen = 0; toBottom(); } showJump(); });
  jump.addEventListener('click', () => { follow.checked = true; unseen = 0; toBottom(); showJump(); body.focus(); });

  pauseBtn.addEventListener('click', () => {
    paused = !paused;
    if (!paused) {
      const n = queuedCount;
      const html = queued.map((q) => q.html).join('');
      queued = [];
      queuedCount = 0;
      if (!follow.checked) unseen += n;
      append(html);
    }
    setState(paused ? 'paused' : 'live');
    showJump();
  });

  // older lines: the button is there whenever there may be more
  olderWrap.hidden = !olderWrap.hasAttribute('data-more');
  olderBtn.addEventListener('click', async () => {
    olderBtn.disabled = true;
    try {
      const j = await fetchLines({ before: first || last + 1 });
      const h = body.scrollHeight;
      list.insertAdjacentHTML('afterbegin', j.html);
      if (j.first) first = j.first;
      if (j.count) empty.hidden = true;
      body.scrollTop += body.scrollHeight - h;     // keep the lines you were reading where they were
      if (!j.more) {
        olderBtn.hidden = true;
        noOlder.hidden = false;
        noOlder.focus();                           // the focused button is gone: focus goes to what replaced it
      }
      announce(plural(j.count, d.tOlderOne, d.tOlderMany) + (j.more ? '' : ` ${d.tNoOlder}`));
    } catch (e) {
      failed(e);
      announce(d.tOffline);
    } finally {
      olderBtn.disabled = false;
    }
  });

  // filters: applied at once, the address keeps them (reload, bookmark)
  function filtersSummary() {
    const n = [...params().keys()].length;
    const count = document.querySelector('[data-filters-count]');
    if (count) count.textContent = n ? plural(n, filtersBox.dataset.tOne, filtersBox.dataset.tMany) : filtersBox.dataset.tNone;
    return n;
  }

  let typing = null;
  async function refilter() {
    generation += 1;
    const gen = generation;
    stale = true;
    const n = filtersSummary();
    history.replaceState(null, '', `${location.pathname}${n ? '?' + params() : ''}`);
    try {
      const j = await fetchLines({});
      if (gen !== generation) return;
      stale = false;
      failures = 0;
      list.innerHTML = '';
      queued = [];
      queuedCount = 0;
      unseen = 0;
      list.insertAdjacentHTML('beforeend', j.html);
      first = j.first || 0;
      last = j.last;
      empty.textContent = n ? d.tEmptyFiltered : d.tEmptyAll;
      empty.hidden = j.count > 0;
      olderWrap.hidden = !j.more;
      olderBtn.hidden = false;
      noOlder.hidden = true;
      follow.checked = true;
      toBottom();
      setState(paused ? 'paused' : 'live');
      showJump();
      announce(j.count ? plural(j.count, d.tShownOne, d.tShownMany) : empty.textContent);
    } catch (e) {
      if (gen === generation) failed(e);   // stays stale: the next poll asks again
    }
  }
  filters.addEventListener('submit', (ev) => { ev.preventDefault(); refilter(); });
  filters.querySelectorAll('select').forEach((s) => s.addEventListener('change', refilter));
  const q = filters.querySelector('input[name="q"]');
  q.addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(refilter, 350); });

  // the forms: sent in the background; under the button first "queued", then the plugin's answer
  const sleep = (ms) => new Promise((r) => { setTimeout(r, ms); });

  document.querySelectorAll('[data-console-form]').forEach((form) => {
    const status = form.querySelector('[data-form-status]');
    const button = form.querySelector('button[type="submit"]');
    const input = form.querySelector('input[name="text"], input[name="command"]');
    let invalid = null;
    let ticket = 0;

    function say(ok, text) {
      status.textContent = '';
      if (ok !== null) {
        status.dataset.ok = ok ? '1' : '0';
        const mark = document.createElement('span');
        mark.setAttribute('aria-hidden', 'true');
        mark.textContent = ok ? '✓ ' : '✖ ';
        status.append(mark);
      } else {
        status.removeAttribute('data-ok');
      }
      status.append(text);
    }

    function clearInvalid() {
      if (!invalid) return;
      invalid.removeAttribute('aria-invalid');
      const ids = (invalid.getAttribute('aria-describedby') || '').split(' ').filter((x) => x && x !== status.id);
      if (ids.length) invalid.setAttribute('aria-describedby', ids.join(' ')); else invalid.removeAttribute('aria-describedby');
      invalid = null;
    }

    function markInvalid(id) {
      const field = id && document.getElementById(id);
      if (!field || field.disabled) return false;
      invalid = field;
      field.setAttribute('aria-invalid', 'true');
      const ids = (field.getAttribute('aria-describedby') || '').split(' ').filter(Boolean);
      if (!ids.includes(status.id)) field.setAttribute('aria-describedby', [...ids, status.id].join(' '));
      field.focus();
      return true;
    }

    // the answer of the plugin (delivered, the command's output, or why not), for a few seconds
    async function awaitAnswer(cid, mine) {
      for (let i = 0; i < 15; i++) {
        await sleep(i < 5 ? 1000 : 2000);
        if (mine !== ticket) return;
        try {
          const j = await getJson(d.queuedUrl.replace(/0\.json$/, `${cid}.json`));
          if (mine !== ticket) return;
          if (j.done) {
            say(j.ok, (j.ok ? d.tAnswerOk : d.tAnswerFailed).replace('{msg}', j.message));
            return;
          }
        } catch (e) {
          if (e.out) { say(false, d.tFormOut); return; }
        }
      }
      if (mine === ticket) say(null, d.tNoAnswer);
    }

    form.addEventListener('input', () => { clearInvalid(); if (status.dataset.ok) say(null, ''); });
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      clearInvalid();
      ticket += 1;
      const mine = ticket;
      button.disabled = true;
      say(null, d.tSending);
      const ctl = new AbortController();
      const t = setTimeout(() => ctl.abort(), TIMEOUT);
      try {
        const r = await fetch(form.action, { method: 'POST', body: new FormData(form), credentials: 'same-origin',
          headers: { Accept: 'application/json' }, signal: ctl.signal });
        const j = (r.headers.get('Content-Type') || '').includes('application/json') ? await r.json() : null;
        if (!j) {
          say(false, r.redirected || r.status === 403 ? d.tFormOut : r.status === 429 ? d.tTooMany : d.tFailed.replace('{why}', r.status));
          return;
        }
        say(j.ok, j.message);
        if (j.ok) {
          input.value = '';
          input.dispatchEvent(new Event('input', { bubbles: false }));
          setTimeout(poll, 300);
          input.focus();
          if (j.command) awaitAnswer(j.command, mine);
        } else if (!markInvalid(j.field)) {
          input.focus();
        }
      } catch (e) {
        say(false, d.tFailed.replace('{why}', e.name === 'AbortError' ? 'timeout' : '-'));
      } finally {
        clearTimeout(t);
        button.disabled = false;
      }
    });
  });

  // who gets the message: only the field of the chosen target is shown, and it is required
  const targets = document.querySelectorAll('[data-target]');
  const showTarget = () => {
    const v = [...targets].find((t) => t.checked)?.value;
    document.querySelectorAll('[data-for-target]').forEach((el) => {
      el.hidden = el.dataset.forTarget !== v;
      el.querySelectorAll('input, select').forEach((f) => { f.disabled = el.hidden; f.required = !el.hidden; });
    });
  };
  targets.forEach((t) => t.addEventListener('change', showTarget));
  showTarget();

  // the players of a private message: the list follows who is online. The chosen player stays chosen when they
  // leave, marked as not online (the server refuses it): the choice never moves by itself to someone else.
  function showOnline(online) {
    const pick = document.querySelector('[data-online]');
    if (!pick) return;
    const chosen = pick.value;
    const label = (o) => (o.world ? `${o.name} · ${o.world}` : o.name);
    const want = [['', pick.dataset.tChoose], ...online.map((o) => [o.name, label(o)])];
    if (chosen && !online.some((o) => o.name === chosen)) want.push([chosen, pick.dataset.tGone.replace('{name}', chosen)]);
    const have = [...pick.options].map((o) => [o.value, o.textContent]);
    if (JSON.stringify(have) !== JSON.stringify(want)) {
      pick.replaceChildren(...want.map(([v, t]) => new Option(t, v)));
      pick.value = chosen;
    }
    const none = document.querySelector('[data-online-none]');
    if (none) none.hidden = online.length > 0;
  }

  // a sleeping world for a command: said at once, before sending
  const cmdWorld = document.getElementById('cmd-world');
  const asleepHint = document.querySelector('[data-asleep-hint]');
  if (cmdWorld && asleepHint) {
    const check = () => {
      const o = cmdWorld.selectedOptions[0];
      asleepHint.hidden = !(o && o.hasAttribute('data-off'));
      asleepHint.textContent = asleepHint.hidden ? '' : d.tAsleep.replace('{world}', o.value);
    };
    cmdWorld.addEventListener('change', check);
    check();
  }

  // characters used in the message
  document.querySelectorAll('[data-counter-for]').forEach((c) => {
    const field = document.getElementById(c.dataset.counterFor);
    const max = Number(field.maxLength);
    const show = () => { c.textContent = `${field.value.length}/${max}`; };
    field.addEventListener('input', show);
    show();
  });

  document.addEventListener('visibilitychange', () => { if (!document.hidden && state !== 'out') { poll(); schedule(); } });
  toBottom();
  setState('live');
  showJump();
  schedule();
})();
