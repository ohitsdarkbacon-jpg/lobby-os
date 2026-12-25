/* The whole interface. It asks core.py for data and actions through call(), and hears about changes through lobby.event(). */
const $ = i => document.getElementById(i);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const size = b => b >= 1e9 ? (b / 1e9).toFixed(b < 1e10 ? 1 : 0) + ' GB' : b >= 1e6 ? Math.round(b / 1e6) + ' MB' : Math.max(1, Math.round(b / 1e3)) + ' KB';
const hash = s => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);
const calm = matchMedia('(prefers-reduced-motion:reduce)');

/* ---- the link to the system ---- */
const bridge = window.LOBBY_CALL || (window.webkit?.messageHandlers?.lobby && (m => window.webkit.messageHandlers.lobby.postMessage(m)));
const live = !!bridge;
async function call(name, args = {}) {
  const r = live ? JSON.parse(await bridge(JSON.stringify({name, args}))) : await Demo.call(name, args);
  if (r.error) { toast(r.error, true); throw new Error(r.error); }
  if (r.ok?.say) toast(r.ok.say);
  return r.ok;
}
const go = (name, args) => call(name, args).catch(() => null);          /* the message was already shown */

/* ---- what is on screen ---- */
let S = {games: [], apps: [], downloads: [], jobs: [], windows: [], notes: [], pages: [], prefs: {}, power: 'max'};
let Q = {vol: 0, bri: null, wifi: {}, battery: null};
const U = {tab: 'games', sel: null, layer: null, page: [], over: false, away: false, pad: false, ask: null, folder: null, clip: null, popular: null, back: null, waitFor: null};
const jobs = new Map();
const game = () => S.games.find(g => g.id === U.sel) || S.games[0];
const running = () => S.games.filter(g => g.running);

/* Games without pictures each get a drawn scene, spread out so that neighbours rarely share one. */
const looks = {};
function shareScenes() {
  const used = SCENES.map(() => 0);
  for (const {id} of [...S.games].sort((a, b) => a.id < b.id ? -1 : 1)) {
    const own = SCENES.findIndex(s => id.endsWith(':' + s.id)), from = hash(id), order = SCENES.map((_, i) => (from + i) % SCENES.length), least = Math.min(...used);
    const i = own >= 0 ? own : order.find(n => used[n] === least);
    used[i]++; looks[id] = SCENES[i];
  }
}
const sceneFor = g => looks[g.id] || SCENES[hash(g.id) % SCENES.length];
document.addEventListener('error', e => { if (e.target.matches?.('.tile img,.app img')) e.target.remove(); }, true);      /* a picture that is missing shows what is under it */
const artUrl = (g, kind) => `lobby://ui/art/${encodeURIComponent(g.id)}/${kind}`;
$('defs').innerHTML = SCENES.map(s => `<g id="s-${s.id}">${s.art}</g>`).join('');

function toast(text, bad, sub, act) {
  const t = document.createElement('button');
  t.className = 'toast' + (bad ? ' bad' : '');
  t.innerHTML = esc(text) + (sub ? `<small>${esc(sub)}</small>` : '');
  t.onclick = () => { t.remove(); act?.(); };
  t.tabIndex = -1;
  $('toasts').append(t);
  while ($('toasts').children.length > 3) $('toasts').firstChild.remove();
  setTimeout(() => t.remove(), bad ? 7000 : 4500);
}

/* ---- games ---- */
let shown = null;
function paintArt(g) {
  const s = g ? sceneFor(g) : SCENES[0], key = g?.art ? g.id : s.id;
  if (key === shown) return;
  shown = key;
  const old = [...$('art').children];
  setTimeout(() => old.forEach(e => e.remove()), 460);
  const root = document.documentElement.style;
  root.setProperty('--n', s.n); root.setProperty('--a', s.a);
  const drawn = () => $('art').insertAdjacentHTML('beforeend', `<svg viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice"><use href="#s-${s.id}"/></svg>`);
  if (g?.art) {
    const img = new Image();
    img.onerror = () => { img.remove(); if (shown === key) { root.setProperty('--n', s.n); drawn(); } };
    img.onload = () => { const c = dark(img); if (c && shown === key) root.setProperty('--n', c); };
    img.src = artUrl(g, 'hero');
    root.setProperty('--n', '#12161c');
    $('art').append(img);
  } else drawn();
}
/* A dark version of a picture's average colour, for the text to sit on. */
function dark(img) {
  try {
    const c = document.createElement('canvas'); c.width = c.height = 8;
    const x = c.getContext('2d'); x.drawImage(img, 0, 0, 8, 8);
    const d = x.getImageData(0, 0, 8, 8).data, sum = [0, 0, 0];
    for (let i = 0; i < d.length; i += 4) for (let k = 0; k < 3; k++) sum[k] += d[i + k] / 64;
    const f = 34 / Math.max(34, .3 * sum[0] + .59 * sum[1] + .11 * sum[2]);
    return `rgb(${sum.map(v => Math.round(v * f)).join(' ')})`;
  } catch { return null; }
}
const tile = g => {
  const s = sceneFor(g), pic = `<svg viewBox="560 90 800 500" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><use href="#s-${s.id}"/></svg>`;
  return `<button class="tile" data-act="pick" data-id="${esc(g.id)}"><span>${pic}${g.art ? `<img loading="lazy" alt="" src="${artUrl(g, 'tile')}">` : g.icon ? `<img class="ico" loading="lazy" alt="" src="${artUrl(g, 'icon')}">` : ''}${g.running ? `<i>${g.paused ? 'Paused' : 'Running'}</i>` : ''}</span><em>${esc(g.name)}</em></button>`;
};
const ICON_PLAY = '<svg viewBox="0 0 20 22" aria-hidden="true"><path d="M2 1v20l17-10z"/></svg>';
function meta(g) {
  if (g.running) return g.paused ? 'Paused right where you left it' : 'Running now';
  if (!g.ready) return 'Still downloading in Steam';
  const h = g.minutes / 60, time = g.minutes < 1 ? 'Not played yet' : h < 1 ? `${g.minutes} minute${g.minutes > 1 ? 's' : ''} played` : `${h < 10 ? +h.toFixed(1) : Math.round(h)} hours played`;
  return time + (g.fps ? `, ${g.fps.avg} fps on this PC` : '');
}
function paintGames() {
  const g = game();
  if (g) U.sel = g.id;
  paintArt(g);
  $('name').textContent = g ? g.name : 'Add your first game';
  $('meta').textContent = g ? meta(g) : 'Sign in to Steam, or download any game. Lobby finds it in Downloads and installs it.';
  const html = g ? `<button class="play" data-act="play">${ICON_PLAY}${g.running ? 'Resume' : 'Play'}</button><button class="more" data-act="options">Options</button>`
    : `<button class="play" data-act="steam">Open Steam</button><button class="more" data-act="find">Find a game store</button>`;
  if ($('go').innerHTML !== html) keepFocus($('go'), html);
  keepFocus($('row'), S.games.map(tile).join(''));
  for (const t of $('row').children) t.setAttribute('aria-current', t.dataset.id === U.sel);
  const cards = [...jobs.values()].filter(j => j.state === 'working').map(j => `<div class="card"><b>${esc(j.title)}</b><span>${esc(j.text)}</span></div>`)
    .concat(S.downloads.slice(0, 2).map(d => `<div class="card"><b>${esc(d.name)}</b><span>${size(d.size)}, in Downloads</span><button class="big go" data-act="install" data-path="${esc(d.path)}">Install</button><button class="big" data-act="skip" data-path="${esc(d.path)}">Not now</button></div>`));
  keepFocus($('strip'), cards.join(''));
}
/* Redraw part of the page without losing the place of someone on a keyboard or controller. */
function keepFocus(box, html) {
  if (box.dataset.html === html) return;
  const a = document.activeElement, inside = box.contains(a), keep = inside && ['id', 'path', 'act', 'page', 'v'].map(k => a.dataset[k] ? `[data-${k}="${CSS.escape(a.dataset[k])}"]` : '').join(''), at = inside && [...box.querySelectorAll('button,input')].indexOf(a), x = box.scrollLeft, y = box.scrollTop;
  box.innerHTML = html; box.dataset.html = html; box.scrollLeft = x; box.scrollTop = y;
  if (inside) (keep && box.querySelector(keep) || box.querySelectorAll('button,input')[Math.max(0, at)] || box.querySelector('button'))?.focus({preventScroll: true});
}
function select(id) {
  if (id === U.sel) return;
  U.sel = id; paintGames();
  const t = $('row').querySelector('[aria-current=true]');
  t?.scrollIntoView({behavior: calm.matches ? 'auto' : 'smooth', inline: 'center', block: 'nearest'});
}
async function play(g, measure) {
  if (!g) return;
  closeLayer(true); U.home = false;
  if (!live && g.running && !g.paused) return;
  if (live) waiting(g.running ? '' : `Starting ${g.name}`);
  const known = S.windows.length;
  const r = await go('games.play', {id: g.id, ...(measure ? {measure: true} : {})});
  if (!r) return waiting('');
  if (g.running) front(false);
  U.waitFor = known;
  reload();
}
let waitTimer;
function waiting(text) {
  clearTimeout(waitTimer);
  $('wait').hidden = !text; $('wait-t').textContent = text;
  document.body.classList.toggle('away', !!text || U.away);
  if (text) waitTimer = setTimeout(() => waiting(''), 60000);
}

