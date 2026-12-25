"""What the interface can ask the system to do. The interface sends a name and arguments, and gets plain data back."""
import os
import threading
import time
import traceback
from pathlib import Path

from . import installs
from .apps import FIREFOX, Apps
from .files import Files
from .games import Games
from .perf import GAME_UNIT, Perf
from .settings import PAGES, Settings
from .system import LobbyError, load_json, save_json


def in_background(fn):
    threading.Thread(target=fn, daemon=True).start()


class Core:
    def __init__(self, system, emit=lambda name, data: None, background=in_background, lang=""):
        self.sys, self.send, self.background = system, emit, background
        self.config = system.home / ".config/lobby/settings.json"
        self.prefs = load_json(self.config, {})
        self.perf = Perf(system, self.prefs)
        self.settings = Settings(system)
        self.apps = Apps(system, self.prefs, self.emit, lang)
        self.files = Files(system)
        self.games = Games(system, self.prefs, self.emit, self.perf, self.apps, self.settings.main_size)
        self.windows, self.notes, self.seen, self.browserless = [], [], None, False
        self.api = self.table()

    def emit(self, name, data):
        self.send(name, data)

    def save(self):
        save_json(self.config, self.prefs)

    def call(self, name, args=None):
        """Every request goes through here. Problems come back as text, never as a crash."""
        fn = self.api.get(name)
        if not fn:
            return {"error": f"Lobby cannot do '{name}'"}
        try:
            return {"ok": fn(**(args or {}))}
        except LobbyError as e:
            return {"error": str(e)}
        except Exception as e:
            traceback.print_exc()
            return {"error": f"Something went wrong: {e}"}

    # ---- the table of everything ----
    def table(self):
        g, a, f, s, p = self.games, self.apps, self.files, self.settings, self.perf
        return {
            "state": self.state, "status": s.status, "downloads": self.downloads,
            "games.play": self.play, "games.pause": lambda id: g.pause(id), "games.resume": lambda id: g.resume(id),
            "games.quit": lambda id: g.quit(id), "games.fix": lambda id: g.fix(id), "games.boost": lambda id: g.boost(id),
            "games.app": lambda id: g.toggle_app(id), "games.remove": self.remove_game, "games.hide": self.hide,
            "games.install": self.install, "games.answer": lambda job, path: g.answer(job, path), "games.folder": self.game_folder,
            "downloads.skip": self.skip, "downloads.delete": self.delete_download,
            "apps.open": self.open_app, "apps.search": lambda q: a.search(q), "apps.popular": a.popular,
            "apps.install": lambda id, name: self.job(name, lambda say: a.install(id, say)), "apps.remove": lambda id: a.remove(id),
            "files.places": f.places, "files.list": lambda path=None, hidden=False: f.list(path, hidden), "files.open": self.open_file,
            "files.mkdir": lambda path, name: f.mkdir(path, name), "files.rename": lambda path, name: f.rename(path, name),
            "files.trash": lambda path: f.trash(path), "files.mount": lambda device: f.mount(device), "files.eject": lambda device: f.eject(device),
            "files.copy": lambda path, to: self.transfer(path, to, False), "files.move": lambda path, to: self.transfer(path, to, True),
            "files.unpack": lambda path: self.job(Path(path).name, lambda say: (say("Unpacking"), f.unpack(path), say("Unpacked", "done", files=True))),
            "power.mode": lambda mode: self.saved(p.set_mode(mode)), "pref": self.pref,
            "vol": lambda value: s.set_volume(value), "mute": lambda on, mic=False: s.set_mute(on, mic), "bri": lambda value: s.set_brightness(value),
            "wifi.on": lambda on: s.set_wifi(on), "wifi.list": s.wifi_list, "wifi.connect": lambda name, password="": s.wifi_connect(name, password),
            "wifi.forget": lambda name: s.wifi_forget(name),
            "bt.on": lambda on: s.set_bluetooth(on), "bt.list": lambda scan=False: s.bluetooth_list(scan), "bt.use": lambda id, action: s.bluetooth_use(id, action),
            "sound.list": s.sounds, "sound.use": lambda id, mic=False: s.use_sound(id, mic),
            "screen.list": s.screens, "screen.set": lambda id, **change: s.set_screen(id, **change),
            "update.status": s.system_version, "update.now": lambda: self.job("Update", s.update), "update.undo": s.undo_update,
            "storage": s.storage, "power": lambda what: s.power(what), "settings.page": lambda page=None: s.page(page),
            "shot": self.screenshot, "notes.clear": self.clear_notes, "classic": self.classic,
        }

    # ---- what the interface draws ----
    def state(self):
        everything = self.games.list()
        return {
            "live": True, "user": os.environ.get("USER", ""), "games": [g for g in everything if not g.get("app")],
            "apps": self.apps.list() + [{"id": g["id"], "name": g["name"], "about": "", "icon": "", "words": "", "windows": True, "removable": True}
                                        for g in everything if g.get("app")],
            "power": self.perf.mode, "prefs": {k: self.prefs.get(k, d) for k, d in (("fps", False), ("dnd", False), ("autopause", True), ("welcome", False))},
            "pages": [{"name": n, "page": p, "words": w} for n, p, w in PAGES], "notes": self.notes, "windows": self.windows,
            "downloads": self.downloads(), "jobs": [{k: v for k, v in j.items() if not k.startswith("_")} for j in self.games.jobs.values()
                                                    if j["state"] in ("working", "ask")],
        }

    def downloads(self):
        return installs.scan(self.sys.home / "Downloads", self.prefs.get("handled", []))[:12]

    def begin(self):
        """Once per login. The very first time, also move every screen to its highest refresh rate."""
        self.perf.apply()
        self.perf.write_hud()
        if not self.prefs.get("tuned"):
            self.prefs["tuned"] = True
            self.save()
            for name in ("steam", "bazzite-portal"):       # an account made in Bazzite starts these at every login
                (self.sys.home / f".config/autostart/{name}.desktop").unlink(missing_ok=True)
            for text in self.settings.fastest():
                self.notify("Lobby", "Your screen is faster now", text)
        self.browserless = not self.prefs.get("browser") and not any(a["browser"] for a in self.apps.all())

    def first_browser(self):
        """Every PC needs a web browser, and Bazzite only comes with one when its own installer was used. This gets it, once."""
        if self.browserless and self.sys.out("nmcli", "networking", "connectivity").strip() == "full":
            self.browserless = False

            def work(say):
                self.apps.install(FIREFOX, say)
                self.prefs["browser"] = True
            self.job("Firefox", work)

    def on_windows(self, windows):
        self.windows = windows
        self.games.fullscreen = any(w.get("full") and not w.get("small") for w in windows)
        self.emit("windows", windows)

    def tick(self):
        """Called every few seconds. Tells the interface when files or running games changed."""
        self.first_browser()
        changed = self.games.tick()
        if changed:
            self.save()
        look = [self.sys.home / "Downloads", *self.apps.folders(), *self.games.steam.libraries()]
        now = [p.stat().st_mtime if p.exists() else 0 for p in look]
        if self.seen is not None and now != self.seen:
            changed = True
        self.seen = now
        if changed:
            self.emit("games", None)
        return changed

    # ---- small helpers behind the table ----
    def saved(self, result):
        self.save()
        return result

    def pref(self, name, value):
        if name not in ("fps", "dnd", "autopause", "welcome"):
            raise LobbyError("There is no such setting")
        self.prefs[name] = value
        self.save()
        self.perf.write_hud()

    def play(self, id, measure=False):
        if id.startswith("app:"):
            self.prefs.setdefault("opened", {})[id[4:]] = int(time.time())
            self.save()
        return self.games.play(id, measure)

    def open_app(self, id):
        if id == "steam":                        # games inherit this from Steam, so it needs the fast graphics card too
            code, text = self.sys.start("steam", env=self.perf.env(), extra=GAME_UNIT)
            if code:
                raise LobbyError("Steam could not start")
            return {"started": True}
        return self.games.play(id) if id.startswith(("windows:", "linux:")) else self.apps.open(id)

    def remove_game(self, id):
        return self.apps.remove(id[4:]) if id.startswith("app:") else self.games.remove(id)

    def hide(self, id):
        self.prefs["hidden"] = [*self.prefs.get("hidden", []), id]
        self.save()
        self.emit("games", None)

    def game_folder(self, id):
        if id.startswith(("steam:", "app:")):
            raise LobbyError("Its own store looks after these files")
        g = self.games.find(id)
        return {"path": g["folder"] or str(Path(g["exe"]).parent)}

    def open_file(self, path):
        """Downloads that need installing go to the installer. Everything else opens in its app."""
        if installs.classify(path) in ("installer", "windows", "linux", "store", "package"):
            return self.install(path)
        return self.files.open(path)

    def skip(self, path):
        self.prefs["handled"] = [*self.prefs.get("handled", []), path][-200:]
        self.save()
        self.emit("games", None)

    def delete_download(self, path):
        if Path(path).parent != self.sys.home / "Downloads":
            raise LobbyError("That file is not in Downloads")
        return self.files.trash(path)

    # ---- background jobs ----
    def job(self, title, work):
        """Run work(say) in the background and report progress as events."""
        j = self.games.job(title)

        def say(text, state="working", **more):
            self.games.say(j, text, state, **more)
        say.job = j

        def run():
            try:
                work(say)
            except LobbyError as e:
                say(str(e), "failed")
            except Exception as e:
                traceback.print_exc()
                say(f"Something went wrong: {e}", "failed")
            self.save()
        say("Starting")
        self.background(run)
        return {"job": j["id"]}

    def install(self, path):
        if any(j.get("file") == path and j["state"] in ("working", "ask") for j in self.games.jobs.values()):
            raise LobbyError("That one is already being installed")
        return self.job(installs.clean_title(Path(path).name), lambda say: self.games.install(path, say.job))

    def transfer(self, path, to, move):
        verb = "Moving" if move else "Copying"
        return self.job(Path(path).name, lambda say: (say(verb), self.files.transfer(path, to, move), say("Moved" if move else "Copied", "done", files=True)))

    # ---- odds and ends ----
    def screenshot(self):
        folder = self.sys.home / "Pictures/Screenshots"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / time.strftime("Screenshot %Y-%m-%d %H.%M.%S.png")
        self.sys.must("spectacle", "-b", "-n", "-f", "-o", target, say="Could not take a picture of the screen")
        return {"say": "Saved in Pictures", "path": str(target)}

    def notify(self, app, title, text, icon=""):
        note = {"id": len(self.notes) + 1, "app": app, "title": title, "text": text, "icon": icon, "time": int(time.time())}
        self.notes = [note, *self.notes][:50]
        if not self.prefs.get("dnd"):
            self.emit("note", note)
        return note

    def clear_notes(self):
        self.notes = []

    def classic(self):
        """Switch to the normal KDE desktop. The Lobby app switches back."""
        self.config.parent.mkdir(parents=True, exist_ok=True)
        (self.config.parent / "classic").touch()
        self.emit("quit", 64)
