// The made-up workspace of the README's screenshots and of the site's live page: no agent, no repository, nothing of yours.
// It runs in Node and in a browser alike, so it imports nothing.
export const NOW = Math.floor(Date.now() / 1000);
const MIN = 60, HOUR = 3600, DAY = 86400;

// The workspace.
const COLOR = { platform: '#7c6cf0', apps: '#1f9e8a', docs: '#dd5a86' };
const spec = (id, name, icon, theme, more) => [id, { name, icon, theme, color: COLOR[theme], waits: 'To release', title: name, repository: !!theme, ...more }];
const APPS = Object.fromEntries([
  spec('acme', 'All', 'layers', null, { title: 'All repositories', color: '' }), spec('infra', 'Infra', 'disk', null, { color: '#64748b' }), spec('release', 'Release', 'rocket', null, { color: '#c8643c' }),
  spec('api', 'API', 'server', 'platform'), spec('jobs', 'Jobs', 'hammer', 'platform'), spec('web', 'Web', 'globe', 'apps'), spec('ios', 'iOS', 'apple', 'apps'), spec('android', 'Android', 'android', 'apps'), spec('docs', 'Docs', 'book', 'docs'),
  spec('margot', 'Margot', 'margot', null, { title: 'Margot changes this page', color: 'linear-gradient(135deg, #ff9a5a, #e5487f)' }),
]);
const PROJECTS = ['api', 'jobs', 'web', 'ios', 'android', 'docs'];
const ALL = [{ id: 'acme', name: 'Acme', icon: 'star', color: '#2f6bed' }, { id: 'home', name: 'Home', icon: 'house', color: '#e0734f' }, { id: 'side', name: 'Side projects', icon: 'idea', color: '#b7791f' }];
export const WS = {
  id: 'acme', name: 'Acme', mark: null, apps: APPS, own: 'margot', starts: Object.keys(APPS).filter((id) => id !== 'margot'), projects: PROJECTS, columns: ['you', 'todo', 'now', 'wip'], labels: {}, all: ALL, dictation: 'apple',
  themes: [{ name: 'Platform', projects: ['api', 'jobs'] }, { name: 'Apps', projects: ['web', 'ios', 'android'] }, { name: 'Documentation', projects: ['docs'] }],
};

// Its tasks, and the agents on three of them.
export const TASKS = {
  you: [['ios', 'Approve the App Store release of 2.5.0', '5 min'], ['web', 'Pick the copy of the new pricing page', '20 min'], ['api', 'Confirm how long deleted accounts are kept', '10 min'], ['infra', 'Renew the wildcard certificate before January 12', '15 min']],
  todo: [['api', 'Page the search results 50 at a time', '4 h'], ['web', 'Dark mode for the settings page', '1 day'], ['android', 'Offline drafts', '3 days'], ['docs', 'A quickstart for the v2 SDK', '3 h'], ['ios', 'Cut the cold start of the home screen', '2 days'], ['jobs', 'Retry a failed export once, then tell the owner', '2 h'], ['api', 'Remove the legacy export endpoint', '1 h']],
  now: [['api', 'Rate limit the public search endpoint', '3 h'], ['docs', 'Move the changelog to the new template', '2 h']],
  wip: [['web', 'Passkeys for sign-in', '1 day'], ['android', 'Crash when the network drops during upload', '2 h'], ['api', 'A usage report by email each Monday', '4 h']],
};
export const keyOf = ([project, text]) => `${project}: ${text}`;
export const AGENTS = [['a1', 0, 'busy', 12], ['a2', 1, 'waiting', 3], ['a3', 2, 'idle', 41]].map(([id, at, status, minutes]) => ({ id, key: keyOf(TASKS.wip[at]), app: TASKS.wip[at][0], name: TASKS.wip[at][1], status, since: NOW - minutes * MIN }));
// Those of the other workspaces, which the list of the agents shows after its own.
const LIVES = [{ in: 'side', id: 'c1', name: 'A map of the garden, bed by bed', icon: 'leaf', color: '#2f9e8f', status: 'busy', since: NOW - 6 * MIN }, { in: 'home', id: 'c2', name: 'Compare the two insurance offers', icon: 'file', color: '#64748b', status: 'idle', since: NOW - 2 * HOUR }];

