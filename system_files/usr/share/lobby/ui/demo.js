/* A pretend system, used only when the page is opened outside Lobby OS.
   It answers the same requests as core.py, with made-up data, and has one small game to launch. */
const Demo = (() => {
  const GB = 1e9, now = () => Math.floor(Date.now() / 1000);
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const emit = (name, data) => window.lobby.event(name, data);
  const fail = text => { throw new Error(text); };

  const D = {
    games: SCENES.map((s, i) => ({id: 'windows:' + s.id, name: s.name, kind: i % 3 ? 'windows' : 'steam', ready: true, size: (12 + i * 9) * GB, last: 100 - i,
      minutes: s.hours * 60, app: false, boost: false, fps: i === 1 ? {avg: 142, low: 98} : null, running: false, paused: false, art: false})),
    apps: [['Web browser', 'Firefox'], ['Files', ''], ['Calculator', ''], ['Text editor', ''], ['Music', ''], ['Photos', ''], ['Terminal', ''], ['Steam', '']]
      .map(([name, words]) => ({id: name.toLowerCase().replace(/ /g, '-'), name, about: '', icon: '', words, removable: false})),
    popular: [['Discord', 'Voice chat'], ['OBS Studio', 'Record and stream'], ['LibreOffice', 'Documents, spreadsheets, slides'], ['VLC', 'Plays any video'], ['Spotify', 'Music'], ['GIMP', 'Edit pictures']]
      .map(([name, about]) => ({id: 'pop.' + name, name, about})),
    downloads: [{path: '/home/player/Downloads/Sky.Runner_v1.2_setup.exe', file: 'Sky.Runner_v1.2_setup.exe', name: 'Sky Runner', size: 4.2 * GB}],
    status: {vol: 60, mute: false, bri: 100, wifi: {on: true, name: 'Home', wired: false}, bt: true, battery: {pct: 84, charging: true}},
    power: 'max', prefs: {fps: false, dnd: false, autopause: true, welcome: true}, notes: [], windows: [],
    pages: [['Mouse', 'sensitivity dpi speed'], ['Printers', 'print scanner'], ['Controllers', 'gamepad xbox playstation'], ['Date and time', 'clock timezone'], ['Users and password', 'account login']].map(([name, words]) => ({name, page: name, words})),
    wifi: [['Home', 92, true, true], ['Upstairs', 61, true], ['Cafe next door', 38, false], ['Printer-5G', 24, true]].map(([name, signal, locked, used]) => ({name, signal, locked, used: !!used, saved: !!used})),
    bt: [['Wireless controller', true, true, 76], ['Headphones', true, false, null], ['Living room speaker', false, false, null]].map(([name, paired, on, battery], i) => ({id: 'd' + i, name, paired, on, battery})),
    sounds: {out: [{id: 'a', name: 'Laptop speakers', used: true}, {id: 'b', name: 'Headphones', used: false}], in: [{id: 'c', name: 'Laptop microphone', used: true}]},
    screens: [{id: 'eDP-1', name: 'Built-in screen', scale: 1, hdr: false, now: {id: '1', w: 1920, h: 1080, hz: 144}, modes: [{id: '1', w: 1920, h: 1080, hz: 144}, {id: '2', w: 1920, h: 1080, hz: 60}, {id: '3', w: 1280, h: 720, hz: 144}]}],
  };

  /* files: {name: size in bytes, or an object for a folder} */
  const disk = {home: {player: {
    Downloads: {'Sky.Runner_v1.2_setup.exe': 4.2 * GB, 'holiday photos.zip': 340e6, 'manual.pdf': 2.1e6},
    Documents: {'School': {'essay draft.odt': 48e3, 'timetable.pdf': 120e3}, 'budget.ods': 22e3, 'notes.txt': 3e3},
    Pictures: {'Screenshots': {'Saltline finish.png': 3.4e6}, 'wallpaper.jpg': 5.2e6},
    Videos: {'best run ever.mp4': 780e6}, Music: {'soundtrack.flac': 42e6},
  }}};
  const at = path => path.split('/').filter(Boolean).reduce((d, k) => d && typeof d === 'object' ? d[k] : undefined, disk);
  const up = path => path.replace(/\/[^/]+$/, '') || '/';
  const base = path => path.split('/').pop();
  const KIND = {picture: /\.(png|jpe?g)$/, video: /\.(mp4|mkv)$/, music: /\.(flac|mp3)$/, document: /\.(pdf|txt|od[st]|docx)$/, install: /\.(exe|msi|appimage)$/i, archive: /\.(zip|7z|rar)$/};
  const kind = (n, v) => typeof v === 'object' ? 'folder' : Object.keys(KIND).find(k => KIND[k].test(n)) || 'file';
  const weigh = v => typeof v === 'object' ? 0 : v;
  const free = (dir, name) => { let n = name, i = 2; while (n in dir) n = name.replace(/(\.[^.]*)?$/, x => ` ${i++}${x}`); return n; };
  const HOME = '/home/player';

  let jobs = 0;
  async function job(title, steps, end) {
    const id = ++jobs;
    for (const text of steps) { emit('job', {id, title, text, state: 'working'}); await wait(1100); }
    emit('job', {id, title, state: 'done', ...end()});
  }
  const game = id => D.games.find(g => g.id === id) || fail('That game is no longer in your library');
  const app = name => { D.windows = [{id: 'w', name, app: name, active: true, full: false, normal: true}]; emit('demo.app', name); };

  const api = {
    state: () => ({live: false, user: 'player', games: D.games.filter(g => !g.app), apps: [...D.apps, ...D.games.filter(g => g.app).map(g => ({id: g.id, name: g.name, about: '', icon: '', words: '', windows: true, removable: true}))],
      power: D.power, prefs: D.prefs, pages: D.pages, notes: D.notes, windows: D.windows, downloads: D.downloads, jobs: []}),
    status: () => D.status, downloads: () => D.downloads,
    'games.play': ({id, measure}) => { const g = game(id); D.games.forEach(o => { if (o !== g && o.running) o.paused = true; }); const again = g.running; g.running = true; g.paused = false; g.last = now(); Runner.start(g, again); return {started: true, measure}; },
    'games.pause': ({id}) => { game(id).paused = true; }, 'games.resume': ({id}) => { game(id).paused = false; },
    'games.quit': ({id}) => { Object.assign(game(id), {running: false, paused: false}); Runner.stop(); },
    'games.fix': ({id}) => { const g = game(id); g.fix = ((g.fix || 0) + 1) % 3; return {say: `Now using ${['the recommended setup', "Valve's own version of Proton", 'older graphics support'][g.fix]}. Press Play to try it.`}; },
    'games.boost': ({id}) => { const g = game(id); g.boost = !g.boost; return {boost: g.boost, say: g.boost ? 'Fps boost is on. It starts the next time you press Play' : 'Fps boost is off'}; },
    'games.app': ({id}) => { const g = game(id); g.app = !g.app; }, 'games.hide': ({id}) => { D.games = D.games.filter(g => g.id !== id); },
    'games.remove': ({id}) => { const g = game(id); D.games = D.games.filter(x => x !== g); return {say: `${g.name} is in the trash, saves included`}; },
    'games.folder': () => ({path: HOME + '/Documents'}),
    'games.install': ({path}) => {
      const d = D.downloads.find(x => x.path === path), name = d ? d.name : base(path).replace(/[._].*/, '');
      D.downloads = D.downloads.filter(x => x.path !== path);
      job(name, ['Follow the installer. The first time also downloads what Windows games need', 'Looking for the game'], () => {
        const id = 'windows:' + name.toLowerCase().replace(/ /g, '-');
        if (!D.games.some(g => g.id === id)) D.games.push({id, name, kind: 'windows', ready: true, size: 4.2 * GB, last: now(), minutes: 0, fps: null, running: false, paused: false, art: false});
        return {text: 'Ready to play', game: id, file: path, size: 4.2 * GB};
      });
    },
    'downloads.skip': ({path}) => { D.downloads = D.downloads.filter(x => x.path !== path); },
    'downloads.delete': ({path}) => api['files.trash']({path}),
    'apps.open': ({id}) => app((D.apps.find(a => a.id === id) || {name: 'App'}).name), 'apps.popular': () => D.popular,
    'apps.search': async ({q}) => { await wait(300); return D.popular.filter(p => (p.name + p.about).toLowerCase().includes(q.toLowerCase())); },
    'apps.install': ({id, name}) => { job(name, ['Installing'], () => { D.popular = D.popular.filter(p => p.id !== id); D.apps.push({id, name, about: '', icon: '', words: '', removable: true}); return {text: 'Ready to use', app: id}; }); },
    'apps.remove': ({id}) => { const a = D.apps.find(x => x.id === id); D.apps = D.apps.filter(x => x !== a); return {say: `${a.name} was removed`}; },
    'files.places': () => [{name: 'Home', path: HOME}, ...['Downloads', 'Documents', 'Pictures', 'Videos', 'Music'].map(name => ({name, path: `${HOME}/${name}`})), {name: 'USB stick', path: '', device: 'usb', drive: true}],
    'files.mount': () => fail('There is no real USB stick in the prototype'), 'files.eject': () => ({}),
    'files.list': ({path = HOME}) => {
      const d = at(path) ?? fail('That folder is gone');
      const items = Object.entries(d).map(([name, v]) => ({name, path: `${path}/${name}`, kind: kind(name, v), size: weigh(v), time: now() - 86400}));
      items.sort((a, b) => (a.kind !== 'folder') - (b.kind !== 'folder') || a.name.localeCompare(b.name));
      return {path, name: path === HOME ? 'Home' : base(path), parent: path === HOME ? null : up(path), items, more: 0};
    },
    'files.open': ({path}) => KIND.install.test(path) ? api['games.install']({path}) : app(base(path)),
    'files.mkdir': ({path, name}) => { const d = at(path); d[free(d, name)] = {}; },
    'files.rename': ({path, name}) => { const d = at(up(path)); if (name in d) fail('There already is one with that name'); d[name] = d[base(path)]; delete d[base(path)]; },
    'files.trash': ({path}) => { const d = at(up(path)); if (d) delete d[base(path)]; return {say: `${base(path)} is in the trash`}; },
    'files.copy': ({path, to}) => { const d = at(to), v = at(path); d[free(d, base(path))] = typeof v === 'object' ? JSON.parse(JSON.stringify(v)) : v; },
    'files.move': ({path, to}) => { if (up(path) === to) return; if ((to + '/').startsWith(path + '/')) fail('A folder cannot go inside itself'); const d = at(to), v = at(path); delete at(up(path))[base(path)]; d[free(d, base(path))] = v; },
    'files.unpack': ({path}) => { const d = at(up(path)); d[free(d, base(path).split('.')[0])] = {'picture 1.jpg': 3e6, 'picture 2.jpg': 3e6}; },
    'power.mode': ({mode}) => { D.power = mode; }, pref: ({name, value}) => { D.prefs[name] = value; },
    vol: ({value}) => { D.status.vol = value; }, mute: () => {}, bri: ({value}) => { D.status.bri = value; document.getElementById('dim').style.opacity = (100 - value) / 100 * .85; },
    'wifi.on': ({on}) => { D.status.wifi = {on, name: on ? 'Home' : '', wired: false}; }, 'wifi.list': () => D.status.wifi.on ? D.wifi : [],
    'wifi.connect': async ({name}) => { await wait(900); D.wifi.forEach(w => { w.used = w.name === name; if (w.used) w.saved = true; }); D.status.wifi.name = name; return {say: `Connected to ${name}`}; },
    'wifi.forget': ({name}) => { D.wifi.forEach(w => { if (w.name === name) w.used = w.saved = false; }); return {say: `Forgot ${name}`}; },
    'bt.on': ({on}) => { D.status.bt = on; }, 'bt.list': async ({scan}) => { if (scan) await wait(1200); return D.status.bt ? D.bt : []; },
    'bt.use': ({id, action}) => { const d = D.bt.find(x => x.id === id); d.on = action === 'connect'; d.paired = action !== 'remove'; },
    'sound.list': () => D.sounds, 'sound.use': ({id, mic}) => { D.sounds[mic ? 'in' : 'out'].forEach(s => { s.used = s.id === id; }); },
    'screen.list': () => D.screens, 'screen.set': ({mode, scale, hdr}) => { const s = D.screens[0], before = s.now.id; if (mode) s.now = s.modes.find(m => m.id === mode); if (scale) s.scale = scale; if (hdr !== undefined) s.hdr = hdr; return {before}; },
    'update.status': () => ({version: '45.20261224', waiting: false, undo: true}),
    'update.now': () => { job('Update', ['Updating the system', 'Updating apps'], () => ({text: 'Everything is up to date'})); }, 'update.undo': () => ({say: 'Restart to go back to the version before'}),
    storage: () => ({size: 512 * GB, free: 214 * GB}),
    power: ({what}) => { if (what === 'off' || what === 'restart') D.games.forEach(g => { g.running = g.paused = false; }); emit('demo.off', {sleep: 'Asleep. Press anything to wake up.', off: 'Off. Press anything to start.', restart: 'Restarting. Press anything to start.', lock: 'Locked. Press anything to unlock.', logout: 'Logged out. Press anything to log in.'}[what]); },
    'settings.page': ({page}) => app(page || 'All settings'), classic: () => app('Classic desktop'),
    shot: () => { at(HOME + '/Pictures/Screenshots')[`Screenshot ${new Date().toLocaleTimeString().replace(/[:/]/g, '.')}.png`] = 2.8e6; return {say: 'Saved in Pictures'}; },
    'notes.clear': () => { D.notes = []; }, 'win.use': () => {}, 'win.close': () => { D.windows = []; emit('windows', []); }, 'shell.front': () => {},
  };
  return {data: D, call: async (name, args) => { try { return {ok: api[name] ? await api[name](args) : fail(`The prototype cannot do ${name}`)}; } catch (e) { return {error: e.message}; } }};
})();