/* ---- apps ---- */
const TINT = ['#e2607f', '#c4482f', '#3d6f62', '#2f56c8', '#8f3f6c', '#0d6f80', '#a5342b', '#5b4bb0'];
const icon = a => `<span aria-hidden="true" style="background:${a.icon && live ? 'none' : TINT[hash(a.name) % TINT.length]}">${a.icon && live ? `<img alt="" src="lobby://ui/icon/${encodeURIComponent(a.icon)}">` : esc([...a.name][0])}</span>`;
async function paintApps() {
  const box = $('v-apps'), tools = S.apps.filter(a => a.tool);
  const grid = l => `<div class="apps">${l.map(a => `<button class="app" data-act="app" data-id="${esc(a.id)}">${icon(a)}${esc(a.name)}</button>`).join('')}</div>`;
  const draw = () => keepFocus(box, `<h2>Apps</h2><h3></h3>${grid(S.apps.filter(a => !a.tool))}`
    + (U.popular?.length ? `<h3>Get more, with one press</h3><div class="apps">${U.popular.map(a => `<button class="app" data-act="get" data-id="${esc(a.id)}" data-name="${esc(a.name)}">${icon({...a, icon: ''})}${esc(a.name)}<small>${esc(a.about)}</small></button>`).join('')}</div>` : '')
    + (tools.length ? `<h3><button class="more" data-act="tools">${U.tools ? 'Hide system tools' : 'System tools'}</button></h3>${U.tools ? grid(tools) : ''}` : ''));
  draw();
  U.popular = await go('apps.popular') || [];
  draw();
}

/* ---- files ---- */
const GLYPH = {
  folder: 'M3 5h6l2 2h10v12H3z', drive: 'M4 6h16v12H4zM7 14h3v2H7z', picture: 'M3 4h18v16H3zM6 17h12l-4-6-3 4-2-2z', video: 'M3 5h13v5l5-3v10l-5-3v5H3z', music: 'M9 4l11-2v13a3 3 0 1 1-2-3V6l-7 1.500V18a3 3 0 1 1-2-3z',
  document: 'M5 2h9l5 5v15H5zM8 11h8v1.500H8zM8 15h8v1.500H8z', install: 'M10 3h4v8h4l-6 6-6-6h4zM4 19h16v2H4z', archive: 'M3 4h18v5H3zM4 10h16v10H4zM10 12h4v2h-4z', file: 'M5 2h9l5 5v15H5z'};
const glyph = k => `<svg viewBox="0 0 24 24" fill-rule="evenodd" aria-hidden="true"><path fill-rule="evenodd" d="${GLYPH[k] || GLYPH.file}"/></svg>`;
let places = [];
async function openFolder(path) {
  const f = await go('files.list', path ? {path} : {});
  if (!f) return;
  U.folder = f;
  places = await go('files.places') || places;
  paintFiles();
  $('v-files').scrollTop = 0;
}
function paintFiles() {
  const f = U.folder;
  if (!f) return openFolder();
  keepFocus($('v-files'), `<div class="fbar"><h2>${esc(f.name)}</h2>${f.parent ? `<button class="big" data-act="folder" data-path="${esc(f.parent)}">Up</button>` : ''}
    ${U.clip ? `<button class="big go" data-act="paste">${U.clip.move ? 'Move' : 'Copy'} here</button><button class="big" data-act="unclip">Cancel</button>` : ''}<button class="big" data-act="newfolder">New folder</button></div>
    <div class="files"><div class="side">${places.map(p => `<button data-act="${p.path ? 'folder' : 'mount'}" data-path="${esc(p.path)}" data-id="${esc(p.device || '')}" aria-current="${p.path === f.path}">${esc(p.name)}</button>`).join('')}</div>
    <div>${f.items.map(i => `<div class="line"><button data-act="${i.kind === 'folder' ? 'folder' : 'file'}" data-path="${esc(i.path)}">${glyph(i.kind)}<b>${esc(i.name)}</b><small>${i.kind === 'folder' ? '' : size(i.size)}</small></button><button class="dots" data-act="fileopts" data-path="${esc(i.path)}" aria-label="Options for ${esc(i.name)}">⋯</button></div>`).join('') || '<p class="empty">Nothing in here yet.</p>'}
    ${f.more ? `<p class="empty">And ${f.more} more.</p>` : ''}</div></div>`);
}

/* ---- the panel: one place for everything else ---- */
const HINT = {quiet: 'Caps games at 30 fps. Cool, silent, longest battery.', balanced: 'Caps games at 60 fps. Good for almost everything.', max: 'No cap and full power. The most fps this PC can do.'};
const sw = (label, on, act, more = '') => `<button class="item" role="switch" aria-checked="${!!on}" data-act="${act}" ${more}><span>${label}</span><i></i></button>`;
const item = (label, act, more = '', sub = '', end = '') => `<button class="item" data-act="${act}" ${more}><span>${label}${sub ? `<small>${sub}</small>` : ''}</span>${end ? `<em>${end}</em>` : ''}</button>`;
const slider = (id, label, v, min) => `<div><label class="lab" for="${id}">${label}<span>${v}%</span></label><input type="range" id="${id}" min="${min}" max="100" step="5" value="${v}" style="--v:${(v - min) / (100 - min) * 100}%"></div>`;
const heading = (t, close = U.page.length < 2) => `<div class="head"><h2>${esc(t)}</h2><button class="bar" data-act="${close ? 'close' : 'pageback'}">${close ? 'Close' : 'Back'}</button></div>`;
const noWifi = () => Q.wifi.here === false;
const net = () => Q.wifi.name || (Q.wifi.wired ? 'Cable' : Q.wifi.on || noWifi() ? 'Not connected' : 'Off');