// Its repositories, from the work in progress to what its users have.
const none = { writing: { files: 0, places: [] }, waiting: { commits: 0, branches: [] }, merged: { commits: 0, subjects: [] }, staging: null, unpushed: 0, behind: false, runs: [] };
const run = (stop, name, status, minutes, usual, branch, title) => ({ stop, name, status, since: NOW - minutes * MIN, usual, branch, title, url: `https://github.com/acme/${name}` });
const live = (version, at, text = '') => ({ version, at, text, published: true });
const branch = (name, commits, at) => ({ name, commits, at: NOW - at, pushed: true, paused: false });
const RELEASES = [
  { id: 'api', public: false, ...none, writing: { files: 3, places: [{ branch: 'feature/search-pages', files: 3, notes: 1 }] }, waiting: { commits: 5, branches: [branch('feature/webhook-retry', 4, 2 * HOUR), branch('fix/csv-encoding', 1, 3 * DAY)] }, merged: { commits: 12, subjects: ['Webhooks sign their payload', 'A project can have several owners', 'Errors name the field they refuse'] }, staging: { site: 'staging.acme.example', version: '2.9.0-rc.3', behind: 0, at: NOW - 5 * HOUR }, online: live('2.8.1', NOW - 9 * DAY), runs: [run(2, 'CI', 'in_progress', 2, 6 * MIN, 'feature/webhook-retry', 'Retry a failed webhook with a backoff')] },
  { id: 'jobs', public: false, ...none, merged: { commits: 2, subjects: ['The queue drains before a restart'] }, online: live('1.6.0', NOW - 5 * DAY) },
  { id: 'web', public: true, ...none, writing: { files: 2, places: [{ branch: 'feature/passkeys', files: 2, notes: 0 }] }, waiting: { commits: 6, branches: [branch('feature/passkeys', 6, HOUR)] }, merged: { commits: 4, subjects: ['The pricing page in two columns'] }, staging: { site: 'staging.acme.example', version: '3.5.0-rc.1', behind: 2, at: NOW - DAY }, online: live('3.4.2', NOW - DAY), runs: [run(5, 'Deploy', 'in_progress', 1.6, 3 * MIN, 'main', '3.4.3')] },
  { id: 'ios', public: false, ...none, waiting: { commits: 3, branches: [branch('feature/cold-start', 3, 4 * HOUR)] }, merged: { commits: 9, subjects: ['Drafts keep their place'] }, online: live('2.4.0 (118)', NOW - 11 * DAY, 'App Store on Dec 9, 2.5.0 (121) in review') },
  { id: 'android', public: false, ...none, merged: { commits: 5, subjects: ['Uploads go on in the background'] }, online: live('2.4.0', NOW - 10 * DAY, 'Google Play on Dec 10'), runs: [run(5, 'Publish', 'waiting', 31, 0, 'main', '2.4.1')] },
  { id: 'docs', public: true, ...none, online: live('2.8', NOW - 4 * HOUR) },
];

