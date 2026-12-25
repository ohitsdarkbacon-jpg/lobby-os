"""One library for every game: Steam, downloaded Windows games, and Linux games."""
import re
import shutil
import time
from pathlib import Path

from . import installs
from .perf import GAME_UNIT
from .steam import Steam
from .system import LobbyError, load_json, save_json

# "It does not work" steps through these. Each entry: what to tell the user, Proton build, extra settings.
FIXES = [
    ("the recommended setup", "GE-Proton", {}),
    ("Valve's own version of Proton", None, {}),
    ("older graphics support", "GE-Proton", {"PROTON_USE_WINED3D": "1"}),
    ("safer, slower timing", "GE-Proton", {"PROTON_NO_ESYNC": "1", "PROTON_NO_FSYNC": "1", "PROTON_NO_NTSYNC": "1"}),
]


FLATPAK_UNIT = re.compile(r"^app-flatpak-(.+)-\d+\.scope$")


class Games:
    def __init__(self, system, prefs, emit, perf, apps, screen=lambda: (1920, 1080)):
        self.sys, self.prefs, self.emit, self.perf, self.apps, self.screen = system, prefs, emit, perf, apps, screen
        self.steam = Steam(system)
        self.dir = system.home / "Games/Lobby"
        self.file = system.home / ".local/share/lobby/library.json"
        self.own = load_json(self.file, {})
        self.paused, self.since, self.seen, self.jobs, self.count, self.measuring = set(), {}, set(), {}, 0, {}
        self.outside, self.fullscreen = 0, False      # when another store took over a game, and whether anything fills the screen
        self.lifted, self.below, self.windows = set(), None, {}         # below: the window under Lobby. windows: those of paused games

    def save(self):
        save_json(self.file, self.own)

    # ---- the list ----
    def list(self):
        running, out = self.running(), []
        for gid, g in self.own.items():
            out.append({"id": gid, "name": g["name"], "kind": g["kind"], "ready": True, "size": g.get("size", 0),
                        "last": g.get("last", 0), "minutes": -(-g.get("seconds", 0) // 60), "app": g.get("app", False),
                        "boost": g.get("boost", False), "fps": g.get("bench", {}).get(self.setup(g))})
        out += self.steam.games() + self.apps.games()
        hidden = self.prefs.get("hidden", [])
        for g in out:
            g["running"] = g["id"] in running
            g["paused"] = g["id"] in self.paused and g["running"]
            g["art"] = self.art(g["id"], "tile") is not None
            g["icon"] = self.art(g["id"], "icon") is not None
            if g["id"] not in self.own:
                g["fps"] = self.prefs.get("bench", {}).get(g["id"])
        return sorted([g for g in out if g["id"] not in hidden], key=lambda g: (-g["last"], g["name"].lower()))

    def find(self, gid):
        if gid not in self.own:
            raise LobbyError("That game is no longer in your library")
        return self.own[gid]

    def art(self, gid, kind):
        if gid.startswith("steam:"):
            return self.steam.art(gid[6:], kind)
        own = self.sys.home / ".local/share/lobby/art" / f"{installs.slug(gid)}-{kind}.png"
        return own if own.is_file() else None

    # ---- how games are started ----
    def proton(self, g):
        _, proton, extra = FIXES[g.get("fix", 0) % len(FIXES)]
        env = {"WINEPREFIX": g["prefix"], "GAMEID": "umu-default", **extra}
        if proton:
            env["PROTONPATH"] = proton
        return env

    def unit(self, gid):
        return f"lobby-game-{installs.slug(gid)}"

    def setup(self, g):
        """Names the way a game is run, so fps results can be compared."""
        return f"{g.get('fix', 0) % len(FIXES)}{'b' if g.get('boost') else ''}"

    def command(self, g, measure=False):
        """The full command and settings for one of our own games."""
        env = {**self.perf.env(measure), **(self.proton(g) if g["kind"] == "windows" else {})}
        cmd = [g["exe"]] if g["kind"] == "linux" else ["umu-run", g["exe"], *g.get("args", [])]
        if g.get("boost"):
            cmd = [*self.perf.boost(self.screen()), *cmd]
            if not measure:
                env = {k: v for k, v in env.items() if not k.startswith("MANGOHUD")}     # gamescope caps the fps itself
        return cmd, env

    def play(self, gid, measure=False):
        if gid in self.paused:
            return self.resume(gid)
        running = self.running()
        if gid in running:
            return {"already": True}
        for other in running:                    # one game gets the whole machine
            if self.prefs.get("autopause", True) and other not in self.paused:
                self.pause(other)
        self.perf.game_time(True)                # full power before it loads, not after
        if gid.startswith("steam:"):
            code, text = self.sys.start("steam", "-silent", f"steam://rungameid/{int(gid[6:])}",
                                        env=self.perf.env(measure), extra=GAME_UNIT)
        elif gid.startswith("app:"):
            self.apps.open(gid[4:], extra=[f"--unit={self.unit(gid)}", *GAME_UNIT], env=self.perf.env(measure))
            self.outside, code = time.time(), 0
        else:
            g = self.find(gid)
            if not Path(g["exe"]).exists():
                raise LobbyError(f"{g['name']} is missing its files. Were they moved or deleted?")
            cmd, env = self.command(g, measure)
            code, text = self.sys.start(*cmd, env=env, unit=self.unit(gid), cwd=Path(g["exe"]).parent, extra=GAME_UNIT)
            g["last"] = int(time.time())
            self.save()
        if code:
            raise LobbyError(f"It could not start: {(text.strip().splitlines() or ['unknown error'])[-1]}")
        self.since[gid] = time.time()
        if measure:
            self.measuring[gid] = time.time()
        return {"started": True}

    def boost(self, gid):
        """More fps for a slightly softer picture."""
        if gid.startswith("steam:"):
            raise LobbyError("Use the game's own DLSS or FSR setting for Steam games. It looks better than this would")
        g = self.find(gid)
        g["boost"] = not g.get("boost", False)
        self.save()
        self.emit("games", None)
        return {"boost": g["boost"], "say": "Fps boost is on. It starts the next time you press Play" if g["boost"] else "Fps boost is off"}

    # ---- running games ----
    def running(self):
        """Every running game: {id: process id, or a list of its systemd units}."""
        found = dict(self.steam.running())
        opened = [f"app:{aid}" for aid in self.prefs.get("opened", {})]
        names = {self.unit(gid): gid for gid in (*self.own, *opened)}
        text = self.sys.out("systemctl", "--user", "list-units", "lobby-game-*", "app-flatpak-*", "--plain", "--no-legend", "--no-pager")
        for line in text.splitlines():
            unit = (line.split() or [""])[0]
            flatpak = FLATPAK_UNIT.match(unit)            # these move themselves out of the unit Lobby made
            gid = "app:" + flatpak[1].replace("\\x2d", "-") if flatpak else names.get(unit.rpartition(".")[0])
            if gid in names.values():
                found.setdefault(gid, []).append(unit)
        return found

    def tree(self, pid):
        """A process and everything it started, from /proc."""
        kids = {}
        for p in self.sys.path("proc").glob("[0-9]*/stat"):
            after = self.sys.read(p).rpartition(")")[2].split()
            if len(after) > 1:
                kids.setdefault(int(after[1]), []).append(int(p.parent.name))
        out, todo = [], [pid]
        while todo:
            here = todo.pop()
            out.append(here)
            todo += kids.get(here, [])
        return out

    def control(self, gid, unit_verb, sig):
        running = self.running()
        if gid not in running:
            self.paused.discard(gid)
            raise LobbyError("That game is not running any more")
        if isinstance(running[gid], list):
            self.sys.must("systemctl", "--user", unit_verb, *running[gid], say="The game did not respond")
        else:
            self.sys.signal(self.tree(running[gid]), sig)

    def pause(self, gid):
        self.control(gid, "freeze", "SIGSTOP")
        self.paused.add(gid)
        self.windows[gid] = self.below
        return {"paused": True}

    def is_paused(self, window):
        """Whether this window belongs to a paused game, and so is only a still picture."""
        return window is not None and window in [self.windows.get(gid) for gid in self.paused]

    def resume(self, gid):
        self.control(gid, "thaw", "SIGCONT")
        self.paused.discard(gid)
        return {"resumed": True}

    def quit(self, gid):
        if gid in self.paused:                   # a frozen game cannot close itself
            self.resume(gid)
        self.control(gid, "stop", "SIGTERM")
        return {"stopped": True}

    def tick(self):
        """Count play time, and notice games that closed. Returns True when something changed."""
        running, changed = self.running(), False
        for gid in list(self.since):
            spent = int(time.time() - self.since[gid])
            if gid not in running and (gid in self.seen or spent > 120):      # it closed, or it never came
                g = self.own.get(gid)
                if g and gid in self.seen:
                    g["seconds"] = g.get("seconds", 0) + spent
                elif gid.startswith("app:") and gid in self.seen:
                    if spent < 30:                             # a shortcut that only told Heroic or Lutris to start it
                        self.outside = time.time()
                    else:
                        played = self.prefs.setdefault("played", {})
                        played[gid[4:]] = played.get(gid[4:], 0) + spent
                if gid in self.measuring:
                    r = self.perf.result(self.measuring.pop(gid))
                    if r and g:
                        g.setdefault("bench", {})[self.setup(g)] = r
                    elif r:
                        self.prefs["bench"] = {**self.prefs.get("bench", {}), gid: r}
                    self.emit("fps", {"game": gid, "result": r})
                self.save()
                del self.since[gid]
                self.seen.discard(gid)
                self.paused.discard(gid)
                changed = True
        for gid in running:
            if gid not in self.seen:
                self.since.setdefault(gid, time.time())
                self.seen.add(gid)
                self.outside, changed = 0, True                # this one can be followed
        awake = [gid for gid in running if gid not in self.paused]
        waiting = any(gid not in self.seen for gid in self.since)
        if self.outside and not self.fullscreen and time.time() - self.outside > 90:
            self.outside = 0
        changed = self.perf.game_time(bool(awake) or waiting or bool(self.outside)) or changed
        units = {u for where in running.values() if isinstance(where, list) for u in where if FLATPAK_UNIT.match(u)}
        if units - self.lifted:
            self.perf.first(sorted(units - self.lifted))
        self.lifted = units
        return changed

    # ---- changing the library ----
    def add(self, name, exe, kind, prefix=None, folder=None):
        base = f"{kind}:{installs.slug(name)}"
        gid, n = base, 2
        while gid in self.own and self.own[gid]["exe"] != str(exe):
            gid, n = f"{base}-{n}", n + 1
        size = sum(f.stat().st_size for f in Path(folder).rglob("*") if f.is_file() and not f.is_symlink()) if folder else 0
        self.own[gid] = {"name": name, "exe": str(exe), "kind": kind, "prefix": str(prefix or ""), "folder": str(folder or ""),
                         "size": size, "added": int(time.time()), "last": int(time.time())}
        self.save()
        if kind == "windows":
            self.icon(gid, exe)
        self.emit("games", None)
        return gid

    def icon(self, gid, exe):
        """Pull the biggest icon out of the .exe for the tile."""
        art = self.sys.home / ".local/share/lobby/art"
        art.mkdir(parents=True, exist_ok=True)
        ico = art / "tmp.ico"
        code, _ = self.sys.run("wrestool", "-x", "-t14", "-o", ico, exe)
        if code == 0 and ico.is_file():
            self.sys.run("icotool", "-x", "-o", art, ico)
            made = sorted(art.glob("tmp_*.png"), key=lambda p: p.stat().st_size)
            if made:
                made[-1].replace(art / f"{installs.slug(gid)}-icon.png")
            for p in made[:-1]:
                p.unlink()
        ico.unlink(missing_ok=True)

    def fix(self, gid):
        """Try the next way of running this game."""
        if gid.startswith("steam:"):
            raise LobbyError("Steam manages this one. In Steam, open its Properties, then Compatibility")
        g = self.find(gid)
        if g["kind"] != "windows":
            raise LobbyError("This is a Linux game, so there is no other way to run it")
        g["fix"] = (g.get("fix", 0) + 1) % len(FIXES)
        self.save()
        return {"say": f"Now using {FIXES[g['fix']][0]}. Press Play to try it."}

    def toggle_app(self, gid):
        g = self.find(gid)
        g["app"] = not g.get("app", False)
        self.save()
        self.emit("games", None)
        return {"app": g["app"]}

    def remove(self, gid):
        if gid.startswith("steam:"):
            self.sys.start("steam", f"steam://uninstall/{int(gid[6:])}")
            return {"say": "Steam will ask you to confirm"}
        g = self.find(gid)
        if g["folder"] and Path(g["folder"]).exists() and self.dir in Path(g["folder"]).parents:
            self.sys.must("gio", "trash", g["folder"], say="Could not move it to the trash", timeout=600)
        del self.own[gid]
        self.save()
        self.emit("games", None)
        return {"say": f"{g['name']} is in the trash, saves included"}

    # ---- installing downloads ----
    def job(self, title):
        self.count += 1
        j = {"id": self.count, "title": title, "text": "Starting", "state": "working"}
        self.jobs[j["id"]] = j
        return j

    def say(self, j, text, state="working", **more):
        j.update(text=text, state=state, **more)
        self.emit("job", {k: v for k, v in j.items() if not k.startswith("_")})

    def fresh_folder(self, title):
        folder, n = self.dir / installs.slug(title), 2
        while folder.exists():
            folder, n = self.dir / f"{installs.slug(title)}-{n}", n + 1
        folder.mkdir(parents=True)
        return folder

    def install(self, path, j):
        """Runs as a background job. Takes any download from file to playable."""
        path = Path(path)
        kind, title = installs.classify(path), installs.clean_title(path.name)
        j["title"], j["file"], j["size"] = title, str(path), path.stat().st_size if path.is_file() else 0
        if kind is None:
            raise LobbyError(f"{path.name} is not something that can be installed")
        if kind == "package":
            raise LobbyError(f"{path.name} is a Linux package. Search for the app in Find instead")
        if kind == "store":
            self.say(j, "Installing")
            self.sys.slow("flatpak", "install", "-y", "--noninteractive", "--from", path, say="The install failed")
            return self.say(j, "Ready to use", "done")
        folder = self.fresh_folder(title)
        try:
            self.install_into(folder, path, kind, title, j)
        except Exception:
            if j["state"] != "ask":
                shutil.rmtree(folder, ignore_errors=True)
            raise

    def install_into(self, folder, path, kind, title, j):
        files, prefix = folder / "files", folder / "prefix"
        if kind == "linux":
            files.mkdir()
            target = files / path.name
            shutil.copy2(path, target)
            target.chmod(0o755)
            return self.done(j, title, target, "linux", None, folder)
        if kind == "archive":
            self.say(j, "Unpacking")
            files.mkdir()
            if path.suffix.lower() == ".rar" and self.sys.which("rar"):
                self.sys.slow("rar", "x", "-y", "-p-", path, f"{files}/", say="Could not unpack it")
            else:
                self.sys.slow("7z", "x", "-y", "-p", f"-o{files}", path, say="Could not unpack it")
            found = installs.candidates(files, title)
            setups = [e for _, e in found if installs.looks_like_installer(e)]
            if setups and len(found) - len(setups) <= 1:
                kind, path = "installer", setups[0]
            else:
                return self.settle(j, found, title, prefix, folder, "There is no Windows game inside that file")
        if kind == "windows":                    # a single .exe that runs as it is
            files.mkdir()
            target = files / path.name
            shutil.copy2(path, target)
            return self.done(j, installs.product_name(target) or title, target, "windows", prefix, folder)
        self.say(j, "Follow the installer. The first time also downloads what Windows games need")
        env = self.proton({"prefix": str(prefix)})
        cmd = ["umu-run", "msiexec", "/i", path] if path.suffix.lower() == ".msi" else ["umu-run", path]
        self.sys.start(*cmd, env=env, cwd=path.parent, wait=True)      # installers often report an error after succeeding
        self.say(j, "Looking for the game")
        self.settle(j, self.installed(prefix, title), title, prefix, folder, "The installer closed without installing anything")

    def installed(self, prefix, title):
        """What an installer added. A new prefix already holds Windows' own programs, so skip those."""
        drive, skip = Path(prefix) / "drive_c", ("windows", "programdata")
        stock = ("common files", "internet explorer", "windows media player", "windows nt", "windowsapps")
        out = []
        for s, exe in installs.candidates(drive, title) if drive.is_dir() else []:
            parts = [p.lower() for p in exe.relative_to(drive).parts]
            if parts[0] in skip or any(p in stock for p in parts[:3]):
                continue
            out.append((s, exe))
        return out

    def settle(self, j, found, title, prefix, folder, nothing):
        if not found:
            raise LobbyError(nothing)
        exe = installs.choose(found)
        if exe:
            return self.done(j, installs.product_name(exe) or title, exe, "windows", prefix, folder)
        j["_rest"] = (title, prefix, folder)
        self.say(j, "Which one starts it?", "ask", choices=[{"path": str(e), "name": e.name} for _, e in found[:6]])

    def answer(self, job, path):
        """The user picked one of several possible game files."""
        j = self.jobs.get(job)
        if not j or j["state"] != "ask" or path not in [c["path"] for c in j["choices"]]:
            raise LobbyError("That question has already been answered")
        title, prefix, folder = j.pop("_rest")
        j.pop("choices")
        self.done(j, installs.product_name(path) or title, path, "windows", prefix, folder)
        return {"game": j["game"]}

    def done(self, j, name, exe, kind, prefix, folder):
        j["title"], j["game"] = name, self.add(name, exe, kind, prefix, folder)
        self.prefs["handled"] = [*self.prefs.get("handled", []), j.get("file", "")][-200:]
        self.say(j, "Ready to play", "done")