const PAGES = {
  main() {
    const g = running().find(x => !x.paused) || running()[0], others = S.windows.filter(w => !g || w.name !== g.name && !w.full);
    const fixed = g && g.kind === 'steam' && live ? ' For a game that is already open, start it again.' : '';
    return heading(g ? g.name : 'Quick panel') + (g ? `<div class="two"><button class="big go${U.over || U.away ? '' : ' wide'}" data-act="resume" data-id="${esc(g.id)}">Resume</button>${U.over || U.away ? '<button class="big" data-act="home">Home</button>' : ''}<button class="big wide" data-act="quit" data-id="${esc(g.id)}">Quit game</button></div>` : U.over ? '<div class="two"><button class="big go wide" data-act="home">Home</button></div>' : '')
      + `<div><div class="lab">Performance</div><div class="seg">${['quiet', 'balanced', 'max'].map(p => `<button data-act="power" data-v="${p}" aria-pressed="${p === S.power}">${p[0].toUpperCase() + p.slice(1)}</button>`).join('')}</div><p class="hint">${HINT[S.power]}${fixed}</p></div>`
      + slider('vol', 'Sound', Q.vol, 0) + (Q.bri === null ? '' : slider('bri', 'Brightness', Q.bri, 20))
      + (others.length && !(g && !live) ? `<div class="list">${others.map(w => `<div class="pair">${item(esc(w.name || w.app), 'window', `data-id="${esc(w.id)}"`)}<button class="dots" data-act="winclose" data-id="${esc(w.id)}" aria-label="Close ${esc(w.name)}">×</button></div>`).join('')}</div>` : '')
      + `<div class="two">${[['wifi', noWifi() ? 'Internet' : 'Wi-Fi', esc(net())], ['bt', 'Bluetooth', Q.bt ? 'On' : 'Off'], ['screen', 'Screen', 'Size, Hz, HDR'], ['settings', 'More', 'All settings']].map(([p, t, s]) => `<button class="big" data-act="page" data-page="${p}">${t}<small>${s}</small></button>`).join('')}</div>`
      + `<div class="two foot"><button class="big" data-act="sleep">Sleep</button><button class="big" data-act="off">Shut down</button></div>`;
  },
  settings() {
    const notes = S.notes.length;
    return heading('More') + `<div class="list">${sw('Show fps in games', S.prefs.fps, 'pref', 'data-v="fps"')}${sw('Pause games when I leave them', S.prefs.autopause, 'pref', 'data-v="autopause"')}${sw('Do not disturb', S.prefs.dnd, 'pref', 'data-v="dnd"')}</div>
      <div class="list">${item('Speakers and microphone', 'page', 'data-page="sound"')}${item('Notifications', 'page', 'data-page="notes"', '', notes ? notes : 'None')}${item('Updates and storage', 'page', 'data-page="system"')}${item('Take a screenshot', 'shot')}</div>
      <div class="list">${item('Every other setting', 'setting', '', 'Mouse, keyboard, printers, users, VPN and more')}${item('Lock', 'pw', 'data-v="lock"')}${item('Log out', 'pw', 'data-v="logout"')}${item('Restart', 'pw', 'data-v="restart"')}${item('Classic desktop', 'classic', '', 'A taskbar and floating windows')}</div>`;
  },
  async wifi() {
    if (noWifi()) return heading('Internet') + `<p>${Q.wifi.wired ? 'You are online with a cable. This PC has no Wi-Fi.' : 'This PC has no Wi-Fi. Plug in a network cable.'}</p>`;
    const list = Q.wifi.on ? await go('wifi.list') || [] : [];
    return heading('Wi-Fi') + `<div class="list">${sw('Wi-Fi', Q.wifi.on, 'wifion')}</div><div class="list">${list.map(w => `<button class="item${w.used ? ' used' : ''}" data-act="wifi" data-id="${esc(w.name)}" data-v="${w.used ? 'used' : w.work ? 'work' : w.locked && !w.saved ? 'locked' : 'open'}"><span>${esc(w.name)}<small>${w.used ? 'Connected' : w.saved ? 'Saved' : w.locked ? 'Needs a password' : 'Open to everyone'}</small></span><em>${w.signal > 66 ? 'Strong' : w.signal > 33 ? 'Okay' : 'Weak'}</em></button>`).join('')}</div>`
      + (Q.wifi.on && !list.length ? '<p>No networks found nearby.</p>' : '');
  },
  async bt() {
    const list = Q.bt ? await go('bt.list') || [] : [];
    return heading('Bluetooth') + `<div class="list">${sw('Bluetooth', Q.bt, 'bton')}</div><div class="list">${list.map(d => `<button class="item${d.on ? ' used' : ''}" data-act="bt" data-id="${esc(d.id)}" data-v="${d.on ? 'disconnect' : 'connect'}"><span>${esc(d.name)}<small>${d.on ? 'Connected' : d.paired ? 'Not connected' : 'New'}</small></span>${d.battery === null ? '' : `<em>${d.battery}%</em>`}</button>`).join('')}</div>`
      + (Q.bt ? '<button class="big" data-act="btscan">Look for new devices</button><p class="hint">Put the controller or headphones in pairing mode first.</p>' : '');
  },
  async sound() {
    const s = await go('sound.list') || {out: [], in: []};
    const rows = (l, mic) => `<div class="list">${l.map(x => `<button class="item${x.used ? ' used' : ''}" data-act="sound" data-id="${esc(x.id)}" data-v="${mic}"><span>${esc(x.name)}</span></button>`).join('') || '<p>None found.</p>'}</div>`;
    return heading('Sound') + `<div><div class="lab">Play sound on</div>${rows(s.out, '')}</div><div><div class="lab">Microphone</div>${rows(s.in, 'mic')}</div>`;
  },
  async screen() {
    const l = await go('screen.list') || [];
    return heading('Screen') + (l.map(s => `<div><div class="lab">${esc(s.name)}</div><div class="list">${s.modes.slice(0, 8).map(m => `<button class="item${m.id === s.now?.id ? ' used' : ''}" data-act="mode" data-id="${esc(s.id)}" data-v="${esc(m.id)}"><span>${m.w} × ${m.h}</span><em>${m.hz} Hz</em></button>`).join('')}</div></div>
      <div class="list">${sw('HDR', s.hdr, 'hdr', `data-id="${esc(s.id)}"`)}</div><div><div class="lab">Size of everything</div><div class="seg">${[1, 1.25, 1.5].map(x => `<button data-act="scale" data-id="${esc(s.id)}" data-v="${x}" aria-pressed="${Math.abs(s.scale - x) < .01}">${x * 100}%</button>`).join('')}</div></div>`).join('') || '<p>No screen settings were found.</p>');
  },
  async system() {
    const [v, d] = await Promise.all([go('update.status'), go('storage')]);
    return heading('Updates and storage') + `<div><p class="result">${size(d?.free || 0)} free</p><p>of ${size(d?.size || 0)}</p></div><div><div class="lab">Version ${esc(v?.version || 'unknown')}</div>${v?.waiting ? '<p>A new version is ready. Restart to switch to it.</p>' : '<p>Updates install by themselves and never interrupt a game.</p>'}</div>
      <div class="list">${v?.waiting ? item('Restart now', 'pw', 'data-v="restart"') : item('Check for updates', 'update')}${v?.undo ? item('Undo the last update', 'undo', '', 'Goes back to the version that worked') : ''}</div>`;
  },
  notes: () => heading('Notifications') + (S.notes.length ? `<div class="list">${S.notes.map(n => `<div class="item"><span>${esc(n.title)}<small>${esc(n.text)}</small></span></div>`).join('')}</div><button class="big" data-act="clearnotes">Clear all</button>` : '<p>Nothing new.</p>'),
  options() {
    const g = game(), id = `data-id="${esc(g.id)}"`, own = /^(windows|linux):/.test(g.id);
    return heading(g.name, true) + (g.fps ? `<div><p class="result">${g.fps.avg} fps</p><p>on average, and ${g.fps.low} fps in the slowest moments</p></div>` : '')
      + `<div class="list">${item('Measure fps', 'measure', id, 'Starts the game and measures one minute of play')}${own ? sw('Fps boost<small>Many more fps, slightly softer picture</small>', g.boost, 'boost', id) : ''}${g.kind === 'windows' ? item('It does not work', 'fix', id, 'Tries another way to run it') : ''}</div>
      <div class="list">${g.running ? item('Quit game', 'quit', id) : ''}${own ? item('Show its files', 'gamefiles', id) + item('Move to Apps', 'toapps', id) : ''}${item('Hide from this list', 'hide', id)}${item('Uninstall', 'uninstall', id, '', g.size ? size(g.size) : '')}</div>`;
  },
  appopts() {
    const a = S.apps.find(x => x.id === U.app);
    return heading(a.name, true) + `<div class="list">${item('Open', 'app', `data-id="${esc(a.id)}"`)}${a.windows ? item('Move to Games', 'toapps', `data-id="${esc(a.id)}"`) : ''}${a.removable ? item('Uninstall', 'appremove', `data-id="${esc(a.id)}"`) : ''}</div>`;
  },
  fileopts() {
    const i = U.folder.items.find(x => x.path === U.file), p = `data-path="${esc(i.path)}"`;
    return heading(i.name, true) + `<div class="list">${item('Open', i.kind === 'folder' ? 'folder' : 'file', p)}${i.kind === 'archive' ? item('Unpack here', 'unpack', p) + item('Install as a game', 'install', p) : ''}${item('Copy', 'copy', p)}${item('Move', 'cut', p)}${item('Rename', 'rename', p)}${item('Delete', 'trash', p, '', i.size ? size(i.size) : '')}</div>`;
  },
};
let turn = 0;
async function paintPanel(focus) {
  const mine = ++turn, html = await PAGES[U.page.at(-1)]();
  if (mine !== turn || U.layer !== 'panel') return;
  keepFocus($('panel-in'), html);
  if (focus) ['.go', '.used', '[aria-pressed=true]', '.item', 'button'].map(s => $('panel-in').querySelector(s)).find(Boolean)?.focus();      /* the likeliest choice */
}
function openPanel(page = 'main') {
  if (U.layer === 'find') $('find').hidden = true;
  if (U.layer !== 'panel') U.back = document.activeElement;
  U.layer = 'panel'; U.page = [page];
  $('panel').hidden = false; $('panel-in').dataset.html = ''; $('panel-in').innerHTML = '';
  lock();
  paintPanel(true);
  refreshStatus();
}
const toPage = p => { U.page.push(p); paintPanel(true); };
const pageBack = () => { if (U.page.length > 1) { U.page.pop(); paintPanel(true); } else closeLayer(); };

