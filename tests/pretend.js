/* Loads Python in the browser, with Lobby's real code and the tests. */
async function python(log = () => {}) {
  log('Loading Python');
  const py = await loadPyodide({indexURL: 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/'});
  const get = async p => { const r = await fetch('/' + p); if (!r.ok) throw new Error(p + ' is missing'); return r.text(); };
  py.FS.mkdirTree('/app/lobby'); py.FS.mkdirTree('/app/tests');
  for (const f of ['__init__', 'system', 'steam', 'installs', 'perf', 'games', 'apps', 'files', 'settings', 'core', 'pad']) py.FS.writeFile(`/app/lobby/${f}.py`, await get(`system_files/usr/lib/lobby/lobby/${f}.py`));
  for (const f of ['fake', 'test_lobby']) py.FS.writeFile(`/app/tests/${f}.py`, await get(`tests/${f}.py`));
  py.runPython('import sys; sys.path[:0] = ["/app", "/app/tests"]');
  return py;
}