// What GitHub runs, ran, and on which machines.
const job = (name, status, more = {}) => ({ name, status, conclusion: null, url: 'https://github.com/acme', queued: NOW - 70, hosted: false, labels: ['self-hosted', 'linux'], ...more });
const over = (project, workflow, conclusion, branch, title, took, ago, more = {}) => ({ id: `${project}-${workflow}-${ago}`, project, workflow, status: 'completed', conclusion, branch, title, event: 'push', url: 'https://github.com/acme', since: NOW - ago - took, ended: NOW - ago, jobs: [], ...more });
export const CI = {
  going: [
    { id: 1, project: 'android', workflow: 'Publish', status: 'waiting', branch: 'main', event: 'workflow_dispatch', title: '2.4.1', url: 'https://github.com/acme', since: NOW - 31 * MIN, jobs: [job('Google Play', 'waiting', { queued: NOW - 31 * MIN })], next: [] },
    { id: 2, project: 'api', workflow: 'CI', status: 'in_progress', branch: 'feature/webhook-retry', event: 'pull_request', title: 'Retry a failed webhook with a backoff', url: 'https://github.com/acme', since: NOW - 140, usual: 6 * MIN, next: [{ name: 'Deploy to staging', usual: 2 * MIN }], jobs: [job('Lint', 'completed', { conclusion: 'success', started: NOW - 138, ended: NOW - 106, runner: 'linux-1' }), job('Tests', 'in_progress', { started: NOW - 100, usual: 4 * MIN, step: 'Run the integration tests', runner: 'linux-1' }), job('Image', 'queued')] },
    { id: 3, project: 'web', workflow: 'Deploy', status: 'in_progress', branch: 'main', event: 'push', title: '3.4.3', url: 'https://github.com/acme', since: NOW - 77, usual: 3 * MIN, next: [{ name: 'Publish', usual: 40 }], jobs: [job('Build', 'in_progress', { started: NOW - 62, usual: 84, step: 'Build the site', hosted: true, labels: ['ubuntu-latest'] })] },
  ],
  over: [
    over('web', 'CI', 'success', 'feature/passkeys', 'Passkeys: name and remove them in the account page', 130, 9 * MIN, { event: 'pull_request' }),
    over('ios', 'Tests', 'failure', 'feature/cold-start', 'Load the home screen before the profile', 6 * MIN, 22 * MIN, { event: 'pull_request', jobs: [job('Unit tests', 'completed', { conclusion: 'failure', step: 'HomeScreenTests.testColdStart' })] }),
    over('api', 'CI', 'success', 'main', 'Errors name the field they refuse', 6 * MIN, 48 * MIN), over('docs', 'Publish', 'success', 'main', 'The v2 quickstart, first draft', 41, 72 * MIN), over('jobs', 'CI', 'success', 'main', 'The queue drains before a restart', 3 * MIN, 3 * HOUR), over('web', 'Deploy', 'success', 'main', '3.4.2', 2 * MIN, 5 * HOUR),
    over('api', 'Nightly', 'cancelled', 'main', '', MIN, 9 * HOUR, { event: 'schedule', number: 910 }), over('android', 'CI', 'success', 'feature/offline-drafts', 'Offline drafts, behind a flag', 10 * MIN, 11 * HOUR, { event: 'pull_request' }),
  ],
  runners: [{ project: 'api', name: 'linux-1', os: 'Linux', online: true, busy: true, labels: ['self-hosted', 'linux'] }, { project: 'api', name: 'linux-2', os: 'Linux', online: false, busy: false, labels: ['self-hosted', 'linux'] }, { project: 'ios', name: 'mac-mini', os: 'macOS', online: true, busy: false, labels: ['self-hosted', 'macOS'] }],
};