/* ---- find ---- */
/* How many of the words are in a text. Whole words count a little more than beginnings, and "stuttering" finds "stutter". */
const has = (words, text) => { const t = text.toLowerCase().split(/[^\p{L}\p{N}]+/u); return words.reduce((n, w) => n + (t.includes(w) ? 1.2 : t.some(x => x.startsWith(w) || x.length > 3 && w.startsWith(x)) ? 1 : 0), 0); };
/* Words that say nothing about what someone wants, unless they are all there is. */
const SMALL = new Set('a an and are at be can cannot cant do does doesn don for game games get has have how i in is isn it its keeps make me my no not of on open please s so t the this to too very want what when why with won you'.split(' '));
function things() {
  const mode = m => () => { S.power = m; go('power.mode', {mode: m}); closeLayer(); toast(HINT[m]); };
  const page = p => () => openPanel(p), pw = v => () => { closeLayer(); power(v); };
  return [
    ...S.games.map(g => ({t: g.name, s: g.running ? 'Resume' : 'Play', f: () => { U.sel = g.id; setTab('games'); play(g); }})),
    ...S.apps.map(a => ({t: a.name, s: 'Open', k: a.words, f: () => openApp(a.id)})),
    {t: 'Max performance', s: S.power === 'max' ? 'On now' : 'Turn on', k: 'laggy lag slow fps faster speed stutter boost choppy frames', f: mode('max')},
    {t: 'Quiet mode', s: S.power === 'quiet' ? 'On now' : 'Turn on', k: 'loud fan noise hot heat battery cool silent', f: mode('quiet')},
    {t: 'Balanced mode', s: S.power === 'balanced' ? 'On now' : 'Turn on', k: 'normal default performance', f: mode('balanced')},
    {t: 'Wi-Fi', s: net(), k: 'wifi internet network online offline connection password', f: page('wifi')},
    {t: 'Bluetooth', s: Q.bt ? 'On' : 'Off', k: 'connect controller headphones pair wireless', f: page('bt')},
    {t: 'Speakers and microphone', s: 'Settings', k: 'audio sound output headset no sound mic', f: page('sound')},
    {t: 'Screen', s: 'Settings', k: 'resolution refresh rate hz hertz hdr monitor display scale bigger text', f: page('screen')},
    {t: 'Volume and brightness', s: 'Quick panel', k: 'quieter louder dark bright sound', f: page('main')},
    {t: 'Show fps in games', s: S.prefs.fps ? 'On now' : 'Off now', k: 'counter frames', f: () => { closeLayer(); pref('fps', !S.prefs.fps); }},
    {t: 'Do not disturb', s: S.prefs.dnd ? 'On now' : 'Off now', k: 'notifications mute popups messages', f: () => { closeLayer(); pref('dnd', !S.prefs.dnd); }},
    {t: 'Updates and storage', s: 'Settings', k: 'update upgrade disk space full version undo rollback', f: page('system')},
    {t: 'Take a screenshot', s: 'Do it', k: 'picture capture print screen', f: shot},
    ...S.pages.map(p => ({t: p.name, s: 'Settings', k: p.words, f: () => { closeLayer(); leave(); go('settings.page', {page: p.page}); }})),
    {t: 'Sleep', s: 'Power', k: 'suspend', f: pw('sleep')}, {t: 'Restart', s: 'Power', k: 'reboot', f: pw('restart')}, {t: 'Shut down', s: 'Power', k: 'turn off exit', f: pw('off')},
  ];
}
/* Sums such as 12*4.5 or (3+4)/2. Only digits and operators get this far. */
const sum = q => { if (!/^[\d\s.+\-*/()]+$/.test(q) || !/\d\s*[+\-*/]\s*[\d(.]/.test(q)) return null; try { const v = Function(`return(${q})`)(); return Number.isFinite(v) ? +v.toFixed(10) : null; } catch { return null; } };
let found = [], searchTimer, searchTurn = 0;
function hits(extra = []) {
  const q = $('q').value.trim(), all = q.toLowerCase().replace(/wi-fi/g, 'wifi').split(/[^\p{L}\p{N}]+/u).filter(Boolean), told = all.filter(w => !SMALL.has(w)), words = told.length ? told : all, total = sum(q);
  const rows = things().map(o => ({o, n: !words.length ? 1 : has(words, o.t) * 3 + has(words.filter(w => w.length > 2), o.k || '') * 2})).filter(x => x.n);
  found = rows.sort((a, b) => b.n - a.n).map(x => x.o).slice(0, words.length ? 9 : 40);
  if (total !== null) found.unshift({t: `= ${total}`, s: 'Copy', f: () => { navigator.clipboard?.writeText(String(total)).then(() => toast('Copied'), () => toast('Could not copy', true)); }});
  found.push(...extra);
  if (q.length > 1 && total === null) found.push({t: `Search the web for “${q}”`, s: 'Browser', f: () => web(q)});
  $('hits').innerHTML = found.map((o, i) => `<li><button data-act="hit" data-v="${i}" class="${i ? '' : 'first'}">${esc(o.t)}<small>${esc(o.s)}</small></button></li>`).join('');
}
function onQuery() {
  hits();
  clearTimeout(searchTimer);
  const q = $('q').value.trim(), mine = ++searchTurn;
  if (q.length < 3) return;
  searchTimer = setTimeout(async () => {                              /* new apps arrive a moment later */
    const l = await go('apps.search', {q}) || [];
    if (mine === searchTurn && U.layer === 'find' && !$('hits').contains(document.activeElement)) hits(l.map(a => ({t: `Get ${a.name}`, s: a.about.slice(0, 46) || 'Install', f: () => { closeLayer(); getApp(a.id, a.name); }})));
  }, 450);
}
function openFind(text = '') {
  if (U.layer === 'panel') $('panel').hidden = true;
  if (!U.layer) U.back = document.activeElement;
  U.layer = 'find'; $('find').hidden = false; $('q').value = text;
  lock(); $('q').focus(); onQuery();
  if (U.pad) keyboard($('q'));
}
const web = q => { closeLayer(); if (live && !S.apps.some(a => a.browser)) return toast('There is no web browser yet', true, 'Get Firefox under Apps'); leave(); const u = 'https://duckduckgo.com/?q=' + encodeURIComponent(q); live ? location.assign(u) : toast('In the real OS this opens your browser'); };

/* ---- layers, and moving between Lobby and what runs behind it ---- */
function lock() {
  $('home').inert = !!(U.layer || U.ask || U.away); $('game').inert = !!(U.layer || U.ask);
  $('find').inert = $('panel').inert = !!U.ask;
  document.body.classList.toggle('over', U.over); document.body.classList.toggle('away', U.away || !$('wait').hidden);
}
function front(on) { if (live) go('shell.front', {front: on}); }
/* Lobby steps aside for a window that is about to open. */
function leave() { U.over = false; U.away = false; lock(); front(false); }
function closeLayer(stay) {
  if (!U.layer) return;
  $('find').hidden = $('panel').hidden = $('osk').hidden = true;
  U.layer = null;
  if (U.over) { U.over = false; if (!stay) front(false); }
  lock();
  if (!live && U.away && !stay) Runner.show(true);
  else if (U.back?.isConnected) U.back.focus({preventScroll: true});
  else focusHome();
}
async function goHome() {
  U.over = false; U.away = false; U.home = true;
  closeLayer(true);
  $('game').hidden = true; if (!live) Runner.show(false);
  U.sel = running()[0]?.id ?? U.sel;
  setTab('games'); lock(); ready();
  await reload();
  const g = running().find(x => !x.paused);
  if (!g || !S.prefs.autopause || !U.home) return;
  U.sel = g.id; paintGames();
  await go('games.pause', {id: g.id});
  U.home ? reload() : play({...g, paused: true});      /* Resume was already pressed while the game was being paused */
}
/* One press of Enter or A plays, or goes back into the game. */
function ready() { $('go').firstChild?.focus({preventScroll: true}); }
function focusHome() { ($('v-' + U.tab).querySelector('[aria-current=true],.app,.line button') || $('go').firstChild)?.focus({preventScroll: true}); }
function setTab(t) {
  if (t !== U.tab) U.tab = t;
  document.body.dataset.tab = t;
  for (const b of $('tabs').children) b.setAttribute('aria-current', b.dataset.v === t);
  for (const v of ['games', 'apps', 'files']) $('v-' + v).hidden = v !== t;
  t === 'games' ? paintGames() : t === 'apps' ? paintApps() : openFolder(U.folder?.path);
}

/* ---- questions ---- */
function ask({title, text = '', input, value = '', secret, yes = 'OK', no = 'Cancel', choices}) {
  return new Promise(done => {
    const from = document.activeElement;
    $('ask-in').innerHTML = `<h2 id="ask-t">${esc(title)}</h2>${text ? `<p>${esc(text)}</p>` : ''}${input ? `<input class="field" id="ask-i" aria-label="${esc(input)}" placeholder="${esc(input)}" autocomplete="off" type="${secret ? 'password' : 'text'}">` : ''}
      ${choices ? `<div class="list">${choices.map((c, i) => `<button type="button" class="item" data-choice="${i}"><span>${esc(c)}</span></button>`).join('')}</div>` : ''}
      <div class="two">${choices ? '' : `<button class="big go">${esc(yes)}</button>`}<button type="button" class="big${choices ? ' wide' : ''}" data-no>${esc(no)}</button></div>`;
    const end = v => { $('ask').hidden = $('osk').hidden = true; U.ask = null; lock(); from?.isConnected && from.focus({preventScroll: true}); done(v); };
    U.ask = () => end(null);
    $('ask').hidden = false; lock();
    $('ask-in').onsubmit = e => { e.preventDefault(); end(input ? $('ask-i').value : true); };
    $('ask-in').onclick = e => { const b = e.target.closest('button'); if (b?.dataset.choice) end(+b.dataset.choice); else if (b && 'no' in b.dataset) end(null); };
    if (input) { $('ask-i').value = value; $('ask-i').focus(); $('ask-i').select(); if (U.pad) keyboard($('ask-i')); }
    else $('ask-in').querySelector('button').focus();
  });
}

/* ---- typing with a controller ---- */
const KEYS = ['1234567890', 'qwertyuiop', 'asdfghjkl', 'zxcvbnm'], SIGNS = ['1234567890', '!@#$%^&*()', '-_=+[]{}\\|', ';:\'",.<>/?'];
let oskFor = null, caps = false, signs = false;
function keyboard(field) {
  oskFor = field; $('osk').hidden = false;
  $('osk').innerHTML = (signs ? SIGNS : KEYS).map(r => `<div>${[...r].map(c => `<button data-key="${esc(caps ? c.toUpperCase() : c)}">${esc(caps ? c.toUpperCase() : c)}</button>`).join('')}</div>`).join('')
    + '<div><button data-key="shift">Shift</button><button data-key="signs">?#+</button><button data-key="space">Space</button><button data-key="del">Delete</button><button data-key="done">Done</button></div>';
  $('osk').querySelectorAll('button')[14].focus();
}
$('osk').onclick = e => {
  const k = e.target.dataset.key; if (!k) return;
  if (k === 'done') { $('osk').hidden = true; const h = oskFor === $('q') ? $('hits').querySelector('button') : oskFor.form?.querySelector('.go'); return h?.focus(); }
  if (k === 'shift' || k === 'signs') { k === 'shift' ? caps = !caps : signs = !signs; keyboard(oskFor); return $('osk').querySelector(`[data-key=${k}]`).focus(); }
  oskFor.value = k === 'del' ? oskFor.value.slice(0, -1) : oskFor.value + (k === 'space' ? ' ' : k);
  if (oskFor === $('q')) onQuery();
};

/* ---- everything a button can do ---- */
const pref = async (name, value) => { S.prefs[name] = value; await go('pref', {name, value}); if (U.layer === 'panel') paintPanel(); };
const shot = async () => { closeLayer(); setTimeout(() => go('shot').then(() => U.tab === 'files' && openFolder(U.folder?.path)), 400); };
const openApp = id => { closeLayer(true); leave(); go('apps.open', {id}); };
const getApp = (id, name) => go('apps.install', {id, name});
async function power(what) {
  if (what !== 'sleep' && what !== 'lock' && running().length && !await ask({title: `${running()[0].name} is still running`, text: 'Anything you have not saved in the game will be lost.', yes: 'Do it anyway'})) return;
  closeLayer(true);
  go('power', {what});
}
async function transfer() { const c = U.clip; U.clip = null; await go(c.move ? 'files.move' : 'files.copy', {path: c.path, to: U.folder.path}); openFolder(U.folder.path); }
const closeThen = fn => el => { closeLayer(); fn(el); };

const ACTS = {
  tab: el => setTab(el.dataset.v), find: () => openFind(), panel: () => { if (U.away && !live) Runner.show(false); openPanel(); }, close: () => closeLayer(), pageback: pageBack,
  pick: el => el.dataset.id === U.sel ? play(game()) : select(el.dataset.id), play: () => play(game()), options: () => openPanel('options'),
  steam: () => { const s = S.apps.find(a => /^(steam|Steam)$/.test(a.name)); s ? openApp(s.id) : openFind('steam'); },
  install: el => { closeLayer(); go('games.install', {path: el.dataset.path}).then(reload); setTab('games'); }, skip: el => go('downloads.skip', {path: el.dataset.path}).then(reload),
  tools: () => { U.tools = !U.tools; paintApps(); }, app: el => openApp(el.dataset.id), get: el => getApp(el.dataset.id, el.dataset.name),
  folder: el => { closeLayer(); if (U.tab !== 'files') { U.folder = null; setTab('files'); } openFolder(el.dataset.path); }, file: el => { const p = el.dataset.path; closeLayer(); if (!/\.(exe|msi|appimage|flatpakref)$/i.test(p)) leave(); go('files.open', {path: p}); },
  mount: async el => { const d = await go('files.mount', {device: el.dataset.id}); if (d?.path) openFolder(d.path); },
  newfolder: async () => { const name = await ask({title: 'New folder', input: 'Name', yes: 'Create'}); if (name) { await go('files.mkdir', {path: U.folder.path, name}); openFolder(U.folder.path); } },
  fileopts: el => { U.file = el.dataset.path; openPanel('fileopts'); }, paste: transfer, unclip: () => { U.clip = null; paintFiles(); },
  copy: closeThen(el => { U.clip = {path: el.dataset.path}; paintFiles(); toast('Now open the folder it should go to'); }), cut: closeThen(el => { U.clip = {path: el.dataset.path, move: true}; paintFiles(); toast('Now open the folder it should go to'); }),
  rename: closeThen(async el => { const old = el.dataset.path.split('/').pop(), name = await ask({title: 'Rename', input: 'Name', value: old, yes: 'Rename'}); if (name && name !== old) { await go('files.rename', {path: el.dataset.path, name}); openFolder(U.folder.path); } }),
  trash: closeThen(async el => { await go('files.trash', {path: el.dataset.path}); openFolder(U.folder.path); }), unpack: closeThen(async el => { await go('files.unpack', {path: el.dataset.path}); openFolder(U.folder.path); }),
  page: el => toPage(el.dataset.page), power: async el => { S.power = el.dataset.v; paintPanel(); await go('power.mode', {mode: S.power}); },
  resume: el => { const g = S.games.find(x => x.id === el.dataset.id); if (g.paused) play(g); else if (!live && U.away) closeLayer(); else { closeLayer(true); live ? leave() : play({...g, paused: true}); } },
  home: goHome, quit: async el => { await go('games.quit', {id: el.dataset.id}); U.away = false; U.over = false; closeLayer(true); $('game').hidden = true; lock(); ready(); reload(); },
  sleep: () => power('sleep'), off: () => power('off'), pw: el => power(el.dataset.v), shot, classic: async () => { if (await ask({title: 'Switch to the classic desktop?', text: 'You get a taskbar and floating windows. Open the Lobby app there to come back.', yes: 'Switch'})) { closeLayer(); go('classic'); } },
  pref: el => pref(el.dataset.v, !S.prefs[el.dataset.v]), setting: () => { closeLayer(); leave(); go('settings.page'); }, clearnotes: async () => { await go('notes.clear'); S.notes = []; paintPanel(); },
  window: el => { closeLayer(true); leave(); go('win.use', {id: el.dataset.id}); }, winclose: async el => { await go('win.close', {id: el.dataset.id}); S.windows = S.windows.filter(w => w.id !== el.dataset.id); paintPanel(); },
  wifion: async () => { await go('wifi.on', {on: !Q.wifi.on}); await refreshStatus(); },
  wifi: async el => {
    const name = el.dataset.id, v = el.dataset.v;
    if (v === 'work') { closeLayer(); leave(); return go('settings.page', {page: 'kcm_networkmanagement'}); }
    if (v === 'used') { if (await ask({title: name, text: 'You are connected to this network.', yes: 'Forget it', no: 'Keep it'})) await go('wifi.forget', {name}); }
    else { const password = v === 'locked' ? await ask({title: name, input: 'Password', secret: true, yes: 'Connect'}) : ''; if (password === null) return; toast(`Connecting to ${name}`); await go('wifi.connect', {name, password}); }
    refreshStatus();
  },
  bton: async () => { await go('bt.on', {on: !Q.bt}); await refreshStatus(); }, btscan: async el => { el.textContent = 'Looking…'; await go('bt.list', {scan: true}); $('panel-in').dataset.html = ''; paintPanel(); },
  bt: async el => { el.querySelector('small').textContent = 'One moment'; await go('bt.use', {id: el.dataset.id, action: el.dataset.v}); $('panel-in').dataset.html = ''; paintPanel(); },
  sound: async el => { await go('sound.use', {id: el.dataset.id, ...(el.dataset.v ? {mic: true} : {})}); paintPanel(); },
  mode: async el => {
    const id = el.dataset.id, r = await go('screen.set', {id, mode: el.dataset.v});
    if (!r) return;
    paintPanel();
    const t = setTimeout(() => U.ask?.(), 12000), keep = await ask({title: 'Keep this?', text: 'It changes back by itself in 12 seconds.', yes: 'Keep it', no: 'Change it back'});
    clearTimeout(t);
    if (!keep && r.before) { await go('screen.set', {id, mode: r.before}); paintPanel(); }
  },
  hdr: async el => { await go('screen.set', {id: el.dataset.id, hdr: el.getAttribute('aria-checked') !== 'true'}); paintPanel(); }, scale: async el => { await go('screen.set', {id: el.dataset.id, scale: +el.dataset.v}); paintPanel(); },
  update: () => { closeLayer(); go('update.now'); }, undo: async () => { if (await ask({title: 'Undo the last update?', text: 'Your games and files stay as they are.', yes: 'Undo it'})) go('update.undo'); },
  measure: async () => { const g = game(); if (g.running) return toast('Quit the game first, then measure', true); closeLayer(true); toast('Play for at least 80 seconds, then quit', false, 'The result shows up in Options'); play(g, true); },
  boost: async el => { await go('games.boost', {id: el.dataset.id}); await reload(); paintPanel(); }, fix: async el => { closeLayer(); go('games.fix', {id: el.dataset.id}); },
  gamefiles: async el => { const r = await go('games.folder', {id: el.dataset.id}); if (r) { closeLayer(); U.folder = {path: r.path}; setTab('files'); } }, toapps: async el => { closeLayer(); await go('games.app', {id: el.dataset.id}); await reload(); },
  hide: async el => { closeLayer(); await go('games.hide', {id: el.dataset.id}); reload(); },
  uninstall: async el => { const g = game(); if (await ask({title: `Uninstall ${g.name}?`, text: g.kind === 'steam' ? 'Steam removes it.' : 'It goes to the trash together with its saves.', yes: 'Uninstall'})) { closeLayer(); await go('games.remove', {id: el.dataset.id}); reload(); } },
  appremove: async el => { const a = S.apps.find(x => x.id === el.dataset.id); if (await ask({title: `Uninstall ${a.name}?`, yes: 'Uninstall'})) { closeLayer(); await go(a.windows ? 'games.remove' : 'apps.remove', {id: a.id}); reload(); } },
  hit: el => found[+el.dataset.v]?.f(),
};
document.addEventListener('click', e => { const el = e.target.closest('[data-act]'); if (el) ACTS[el.dataset.act]?.(el); else if (e.target === $('find') || e.target === $('panel')) closeLayer(); else if (e.target === $('ask')) U.ask?.(); });
document.addEventListener('contextmenu', e => { const el = e.target.closest('.tile,.app,.line'); e.preventDefault(); if (el) optionsFor(el); });
$('panel-in').addEventListener('input', e => { const v = +e.target.value, k = e.target.id, min = +e.target.min; Q[k] = v; e.target.style.setProperty('--v', (v - min) / (100 - min) * 100 + '%'); e.target.previousElementSibling.lastChild.textContent = v + '%'; clearTimeout(e.target.t); e.target.t = setTimeout(() => go(k, {value: v}), 60); });
$('q').addEventListener('input', onQuery);
$('cv').addEventListener('pointerdown', () => Runner.jump());
function optionsFor(el) {
  if (el.matches('.tile')) { U.sel = el.dataset.id; paintGames(); openPanel('options'); }
  else if (el.matches('.app') && el.dataset.act === 'app') { U.app = el.dataset.id; openPanel('appopts'); }
  else if (el.matches('.line')) ACTS.fileopts(el.querySelector('[data-act=fileopts]'));
}

/* ---- keyboard and controller: the same few actions ---- */
const layer = () => !$('osk').hidden ? $('osk') : U.ask ? $('ask') : U.layer ? $(U.layer) : $('home');
const targets = () => [...layer().querySelectorAll('button,input')].filter(e => !e.disabled && e.offsetParent && !e.closest('[hidden]'));
/* Go to the nearest control in a direction, wherever it is. */
function move(dir) {
  const a = document.activeElement, l = targets();
  if (!l.includes(a)) return (l.find(e => e.matches('[aria-current=true]:not(#tabs *)')) || l[0])?.focus();
  if (a.type === 'range' && (dir === 'left' || dir === 'right')) { dir === 'left' ? a.stepDown() : a.stepUp(); return a.dispatchEvent(new Event('input', {bubbles: true})); }
  const r = a.getBoundingClientRect(), side = dir === 'left' || dir === 'right', fwd = dir === 'right' || dir === 'down';
  let best = null, cost = Infinity;
  for (const e of l) {
    if (e === a) continue;
    const b = e.getBoundingClientRect(), [s0, s1, t0, t1] = side ? [r.left, r.right, b.left, b.right] : [r.top, r.bottom, b.top, b.bottom], [p0, p1, q0, q1] = side ? [r.top, r.bottom, b.top, b.bottom] : [r.left, r.right, b.left, b.right];
    const ahead = fwd ? t0 - s1 : s0 - t1;
    if (ahead < -8) continue;
    const apart = Math.max(0, q0 - p1, p0 - q1), c = Math.max(0, ahead) + apart * (side ? 8 : 2) + Math.abs((p0 + p1) - (q0 + q1)) * .05;
    if (c < cost) { cost = c; best = e; }
  }
  if (!best) return;
  if (!side && $('row').contains(best)) best = $('row').querySelector('[aria-current=true]') || best;      /* down goes to the chosen game, up goes to Play */
  if (dir === 'up' && $('row').contains(a)) best = $('go').firstChild || best;
  best.focus();
  if (best.matches('.tile')) select(best.dataset.id); else best.scrollIntoView({block: 'nearest', inline: 'nearest'});
}
function act(a) {
  if (!$('off').hidden) return wake();
  if (!live && U.away && !U.layer && !U.ask) { if (a === 'ok') Runner.jump(); else if (a === 'back' || a === 'menu' || a === 'guide') { if (S.windows.length) lobby.event('windows', []); else ACTS.panel(); } return; }
  if (['left', 'right', 'up', 'down'].includes(a)) return move(a);
  if (a === 'ok') { const e = document.activeElement; if (!targets().includes(e)) return move('down'); return e.matches('input:not([type=range])') ? keyboard(e) : e.click(); }
  if (a === 'back') {
    if (!$('osk').hidden) { $('osk').hidden = true; return oskFor?.focus(); }
    if (U.ask) return U.ask();
    if (!$('wait').hidden) return waiting('');
    if (U.layer) return U.layer === 'panel' ? pageBack() : closeLayer();
    if (U.tab === 'files' && U.folder?.parent) return openFolder(U.folder.parent);
    return setTab('games'), focusHome();
  }
  if (U.ask) return;
  if (a === 'menu' || a === 'guide') return U.layer === 'panel' ? closeLayer() : openPanel();
  if (a === 'find') return U.layer === 'find' ? closeLayer() : openFind();
  if (a === 'options' && !U.layer) { const el = document.activeElement?.closest('.tile,.app,.line'); return el ? optionsFor(el) : U.tab === 'games' && game() && openPanel('options'); }
  if ((a === 'prev' || a === 'next') && !U.layer) { const t = ['games', 'apps', 'files'], i = t.indexOf(U.tab) + (a === 'next' ? 1 : -1); if (t[i]) { setTab(t[i]); focusHome(); } }
}
const KEY = {ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down', Escape: 'back'};
addEventListener('keydown', e => {
  U.pad = false;
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (!$('off').hidden) { e.preventDefault(); return wake(); }
  const field = e.target.matches('input:not([type=range])'), playing = !live && U.away && !U.layer && !U.ask;
  if (playing && (e.key === ' ' || e.key === 'Enter' || e.key === 'ArrowUp')) { e.preventDefault(); if (!e.repeat) act('ok'); return; }
  if (e.key === 'Tab' && !U.layer && !U.ask && !e.shiftKey) { e.preventDefault(); return act('menu'); }
  if (e.key === 'Enter' && e.target === $('q')) { e.preventDefault(); return found[0]?.f(); }
  if (e.key === 'Enter' && e.target === document.body) { e.preventDefault(); return act('ok'); }      /* nothing is chosen yet */
  if (e.key === 'Delete' && !field && e.target.closest('.line')) return ACTS.trash(e.target.closest('.line').querySelector('[data-path]'));
  if (e.key === 'F2' && !field && e.target.closest('.line')) return ACTS.rename(e.target.closest('.line').querySelector('[data-path]'));
  if (KEY[e.key] && !(field && (e.key === 'ArrowLeft' || e.key === 'ArrowRight'))) { e.preventDefault(); return act(KEY[e.key]); }
  if (e.key.length === 1 && e.key !== ' ' && !field && !U.ask && !U.away && U.layer !== 'panel') {      /* typing anywhere searches */
    e.preventDefault();
    if (U.layer === 'find') { $('q').value += e.key; $('q').focus(); onQuery(); } else openFind(e.key);
  }
});
addEventListener('pointerdown', () => { U.pad = false; if (!$('off').hidden) wake(); });

/* Outside Lobby OS the browser reports the controller. Inside it, pad.py does. */
if (!live) {
  const PAD = {0: 'ok', 1: 'back', 2: 'options', 3: 'find', 4: 'prev', 5: 'next', 9: 'menu', 12: 'up', 13: 'down', 14: 'left', 15: 'right', 16: 'guide'}, held = {};
  const look = () => {
    let p = null; try { p = [...navigator.getGamepads()].find(Boolean); } catch { return; }
    if (p) {
      const on = {}, t = performance.now();
      for (const b in PAD) if (p.buttons[b]?.pressed) on[PAD[b]] = 1;
      if (p.axes[0] < -.6) on.left = 1; if (p.axes[0] > .6) on.right = 1; if (p.axes[1] < -.6) on.up = 1; if (p.axes[1] > .6) on.down = 1;
      for (const a in on) if (!held[a]) { held[a] = t + 380; U.pad = true; act(a); } else if (t > held[a] && /left|right|up|down/.test(a)) { held[a] = t + 120; act(a); }
      for (const a in held) if (!on[a]) delete held[a];
    }
    requestAnimationFrame(look);
  };
  look();
}

/* ---- news from the system ---- */
const wake = () => { $('off').hidden = true; reload(); if (!U.away) setTab('games'); lock(); };
window.lobby = {event(name, data) {
  if (name === 'games' || name === 'apps') reload();
  else if (name === 'job') {
    data.state === 'working' ? jobs.set(data.id, data) : jobs.delete(data.id);
    if (data.state === 'failed') toast(data.title, true, data.text);
    if (data.state === 'ask') ask({title: data.title, text: data.text, choices: data.choices.map(c => c.name)}).then(i => { if (i !== null) go('games.answer', {job: data.id, path: data.choices[i].path}); });
    if (data.state === 'done') {
      reload().then(() => { if (data.game) { U.sel = data.game; if (U.tab === 'games') paintGames(); } });
      toast(data.title, false, data.text, data.game ? () => { U.sel = data.game; setTab('games'); } : data.app ? () => openApp(data.app) : null);
      if (data.files && U.tab === 'files') openFolder(U.folder?.path);
      if (data.game && data.file && data.size > 5e8) ask({title: `Delete the download?`, text: `${data.title} is installed. The file it came from still takes ${size(data.size)}.`, yes: 'Delete it', no: 'Keep it'}).then(y => y && go('downloads.delete', {path: data.file}));
    }
    if (U.tab === 'games') paintGames();
  }
  else if (name === 'windows') {
    const more = data.length > (U.waitFor ?? Infinity); S.windows = data;
    if (more || !data.length) { U.waitFor = null; waiting(''); }
    if (!live && !data.length) { U.away = false; $('game').hidden = true; lock(); setTab(U.tab); }
    if (live && !data.length && !U.layer) front(false);
    if (U.layer === 'panel' && U.page.at(-1) === 'main') paintPanel();
  }
  else if (name === 'away') { U.over = false; $('find').hidden = $('panel').hidden = $('osk').hidden = true; U.layer = null; waiting(''); lock(); }
  else if (name === 'pad') { U.pad = true; act(data); }
  else if (name === 'summon') {
    if (data.what === 'home') return goHome();
    if (U.layer === 'panel' && data.what === 'guide') return closeLayer();
    if (data.over) {
      const before = running()[0]?.id; U.over = true;
      reload().then(() => { if (running()[0]?.id !== before && U.layer === 'panel' && U.page.at(-1) === 'main') paintPanel(true); });
    }
    data.what === 'find' ? openFind() : openPanel();
  }
  else if (name === 'note') toast(data.title, false, data.text);
  else if (name === 'fps') { reload(); data.result ? toast(`${data.result.avg} fps on average`, false, `${data.result.low} fps in the slowest moments`) : toast('Not enough play time to measure', true); }
  else if (name === 'demo.game') { U.away = true; $('game').hidden = false; document.activeElement?.blur(); lock(); Runner.show(true); }
  else if (name === 'demo.app') { S.windows = [{id: 'w', name: data, app: data, active: true}]; closeLayer(true); ask({title: data, text: 'In the real OS this opens as a normal window. The prototype only shows how you get here.', yes: 'Back', no: 'Close'}).then(() => { Demo.data.windows = []; S.windows = []; }); }
  else if (name === 'demo.off') { U.away = false; Runner.show(false); $('game').hidden = true; $('on').textContent = data; $('off').hidden = false; lock(); }
}};

async function reload() {
  const s = await go('state');
  if (!s) return;
  S = s;
  shareScenes();
  for (const j of s.jobs) { if (j.state === 'ask' && !jobs.has(j.id) && !U.ask) lobby.event('job', j); else if (j.state === 'working') jobs.set(j.id, j); }
  if (!game() || !S.games.some(g => g.id === U.sel)) U.sel = S.games[0]?.id ?? null;
  if (U.tab === 'games') paintGames(); else if (U.tab === 'apps') paintApps();
}
async function refreshStatus() {
  Q = await go('status') || Q;
  $('battery').textContent = Q.battery ? `${Q.battery.pct}%${Q.battery.charging ? ' charging' : ''}` : '';
  if (U.layer === 'panel') paintPanel();
}
const clock = () => { $('clock').textContent = new Date().toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'}); };

async function start() {
  if (!live) {
    $('note').hidden = false;
    document.head.insertAdjacentHTML('beforeend', '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@100..125,400..900&display=swap">');
  }
  clock(); setInterval(() => document.hidden || clock(), 5000);
  setInterval(() => document.hidden || U.away || refreshStatus(), 20000);
  await Promise.all([reload(), refreshStatus()]);
  setTab('games'); lock(); focusHome();
  if (live) setTimeout(() => go('shell.ready'), 100);
  if (live && S.prefs.welcome === false) {
    const steps = [['Sign in to Steam', () => ACTS.steam()]];
    if (!Q.wifi.name && !Q.wifi.wired && !noWifi()) steps.unshift(['Connect to Wi-Fi', () => openPanel('wifi')]);
    const i = await ask({title: `Welcome${S.user ? ', ' + S.user : ''}`, text: `${steps.length > 1 ? 'Two things to set up, and then you can play.' : 'Sign in to get your Steam games, or start right away.'} Windows + H brings you back here from any game or app.`, choices: steps.map(s => s[0]), no: 'I am ready'});
    pref('welcome', true);
    steps[i]?.[1]();
  }
}
start();