/* One small game, so that launching, the fps cap, pausing and resuming can all be tried for real. */
const Runner = (() => {
  const $ = i => document.getElementById(i);
  let cx, W = 0, H = 0, run = null, on = false, last = 0, due = 0, since = 0, frames = 0, said = null;
  const best = {}, kept = {}, CAP = {quiet: 30, balanced: 60, max: 0};
  const fresh = g => ({g, look: sceneFor(g), score: 0, y: 0, vy: 0, obs: [], gap: 0, t: 0, live: false, over: false});
  const size = () => { const cv = $('cv'), d = Math.min(devicePixelRatio || 1, 2); cx = cv.getContext('2d'); W = cv.clientWidth; H = cv.clientHeight; cv.width = W * d; cv.height = H * d; cx.setTransform(d, 0, 0, d, 0, 0); };
  function jump() {
    if (!run) return;
    if (run.over) { run = kept[run.g.id] = fresh(run.g); run.live = true; }
    else if (!run.live) run.live = true;
    else if (run.y === 0) run.vy = Math.sqrt(2 * 2600 * Math.min(H * .3, 190));
  }
  function step(dt) {
    const u = Math.max(34, Math.min(58, W * .05)), px = W * .18, sp = Math.min(560, 240 + W * .18) + run.score * 6;
    run.t += dt;
    if (run.live && !run.over) {
      run.vy -= 2600 * dt; run.y = Math.max(0, run.y + run.vy * dt); if (!run.y) run.vy = 0;
      run.gap -= sp * dt;
      if (run.gap <= 0) { run.obs.push({x: W + 60, h: u * (.7 + Math.random() * .7), w: u * (.55 + Math.random() * .4)}); run.gap = sp * (.95 + Math.random() * .8); }
      for (const o of run.obs) {
        o.x -= sp * dt;
        if (!o.ok && o.x + o.w < px) { o.ok = 1; run.score++; }
        if (o.x < px + u * .84 && o.x + o.w > px + u * .16 && run.y < o.h - 6) { run.over = true; best[run.g.id] = Math.max(best[run.g.id] || 0, run.score); }
      }
      run.obs = run.obs.filter(o => o.x > -90);
    }
    return [u, px];
  }
  const box = (x, y, w, h, r) => { cx.beginPath(); cx.roundRect(x, y, w, h, r); cx.fill(); };
  function draw(u, px) {
    const {n, a} = run.look, gy = H * .8;
    cx.clearRect(0, 0, W, H); cx.fillStyle = n; cx.fillRect(0, gy, W, H - gy); cx.fillStyle = a; cx.fillRect(0, gy, W, 4);
    for (const o of run.obs) { cx.fillStyle = n; box(o.x - 4, gy - o.h - 4, o.w + 8, o.h + 4, 8); cx.fillStyle = a; box(o.x, gy - o.h, o.w, o.h, 5); }
    const bob = run.live && !run.y && !run.over ? Math.abs(Math.sin(run.t * 14)) * 4 : 0, y = gy - u - run.y - bob;
    cx.fillStyle = n; box(px - 4, y - 4, u + 8, u + 8, u * .34); cx.fillStyle = '#fff'; box(px, y, u, u, u * .3); cx.fillStyle = '#111';
    for (const x of [.44, .72]) run.over ? cx.fillRect(px + u * x - 2, y + u * .38, u * .14, 4) : box(px + u * x, y + u * .26, u * .11, u * .28, 3);
    $('score').textContent = run.score;
    const m = run.over ? `You scored ${run.score}<small>Best ${best[run.g.id] || 0}. Space, tap or A to go again.</small>` : run.live ? '' : 'Ready?<small>Space, tap or A to start, then to jump</small>';
    if (m !== said) $('msg').innerHTML = said = m;
  }
  function tick(t) {
    if (!on) return;
    requestAnimationFrame(tick);
    if (!last) { last = due = since = t; frames = 0; }
    const cap = CAP[Demo.data.power];
    if (cap) { if (t < due - 2) return; due = Math.max(due + 1000 / cap, t - 1000 / cap); }
    const dt = Math.min(.05, (t - last) / 1000); last = t; frames++;
    if (t - since > 500) { $('fps').textContent = Math.round(frames * 1000 / (t - since)) + ' fps'; frames = 0; since = t; }
    draw(...step(dt));
  }
  const show = v => { on = v; if (v) { size(); last = 0; said = null; requestAnimationFrame(tick); } };
  addEventListener('resize', () => { if (on) size(); });
  return {
    start(g, again) { run = again && kept[g.id] || (kept[g.id] = fresh(g)); window.lobby.event('demo.game', g); },
    stop() { if (run) delete kept[run.g.id]; run = null; on = false; }, show, jump,
  };
})();