// The models, one of them in this computer's memory, and the setup that offers them.
const EFFORTS = { max: 'Max', xhigh: 'X-high', high: 'High', medium: 'Medium', low: 'Low' };
const LOCAL = 'qwen3.6:27b';
const LOADED = { name: LOCAL, memory: 24e9, until: NOW + 4 * MIN, agents: {} };
const model = (name, about, score, memory, download) => ({ name, about, score, memory, download, repo: name });
export const SETUP = {
  tools: [['claude', 'Claude Code', 'ready'], ['codex', 'Codex', 'ready'], ['agy', 'Antigravity', 'signed-out']].map(([id, name, state]) => ({ id, name, state, install: '' })), brew: true,
  ollama: { state: 'ready', install: '', known: true, looking: false, fits: true, device: { name: 'Apple M4 Pro', memory: 48, video: false }, models: [{ ...LOADED, size: 18e9, running: true }], images: [], uncensored: [],
    proposed: [model('inkling-2-mini:latest', '26B', 79.2, 26, 17), model('ornith-1.5:35b', '35B, 3B active', 79, 25, 21), model('qwen3.6:35b', '35B, 3B active', 73.4, 25, 22)], drawing: [model('x/z-image-turbo:latest', '6B, photographs and text, Apache 2.0', 0, 14, 12.8), model('x/flux2-klein:4b', '4B, the fastest, Apache 2.0', 0, 8, 5.7)] },
  providers: [{ id: 'team', name: 'Team gateway', url: 'https://llm.acme.example', models: ['large', 'small'], key: true }],
};
// What two of the agents show, drawn as they are asked for.
export const MEDIA = [['b1', 0, 'Signing in with a passkey', 4], ['b2', 0, 'The account page lists a person\'s passkeys', 11], ['b3', 1, 'An upload that waits for the network', 26]].map(([id, at, title, minutes]) => ({ id, title, agent: AGENTS[at].id, project: AGENTS[at].app, task: AGENTS[at].name, at: NOW - minutes * MIN }));
export const LINES = { b1: ['Welcome back', 'Email', 'Sign in with a passkey'], b2: ['Your passkeys', 'MacBook Pro, added on December 3', 'Add a passkey'], b3: ['Holiday photos', 'Waiting for the network, 12 of 40 sent', 'Retry now'] };
export const picture = ([title, line, act]) => `<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="800" font-family="-apple-system, system-ui, sans-serif"><rect width="1280" height="800" fill="#f4f5f7"/><rect width="1280" height="72" fill="#fff"/><circle cx="56" cy="36" r="14" fill="#2f6bed"/><text x="84" y="44" font-size="22" font-weight="700" fill="#14161a">Acme</text><rect x="360" y="190" width="560" height="400" rx="20" fill="#fff"/><text x="408" y="272" font-size="34" font-weight="700" fill="#14161a">${title}</text><rect x="408" y="320" width="464" height="68" rx="12" fill="#f4f5f7"/><text x="432" y="361" font-size="20" fill="#5b616b">${line}</text><rect x="408" y="436" width="464" height="68" rx="12" fill="#2f6bed"/><text x="640" y="478" font-size="22" font-weight="600" fill="#fff" text-anchor="middle">${act}</text></svg>`;
export const state = (loaded) => ({
  at: NOW, page: 'made-up', waiting: { acme: 1, home: 0, side: 0 }, lives: LIVES, all: ALL, projects: RELEASES, closing: {}, renaming: {}, renamed: {}, labels: {}, paces: {}, loaded: loaded ? [LOADED] : [], pace: { model: 'claude-opus-5-6', effort: 'high' },
  media: MEDIA,
  cards: Object.fromEntries(Object.entries(TASKS).flatMap(([column, tasks]) => tasks.map((task) => [keyOf(task), { project: task[0], text: task[1], time: task[2], state: column, file: `${task[0]}/tasks/todo.md`, own: false }]))),
  kanban: Object.fromEntries(Object.entries(TASKS).map(([column, tasks]) => [column, tasks.map(keyOf)])), agents: AGENTS, linked: Object.fromEntries(AGENTS.map((one) => [one.key, one.id])),
  choices: {
    model: { 'claude-opus-5-6': 'Opus 5.6', 'claude-fable-5-2': 'Fable 5.2', 'gpt-6.3-astra': 'Astra 6.3', 'gemini-4-neon': 'Neon 4', [`ollama/${LOCAL}`]: LOCAL }, via: { [`ollama/${LOCAL}`]: 'Ollama' }, memory: loaded ? {} : { [`ollama/${LOCAL}`]: 24e9 }, off: {},
    left: { 'claude-opus-5-6': { left: 64, resets: NOW + 3 * DAY }, 'claude-fable-5-2': { left: 64, resets: NOW + 3 * DAY }, 'gpt-6.3-astra': { left: 82, resets: NOW + 5 * DAY }, 'gemini-4-neon': { left: 47, resets: NOW + 2 * DAY } },
    efforts: { 'claude-opus-5-6': EFFORTS, 'claude-fable-5-2': EFFORTS, 'gpt-6.3-astra': EFFORTS, 'gemini-4-neon': Object.fromEntries(Object.entries(EFFORTS).slice(1)), [`ollama/${LOCAL}`]: {} },
  },
});

