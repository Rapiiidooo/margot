// Answers the real page inside the browser, as margot.py does on a computer. Its workspace is made up, and so are its agents.
// make.mjs puts docs/screenshots/acme.mjs ahead of this file, as `acme`.
(() => {
  const { NOW, WS, CI, SETUP, LINES, picture, state, bold, dim, green, orange, say, asked, call, code, work, prompt, rowsOf } = acme;
  const now = () => Math.floor(Date.now() / 1000);
  const db = state(false);
  db.page = 'made-up';
  WS.dictation = 'apple';

  // What a page inside another must not do: take the keyboard, keep its own history, or remember a visitor.
  let touched = false;
  addEventListener('pointerdown', () => { touched = true; }, true);
  const { focus } = HTMLElement.prototype;
  HTMLElement.prototype.focus = function (how) { if (touched) focus.call(this, { ...how, preventScroll: true }); };
  history.pushState = (...asks) => history.replaceState(...asks);
  history.back = () => { history.replaceState(null, ''); dispatchEvent(new PopStateEvent('popstate', { state: null })); };
  const shelf = () => { const kept = new Map(); return { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, String(value)), removeItem: (key) => kept.delete(key) }; };
  const shelves = { localStorage: shelf(), sessionStorage: shelf() };
  for (const [name, value] of Object.entries(shelves)) Object.defineProperty(window, name, { value, configurable: true });
  shelves.localStorage.setItem('margot:setup', '1');
  addEventListener('click', (e) => { const a = e.target.closest?.('a[href]'); if (a && !a.dataset.view) e.preventDefault(); }, true);
  window.open = () => null;

  // The terminals. A conversation is a list of blocks, each drawn for the width of the view that shows it.
  const talks = new Map();
  const STARS = ['·', '✢', '✳', '✶', '✻', '✽', '✻', '✶', '✳', '✢'];
  const agentOf = (id) => db.agents.find((one) => one.id === id);
  // The page reads its state every ten seconds: an answer given here shows at once.
  const feel = (id, status) => { const one = agentOf(id); if (one && one.status !== status) Object.assign(one, { status, since: now() }); refresh(); setTimeout(() => window.read?.(), 250); };
  const talk = (id, blocks, more = {}) => { const one = { id, blocks, typed: '', doing: null, question: null, views: new Set(), said: 0, ...more }; talks.set(id, one); return one; };
  const text = (words) => (cols) => ['', ...say(cols, words)];
  const heard = (words) => (cols) => ['', ...asked(cols, words)];
  const act = (name, more, ...after) => () => ['', call(name, more), ...after];
  const spent = (from) => { const s = now() - from; return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`; };

  function linesOf(one, cols) {
    const lines = one.blocks.flatMap((block) => block(cols));
    if (one.doing) lines.push('', `${orange(`${STARS[Math.floor(Date.now() / 120) % STARS.length]} ${one.doing.name}…`)} ${dim(`(${spent(one.doing.from)} · esc to interrupt)`)}`);
    return lines;
  }
  // The last line of a conversation that has all these words, as the search asks for it.
  const lastOf = (id, words) => (talks.has(id) ? linesOf(talks.get(id), 400) : []).map((line) => line.replace(/\x1b\[[\d;]*m/g, '').trim()).findLast((line) => words.every((word) => line.toLowerCase().includes(word)));
  const QUESTION = ['Yes', 'Yes, and don\'t ask again for ./gradlew commands', 'No, and tell Claude what to do differently'];
  function foot(one, cols) {
    if (!one.question) return prompt(cols, one.typed);
    const choice = (words, i) => (one.question.at === i ? `\x1b[38;2;122;162;247m ❯ ${i + 1}. ${words.slice(0, cols - 6)}\x1b[0m` : `   ${i + 1}. ${words.slice(0, cols - 6)}`);
    return [dim('─'.repeat(cols)), ` ${bold('Bash command')}`, '', '   ./gradlew connectedCheck', `   ${dim('Run the tests on the emulator, network off')}`, '', ' Do you want to proceed?', ...QUESTION.map(choice), ''];
  }
  const bytes = new TextEncoder();
  // Only the rows that changed are written again, so that a selection and the eye keep their place.
  function draw(one, view) {
    const rows = rowsOf({ cols: view.cols, rows: view.rows, lines: linesOf(one, view.cols), end: foot(one, view.cols) });
    const first = !view.shown;
    const out = rows.map((line, i) => (first || view.shown[i] !== line ? `\x1b[${i + 1};1H\x1b[0m\x1b[K${line}` : '')).join('');
    view.shown = rows;
    if (first || out) view.out.enqueue(bytes.encode(`${first ? '\x1b[2J\x1b[?25l' : ''}${out}`));
  }
  const refresh = () => { for (const one of talks.values()) for (const view of one.views) draw(one, view); };
  setInterval(() => { for (const one of talks.values()) if (one.doing && one.views.size) for (const view of one.views) draw(one, view); }, 120);

  // The agent at work, which goes on by itself; the one that waits for an answer; the one whose turn is over.
  const passkeys = talk('a1', [(cols) => work(cols, 252 + now() - NOW, STARS[Math.floor(Date.now() / 120) % STARS.length])], { doing: null });
  setInterval(() => { if (passkeys.views.size && !passkeys.over) refresh(); }, 120);
  const upload = talk('a2', [
    heard('The app crashes when the network drops during an upload.'),
    text('The upload goes on writing to a connection that the network has closed. I can make it crash on the emulator, in airplane mode.'),
    act('Read', 'app/upload/UploadWorker.kt', '  ⎿  Read 212 lines'),
    (cols) => ['', call('Update', 'app/upload/UploadWorker.kt'), '  ⎿  Added 2 lines, removed 1 line', code(cols, 87, '} catch (cause: IOException) {'), code(cols, 88, 'throw UploadFailed(cause)', '-'), code(cols, 88, 'save(part)', '+'), code(cols, 89, 'return Result.retry()', '+'), code(cols, 90, '}')],
    text('The upload now keeps the part it had reached and tries again once the network is back. I would like to run the tests on the emulator.'),
  ], { question: { at: 0 } });
  talk('a3', [
    heard('Send each owner a usage report by email, on Monday morning.'),
    act('Write', 'src/reports/usage.ts', '  ⎿  Wrote 96 lines to src/reports/usage.ts'),
    act('Bash', 'npm test -- reports', `  ⎿  ${green('PASS')}  src/reports/usage.test.ts`, '     Tests:  9 passed, 9 total'),
    text('The report is ready, and goes out at 8:00 in the owner\'s time zone. It counts the calls, the errors and the slowest five endpoints of the week. Shall I open the pull request?'),
  ]);

  const later = (seconds, what) => setTimeout(what, seconds * 1000);
  function answer(one, yes) {
    one.question = null;
    if (!yes) {
      one.blocks.push(() => ['', call('Bash', './gradlew connectedCheck'), '  ⎿  No (tell Claude what to do differently)']);
      return feel(one.id, 'idle');
    }
    one.blocks.push(act('Bash', './gradlew connectedCheck'));
    one.doing = { name: 'Testing without a network', from: now() };
    feel(one.id, 'busy');
    later(9, () => {
      one.blocks.push(() => [`  ⎿  ${green('BUILD SUCCESSFUL')} in 9s`, '     48 tests completed'], text('It holds: the upload stops with the network, and ends once it is back. The crash is gone.'));
      one.doing = null;
      feel(one.id, 'idle');
    });
  }
  const REPLIES = [
    'This agent is made up, as its workspace is: the page is real, but nobody works behind it. On your computer, this panel is the real terminal of Claude Code, Codex or Antigravity.',
    'Still made up. The real one is one command away, at the end of this site.',
  ];
  function reply(one, words) {
    one.blocks.push(heard(words));
    one.typed = '';
    one.over = true;
    one.doing = { name: 'Thinking', from: now() };
    feel(one.id, 'busy');
    later(2.6, () => { one.blocks.push(text(REPLIES[Math.min(one.said++, REPLIES.length - 1)])); one.doing = null; feel(one.id, 'idle'); });
  }
  function type(one, keys) {
    if (one.question) {
      if (keys === '\x1b[A' || keys === '\x1b[B') { one.question.at = (one.question.at + (keys === '\x1b[A' ? 2 : 1)) % 3; return refresh(); }
      const pick = { '\r': one.question.at, 1: 0, 2: 1, 3: 2, '\x1b': 2 }[keys];
      return pick === undefined ? undefined : answer(one, pick < 2);
    }
    if (keys === '\r') return one.typed.trim() && !one.doing ? reply(one, one.typed.trim()) : undefined;
    if (keys === '\x7f') one.typed = one.typed.slice(0, -1);
    else if (keys === '\x17' || keys === '\x1b\x7f') one.typed = one.typed.replace(/\S+\s*$/, '');
    else if (keys === '\x1b' || keys === '\x03') one.typed = '';
    else if (!keys.startsWith('\x1b')) one.typed += keys.replace(/[\r\n]+/g, ' ');
    return refresh();
  }

  // The board.
  const known = (key) => Object.values(db.kanban).find((keys) => keys.includes(key));
  const take = (key) => { const at = known(key); if (at) at.splice(at.indexOf(key), 1); };
  const put = (key, column, before) => { take(key); const at = db.kanban[column]; const i = before ? at.indexOf(before) : -1; at.splice(i < 0 ? at.length : i, 0, key); db.cards[key].state = column; };
  const drop = (id) => { db.agents = db.agents.filter((one) => one.id !== id); for (const key of Object.keys(db.linked)) if (db.linked[key] === id) delete db.linked[key]; for (const view of talks.get(id)?.views ?? []) view.out.close(); talks.delete(id); };
  // Takes cards off their agent, which goes when it has no other.
  const unlink = (keys) => { for (const key of keys) { const id = db.linked[key]; delete db.linked[key]; if (id && !Object.values(db.linked).includes(id)) drop(id); } };
  let made = 0;
  function hire(keys, subject, renew) {
    const [key] = keys, card = db.cards[key];
    if (keys.some((one) => !db.cards[one])) return false;
    const kept = db.linked[key];
    if (kept && !renew && talks.has(kept)) { if (!agentOf(kept)) db.agents.push({ id: kept, key, app: card.project, name: card.text, status: 'idle', since: now() }); return true; }
    if (kept) { keys = Object.keys(db.linked).filter((one) => db.linked[one] === kept); drop(kept); }
    const id = `new${++made}`, pile = keys.length > 1;
    db.agents.push({ id, key, app: card.project, name: pile ? subject : card.text, status: 'idle', since: now() });
    const before = db.kanban.wip.find((one) => !keys.includes(one));
    for (const one of keys) { db.linked[one] = id; put(one, 'wip', before); }
    talk(id, [text(pile ? `I have read these ${keys.length} tasks and their repositories. Nothing is started: say go, and I begin.` : card.own ? 'I have my role and the title of the task. What do you want to do?' : 'I have read the task and its repository. Nothing is started: say go, and I begin.')]);
    return true;
  }
  // Margot's own agent, which has no card.
  function own() {
    if (!talks.has('own')) talk('own', [
      heard('This workspace needs a logo: a blue star.'),
      act('Read', 'skills/margot/SKILL.md', '  ⎿  Read 41 lines'),
      (cols) => ['', call('Update', 'workspace.json'), '  ⎿  Added 2 lines', code(cols, ' 2', '"name": "Acme",'), code(cols, ' 3', '"icon": "star",', '+'), code(cols, ' 4', '"color": "#2f6bed",', '+')],
      act('Bash', 'margot restart', '  ⎿  Margot has restarted: http://localhost:4790'),
      text('Acme has its blue star. The pages you had open have reloaded by themselves.'),
    ]);
    if (!agentOf('own')) db.agents.push({ id: 'own', key: WS.own, app: WS.own, name: 'Margot', status: 'idle', since: now() });
    db.linked[WS.own] = 'own';
    return true;
  }
  const orders = {
    add: ({ project, text: title, column }) => { const key = `${project}: ${title}`; if (db.cards[key] || !title) return false; db.cards[key] = { project, text: title, time: '', state: column, file: 'tasks.json', own: true }; put(key, column); return true; },
    move: ({ keys, column, before }) => { if (keys.some((key) => !db.cards[key])) return false; if (column !== 'wip') unlink(keys); for (const key of keys) put(key, column, before); return true; },
    arrange: ({ columns }) => { db.kanban = Object.fromEntries(columns.map((id) => [id, db.kanban[id]])); return true; },
    rename: ({ column, label }) => { db.labels[column] = label; return true; },
    'column/sort': ({ column }) => {
      const rank = (key) => { const one = agentOf(db.linked[key]); return one ? ['waiting', 'busy', 'shell', 'idle'].indexOf(one.status) * 1e11 - one.since : 1e12; };
      db.kanban[column].sort((a, b) => rank(a) - rank(b));
      return true;
    },
    close: ({ keys }) => { unlink(keys); for (const key of keys) { take(key); delete db.cards[key]; } return true; },
    'task/rename': ({ key, text: title, project }) => {
      const card = db.cards[key], to = `${project || card?.project}: ${title || card?.text}`;
      if (!card || to !== key && db.cards[to]) return false;
      const at = known(key);
      at[at.indexOf(key)] = to;
      delete db.cards[key];
      db.cards[to] = { ...card, project: project || card.project, text: title || card.text };
      if (db.linked[key]) { db.linked[to] = db.linked[key]; if (to !== key) delete db.linked[key]; Object.assign(agentOf(db.linked[to]) ?? {}, { key: to, name: db.cards[to].text }); }
      db.renamed = { [key]: to };
      return true;
    },
    'agent/open': ({ keys, subject }) => (keys[0] === WS.own ? own() : hire(keys, subject)),
    'agent/renew': ({ keys, subject }) => (keys[0] === WS.own ? own() : hire(keys, subject, true)),
    'agent/pace': ({ name, value }) => { db.pace[name] = value; return true; },
    'agent/stop': ({ agent }) => { db.agents = db.agents.filter((one) => one.id !== agent); return true; },
    'agent/close': ({ agent }) => { drop(agent); return true; },
    'media/reveal': () => true,
    'media/remove': ({ ids }) => { db.media = db.media.filter((one) => !ids.includes(one.id)); return true; },
    'local/play': () => { Object.assign(db, { loaded: state(true).loaded }); return true; },
    'local/stop': () => { db.loaded = []; return true; },
  };

  // GitHub, whose deploy ends while the visitor looks: its version then goes live in Releases.
  const DEPLOY = [22, 64];
  const ci = structuredClone(CI);
  function goOn() {
    const age = now() - NOW;
    const deploy = ci.going.find((one) => one.id === 3);
    if (!deploy) return;
    if (age >= DEPLOY[1]) {
      ci.going = ci.going.filter((one) => one !== deploy);
      ci.over.unshift({ ...deploy, id: 'shipped', status: 'completed', conclusion: 'success', since: NOW - 77, ended: NOW + DEPLOY[1], jobs: [] });
      const web = db.projects.find((one) => one.id === 'web');
      Object.assign(web, { online: { ...web.online, version: '3.4.3', at: NOW + DEPLOY[1] }, merged: { commits: 0, subjects: [] }, runs: [] });
    } else if (age >= DEPLOY[0] && deploy.next.length) {
      Object.assign(deploy.jobs[0], { status: 'completed', conclusion: 'success', ended: NOW + DEPLOY[0] });
      deploy.jobs.push({ ...deploy.jobs[0], name: 'Publish', status: 'in_progress', conclusion: null, started: NOW + DEPLOY[0], ended: undefined, usual: 40, step: 'Send the files' });
      deploy.next = [];
    }
  }

  const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
  const plain = (words, status = 200) => new Response(words, { status, headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
  const views = new Map();
  let seen = 0;
  function screen({ agent, cols, rows }, signal) {
    const one = talks.get(agent);
    if (!one) return plain('', 409);
    const id = `s${++seen}`;
    const view = { cols, rows, shown: null, out: null };
    const body = new ReadableStream({
      start(out) { view.out = out; one.views.add(view); views.set(id, { one, view }); draw(one, view); },
      cancel() { one.views.delete(view); views.delete(id); },
    });
    signal?.addEventListener('abort', () => { one.views.delete(view); views.delete(id); try { view.out.error(new DOMException('Aborted', 'AbortError')); } catch { /* it had ended */ } });
    return new Response(body, { headers: { 'Content-Type': 'application/octet-stream', 'X-Screen': id, 'X-Screen-From': '0' } });
  }
  // The setup runs nothing here, and says so in the terminal where it would.
  const refuse = () => new Response('\x1b[?25l\r\n  This page is made up: nothing is installed or signed in from here.\r\n', { headers: { 'X-Screen': 'none', 'X-Screen-From': '0' } });
  // The dictation always hears the same words, and never opens the visitor's microphone.
  const WORDS = 'and add a test for a device without a passkey'.split(' ');
  let hush = null;
  if (navigator.mediaDevices) navigator.mediaDevices.getUserMedia = async () => new AudioContext().createMediaStreamDestination().stream;
  function dictate(signal) {
    const body = new ReadableStream({
      start(out) {
        const line = (event) => out.enqueue(bytes.encode(`${JSON.stringify(event)}\n`));
        let k = 0, timer = 0;
        hush = () => { clearInterval(timer); hush = null; line({ final: WORDS.slice(0, k).join(' ') }); out.close(); };
        line({ state: 'listening' });
        timer = setInterval(() => { if (++k > WORDS.length + 2) { k = WORDS.length; hush?.(); } else line({ heard: WORDS.slice(0, k).join(' ') }); }, 260);
        signal?.addEventListener('abort', () => { clearInterval(timer); hush = null; try { out.error(new DOMException('Aborted', 'AbortError')); } catch { /* it had ended */ } });
      },
    });
    return new Response(body, { headers: { 'Content-Type': 'application/x-ndjson', 'X-Dictation': 'd1' } });
  }

  async function serve(path, { body, signal, headers } = {}) {
    if (path === 'state.json') { goOn(); return json({ ...db, at: now() }); }
    if (path === 'ci.json') { goOn(); return json(ci); }
    if (path === 'setup.json') return json(SETUP);
    if (path === 'search.json') return json({ id: WS.id, name: WS.name, apps: WS.apps, labels: db.labels, own: db.linked[WS.own], cards: Object.entries(db.kanban).flatMap(([column, keys]) => keys.map((key) => ({ key, column, agent: db.linked[key], ...db.cards[key], says: '' }))), agents: db.agents, media: db.media, projects: db.projects, runs: [...ci.going, ...ci.over] });
    if (path === 'screen/file') return json({ path: `/tmp/margot/${decodeURIComponent(headers['X-Name'])}` });
    if (path === 'dictate/audio') return plain('');
    const asks = body ? JSON.parse(body) : {};
    if (path === 'search/said') return json(Object.fromEntries(Object.entries(asks.agents).flatMap(([id, words]) => { const line = lastOf(id, words); return line ? [[id, { at: agentOf(id)?.since ?? now(), mine: line.startsWith('❯'), text: line.replace(/^[❯⏺⎿\s]+/, '') }]] : []; })));
    if (path === 'screen') return screen(asks, signal);
    if (path === 'setup/run') return asks.screen ? new Response('', { status: 410 }) : refuse();
    if (path === 'dictate') return dictate(signal);
    if (path === 'dictate/stop') { hush?.(); return plain(''); }
    if (path === 'screen/close') return plain('');
    if (path === 'screen/size' || path === 'screen/type') {
      const at = views.get(asks.screen);
      if (!at) return plain('', 409);
      if (path === 'screen/type') type(at.one, asks.text);
      else { Object.assign(at.view, { cols: asks.cols, rows: asks.rows, shown: null }); draw(at.one, at.view); }
      return plain('');
    }
    if (path.startsWith('workspace/') || path.startsWith('setup/provider')) return plain('This page is made up. Install Margot to make your own.', 409);
    const done = orders[path]?.(asks);
    if (!done) return plain('', 409);
    const said = json({ ...db, at: now() });
    db.renamed = {};
    return said;
  }
  const outside = window.fetch;
  window.fetch = (asks, how) => {
    const path = String(asks);
    if (path === '/_key/code') return Promise.resolve(plain('', 409));
    if (path.endsWith('/workspace/rename')) return serve('workspace/rename', how);
    return path.startsWith(`/${WS.id}/`) ? serve(path.slice(WS.id.length + 2), how) : outside(asks, how);
  };

  // What the site and make.mjs ask of this page.
  window.standIn = {
    WS,
    file: (id) => `data:image/svg+xml,${encodeURIComponent(picture(LINES[id]))}`,
  };
  // The view and the agent it opens on, as the page would remember them.
  const asks = new URLSearchParams(location.search);
  shelves.localStorage.setItem(`${WS.id}:view`, JSON.stringify(asks.get('view') || 'tasks'));
  if (asks.get('agent') === 'own') own();
  const agent = agentOf(asks.get('agent'));
  if (agent) shelves.sessionStorage.setItem(`/${WS.id}/agent`, JSON.stringify({ id: agent.id, key: agent.key }));
})();
