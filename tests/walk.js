/* Uses live.html the way a person would, and checks both the screen and what the system was told to do.
   Run it from the browser console on live.html:  await import('/tests/walk.js').then(m => m.walk()) */
export async function walk() {
  const out = [], $ = i => document.getElementById(i), wait = ms => new Promise(r => setTimeout(r, ms));
  const py = code => PY.runPython(code), log = words => py(`" | ".join(s.ran(*${JSON.stringify(words)})[-1:])`);
  const until = async (fn, ms = 4000) => { for (let t = 0; t < ms; t += 50) { if (fn()) return true; await wait(50); } return false; };
  const check = async (what, fn) => { const ok = await until(fn); out.push((ok ? 'ok    ' : 'WRONG ') + what); return ok; };
  const press = async text => {
    const top = !$('ask').hidden ? $('ask') : !$('panel').hidden ? $('panel') : !$('find').hidden ? $('find') : $('home');
    const find = () => [...top.querySelectorAll('button')].find(e => e.offsetParent && (e.textContent.trim().startsWith(text) || e.ariaLabel === text || e.matches('.app') && e.lastChild.textContent === text));
    await until(find, 3000);
    const b = find();
    if (!b) { out.push(`WRONG no button "${text}" to press`); return; }
    b.click(); await wait(120);
  };
  const key = async k => { (document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', {key: k, bubbles: true, cancelable: true})); await wait(80); };
  const type = async (el, v) => { el.value = v; el.dispatchEvent(new Event('input', {bubbles: true})); await wait(80); };
  const pad = async a => { lobby.event('pad', a); await wait(80); };
  const see = t => document.body.innerText.includes(t);

  if (!$('ask').hidden) await press('I am ready');
  await check('welcome is remembered', () => py('core.prefs.get("welcome")') === true);

  await press('Install');
  await check('downloaded game installs', () => $('name').textContent === 'Sky Runner');
  await check('the installer ran through Proton', () => log(['umu-run', '--wait']).includes('PROTONPATH=GE-Proton'));
  await check('the card is gone', () => !$('strip').textContent.includes('Sky.Runner') && !$('strip').textContent.includes('in Downloads'));

  await press('Play');
  await check('Play starts it on the fast graphics card', () => log(['lobby-game-windows-sky-runner', 'umu-run']).includes('__NV_PRIME_RENDER_OFFLOAD=1'));
  await check('the wait screen shows', () => !$('wait').hidden && $('wait-t').textContent === 'Starting Sky Runner');
  py('s.say("systemctl --user list-units", "lobby-game-windows-sky-runner.service loaded active running x")');
  lobby.event('windows', [{id: 'w1', name: 'Sky Runner', app: 'skyrunner', active: true, full: true, normal: true}]);
  lobby.event('away');
  await check('the wait screen goes away when the game opens', () => $('wait').hidden);
  lobby.event('summon', {what: 'guide', over: true});
  await check('the panel opens over the game', () => !$('panel').hidden && $('panel').innerText.includes('Quit game') && document.body.classList.contains('over'));
  await check('and Resume is ready to be pressed', () => document.activeElement.textContent === 'Resume');
  await press('Home');
  await check('Home pauses the game', () => log(['freeze', 'sky-runner']) !== '' && $('meta').textContent.startsWith('Paused'));
  await check('and one press of Enter would resume it', () => document.activeElement.textContent === 'Resume');
  await press('Resume');
  await check('Resume continues it and steps aside', () => log(['thaw', 'sky-runner']) !== '' && py('bool(fronts) and fronts[-1] is False'));
  lobby.event('summon', {what: 'guide', over: true});
  await until(() => $('panel').innerText.includes('Quit game'));
  await press('Quit game');
  py('s.say("systemctl --user list-units", "")');
  await check('Quit stops it', () => log(['stop', 'lobby-game-windows-sky-runner']) !== '' && $('panel').hidden);
  lobby.event('windows', []); lobby.event('games'); await wait(150);
  await check('and Play is ready again', () => document.activeElement.textContent === 'Play');

  lobby.event('windows', [{id: 'w2', name: 'Firefox', app: 'org.mozilla.firefox', active: true, normal: true}]);
  lobby.event('summon', {what: 'guide', over: true});
  await check('the panel over an app starts on Home', () => document.activeElement.textContent === 'Home');
  await press('Home');
  await check('Home leaves the app and shows Lobby', () => $('panel').hidden && !document.body.classList.contains('over'));
  document.activeElement.blur(); await key('Enter');
  await check('Enter with nothing chosen picks the game', () => document.activeElement.matches('.tile[aria-current=true]'));
  lobby.event('windows', []); await wait(80);

  await press('Options');
  await press('Fps boost');
  await check('fps boost is saved', () => py('core.games.own["windows:sky-runner"]["boost"]') === true && $('panel').querySelector('[data-act=boost]')?.ariaChecked === 'true');
  await press('It does not work');
  await check('the fix tries another setup and says so', () => see("Valve's own version of Proton"));

  await press('Quick panel');
  await press('Balanced');
  await check('Balanced writes a 60 fps cap', () => py('core.perf.hud.read_text()').includes('fps_limit=60'));
  await press('Max');
  await check('Max removes it', () => py('core.perf.hud.read_text()').includes('fps_limit=0'));
  const vol = $('vol'); await type(vol, '70');
  await check('the sound slider works', () => log(['wpctl', 'set-volume']) !== '');
  await press('Wi-Fi');
  await press('Cafe');
  await check('an open network connects without a password', () => log(['nmcli', 'connect', 'Cafe']) !== '');
  await press('Back'); await press('Screen');
  await press('1920 × 1080144 Hz');
  await check('a new screen mode asks to be kept', () => !$('ask').hidden && see('Keep this?'));
  await press('Change it back');
  await check('and goes back', () => log(['output.eDP-1.mode.2']) !== '');
  await press('Back'); await press('More'); await press('Updates and storage');
  await check('storage is shown', () => see('214 GB free'));
  await key('Escape'); await key('Escape'); await key('Escape');
  await check('Escape walks back out', () => $('panel').hidden);

  await press('Files');
  await check('files show', () => see('Documents') && see('Downloads') && see('STICK'));
  await press('New folder'); await type($('ask-i'), 'School'); await press('Create');
  await check('a folder is created', () => $('v-files').innerText.includes('School'));
  await press('Options for School'); await press('Rename'); await type($('ask-i'), 'Class'); await press('Rename');
  await check('and renamed', () => $('v-files').innerText.includes('Class') && !$('v-files').innerText.includes('School'));
  $('v-files').querySelector('.line button[data-path$="/Documents"]').click(); await until(() => $('v-files').innerText.includes('notes.txt'));
  await press('Options for notes.txt'); await press('Copy');
  await press('Up'); await until(() => $('v-files').innerText.includes('Class'));
  $('v-files').querySelector('.line button[data-path$="/Class"]').click(); await until(() => $('v-files').querySelector('h2').textContent === 'Class');
  await press('Copy here');
  await check('a file is copied there', () => py('(s.home / "Class/notes.txt").is_file()') === true && $('v-files').innerText.includes('notes.txt'));

  await press('Apps');
  await check('apps show, without the tools', () => see('Firefox') && see('Get more') && !see('Dolphin'));
  await press('System tools');
  await check('and the tools when asked', () => see('Dolphin') && see('Firefox'));
  await press('Hide system tools');
  await press('Firefox');
  await check('an app opens', () => log(['org.mozilla.firefox']) !== '');

  for (const [q, want] of [['my game is laggy', 'Max performance'], ['fan is loud', 'Quiet mode'], ['port', 'Portal 2'], ['no internet', 'Wi-Fi'], ['12*4.5', '= 54'], ['printer', 'Printer'], ['bigger text', 'Screen'],
    ['turn off', 'Shut down'], ['it has no sound', 'Speakers'], ['connect my controller', 'Bluetooth'], ['game keeps stuttering', 'Max performance'], ['do not disturb', 'Do not disturb'], ['disk is full', 'Updates and storage'], ['go back to the old version', 'Updates and storage'], ['stardew', 'Stardew Valley'], ['change my password', 'Users']]) {
    await key(q[0]); await type($('q'), q);
    const got = $('hits').querySelector('button')?.textContent || 'nothing';
    out.push((got.includes(want) ? 'ok    ' : 'WRONG ') + `find "${q}" gives ${got}`);
    await key('Escape');
  }

  await press('Games'); await pad('down'); await pad('back');
  await pad('menu'); await check('controller Menu opens the panel', () => !$('panel').hidden);
  await pad('back'); await check('controller B closes it', () => $('panel').hidden);
  await pad('next'); await check('controller RB goes to Apps', () => document.body.dataset.tab === 'apps');
  await pad('prev'); await pad('find');
  await check('controller Find brings the on-screen keyboard', () => !$('osk').hidden);
  for (const k of 'fan') $('osk').querySelector(`[data-key="${k}"]`).click();
  await check('typing on it searches', () => $('q').value === 'fan' && $('hits').innerText.includes('Quiet mode'));
  await pad('back'); await pad('back');
  await check('controller B closes both', () => $('osk').hidden && $('find').hidden);

  await press('Quick panel'); await press('Sleep');
  await check('Sleep sleeps', () => log(['systemctl', 'suspend']) !== '');
  return out.filter(l => l.startsWith('WRONG')).length + ' problems\n' + out.join('\n');
}