// The terminal of an agent, as Claude Code draws it. Words that a narrow one cannot hold go to the next line, under their text, and code is cut.
const paint = (code) => (text) => `\x1b[${code}m${text}\x1b[0m`;
export const [bold, dim, green, orange, blue] = ['1', '38;5;246', '38;2;78;186;101', '38;2;215;119;87', '38;2;122;162;247'].map(paint);
const bar = (cols, code, text) => `\x1b[${code}m${text.slice(0, cols).padEnd(cols)}\x1b[0m`;
const wrap = (text, width) => text.split(' ').reduce((lines, word) => { const last = lines.at(-1); if (last && last.length + word.length + 1 > width) lines.push(word); else lines[lines.length - 1] = last ? `${last} ${word}` : word; return lines; }, ['']);
export const say = (cols, text, mark = '⏺') => wrap(text, Math.min(cols, 80) - 2).map((line, i) => `${i ? ' ' : mark} ${line}`);
export const asked = (cols, text) => wrap(text, cols - 2).map((line, i) => bar(cols, '48;2;55;55;60', `${i ? ' ' : '❯'} ${line}`));
export const call = (name, more) => `${green('⏺')} ${bold(name)}(${more})`;
export const code = (cols, n, text, sign = '') => (sign ? bar(cols, sign === '+' ? '48;2;30;74;38' : '48;2;92;32;44', `      ${n} ${sign}  ${text}`) : `      ${dim(n)}   ${text}`.slice(0, cols + 15));
// What the agent on the passkeys has said and done, `spent` seconds after it began its last step.
export const work = (cols, spent = 252, star = '✻') => [
  '', ...asked(cols, 'What is left before people can sign in without a password?'), '',
  '⏺ Two things are missing:', ...['1. Passkeys: the sign-in page only sends codes by email today.', '2. The account page has no list of a person\'s devices.', 'The second needs the first, so I would start with the passkeys.'].flatMap((line) => say(cols, line, ' ')), '',
  ...asked(cols, 'Go, and keep the email codes for devices without a passkey.'), '', ...say(cols, 'I\'ll read how sign-in works today, then add passkeys beside the email codes.'), '',
  call('Read', 'src/auth/session.ts'), '  ⎿  Read 184 lines', '', call('Search', 'pattern: "sendCode", path: "src"'), '  ⎿  Found 6 files', '',
  call('Write', 'src/auth/passkeys.ts'), '  ⎿  Wrote 71 lines to src/auth/passkeys.ts', ...['import { startAuthentication, startRegistration } from \'./webauthn\';', 'import { api } from \'../api\';', '', 'export async function signInWithPasskey(email: string) {'].map((line, i) => `     ${dim(`  ${i + 1}`)} ${line}`.slice(0, cols + 15)), dim('     … +67 lines (ctrl+o to expand)'), '',
  call('Update', 'src/pages/sign-in.tsx'), '  ⎿  Added 2 lines, removed 1 line', code(cols, 41, '<EmailField value={email} onChange={setEmail} />'),
  code(cols, 42, '<Button onClick={sendCode}>Email me a code</Button>', '-'), code(cols, 42, '<Button onClick={withPasskey}>Sign in with a passkey</Button>', '+'), code(cols, 43, '<Button quiet onClick={sendCode}>Email me a code</Button>', '+'), `      ${dim('44')} </Form>`, '',
  call('Bash', 'npm test -- auth'), `  ⎿  ${green('PASS')}  src/auth/passkeys.test.ts`, '     Tests:  14 passed, 14 total', '', ...say(cols, 'The tests pass. Next, the account page lists a person\'s passkeys, each with a name they can change and a way to remove it.'), '',
  `${orange(`${star} Adding the passkey list…`)} ${dim(`(${Math.floor(spent / MIN)}m ${spent % MIN}s · ↓ ${(11.8 + (spent - 252) * 0.03).toFixed(1)}k tokens · esc to interrupt)`.slice(0, Math.max(0, cols - 27)))}`, `  ⎿  ${dim('☒ Sign in with a passkey')}`, `     ☐ ${bold('Name and remove passkeys in the account page'.slice(0, cols - 7))}`, '     ☐ Keep the email codes as the fallback',
];
export const prompt = (cols, typed = '') => [dim('─'.repeat(cols)), ...wrap(typed, cols - 4).map((line, i, all) => `${i ? ' ' : dim('❯')} ${line}${i === all.length - 1 ? '\x1b[7m \x1b[0m' : ''}`), dim('─'.repeat(cols)), `  ${blue('⏵⏵ accept edits on')} ${dim('(shift+tab to cycle)')}`];
// The last lines that fit, and the prompt, or the question in its place, at the foot.
export function rowsOf({ cols, rows, lines = work(cols), end = prompt(cols) }) {
  const above = lines.slice(Math.max(0, lines.length - (rows - end.length - 1)));
  return [...above, ...Array(Math.max(0, rows - end.length - above.length)).fill(''), ...end];
}
export const terminal = (asks) => `\x1b[2J\x1b[?25l${rowsOf(asks).map((line, i) => (line ? `\x1b[${i + 1};1H${line}` : '')).join('')}`;
