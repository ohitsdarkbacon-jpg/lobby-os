"""Installed apps, and new ones from Flathub."""
import re
from pathlib import Path

from .system import LobbyError

# Game stores say they are games themselves. They belong with the apps.
LAUNCHERS = re.compile(r"^(steam|net\.lutris|lutris|com\.heroicgameslauncher|com\.usebottles|io\.itch|org\.prismlauncher|"
                       r"net\.davidotek|com\.vysp3r|org\.libretro|protontricks|bazzite-|.*\.pupgui)", re.I)
# The system brings about forty apps, most of them tools that few people ever open. Only these show up at once.
EVERYDAY = re.compile(r"^(steam|net\.lutris\.lutris|.*\.bazaar|systemsettings|org\.kde\.plasma-systemmonitor|org\.kde\.kwrite)$", re.I)
FIREFOX = "org.mozilla.firefox"
FLATPAK_ID = re.compile(r"^[A-Za-z_][\w-]*(\.[\w-]+){2,}$")

# Shown as one-tap installs until the user has them
POPULAR = [
    (FIREFOX, "Firefox", "Web browser"),
    ("com.discordapp.Discord", "Discord", "Voice chat"),
    ("com.heroicgameslauncher.hgl", "Heroic", "Epic, GOG and Amazon games"),
    ("com.spotify.Client", "Spotify", "Music"),
    ("com.obsproject.Studio", "OBS Studio", "Record and stream"),
    ("org.libreoffice.LibreOffice", "LibreOffice", "Documents, spreadsheets, slides"),
    ("org.videolan.VLC", "VLC", "Plays any video"),
    ("org.gimp.GIMP", "GIMP", "Edit pictures"),
    ("org.prismlauncher.PrismLauncher", "Prism Launcher", "Minecraft"),
    ("org.libretro.RetroArch", "RetroArch", "Classic consoles"),
    ("org.kde.kdenlive", "Kdenlive", "Edit videos"),
]


def parse_desktop(text, lang=""):
    """The [Desktop Entry] section as a dict, with translated names where they exist."""
    out, inside = {}, False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            inside = line == "[Desktop Entry]"
        elif inside and "=" in line and not line.startswith("#"):
            k, _, v = line.partition("=")
            out.setdefault(k.strip(), v.strip())
    for k in ("Name", "Comment"):
        for tag in (lang, lang.split("_")[0]):
            if tag and f"{k}[{tag}]" in out:
                out[k] = out[f"{k}[{tag}]"]
                break
    return out


class Apps:
    def __init__(self, system, prefs, emit, lang=""):
        self.sys, self.prefs, self.emit, self.lang = system, prefs, emit, lang

    def folders(self):
        h, r = self.sys.home, self.sys.path
        return [h / ".local/share/applications", h / ".local/share/flatpak/exports/share/applications",
                r("var/lib/flatpak/exports/share/applications"), r("usr/local/share/applications"), r("usr/share/applications")]

    def all(self):
        seen, out = set(), []
        for folder in self.folders():
            if not folder.is_dir():
                continue
            for f in sorted(folder.rglob("*.desktop")):
                aid = str(f.relative_to(folder)).replace("/", "-").removesuffix(".desktop")
                if aid in seen:
                    continue
                seen.add(aid)                                  # a user's copy hides the system one, even when hidden itself
                d = parse_desktop(self.sys.read(f), self.lang)
                if d.get("Type") != "Application" or not d.get("Name") or not d.get("Exec"):
                    continue
                if "true" in (d.get("NoDisplay"), d.get("Hidden")):
                    continue
                if d.get("OnlyShowIn") and "KDE" not in d["OnlyShowIn"].split(";"):
                    continue
                if "KDE" in d.get("NotShowIn", "").split(";") or aid == "lobby":
                    continue
                cats = d.get("Categories", "").split(";")
                out.append({"id": aid, "name": d["Name"], "about": d.get("Comment", ""), "icon": d.get("Icon", ""),
                            "words": " ".join([d.get("Keywords", "").replace(";", " "), d.get("GenericName", "")]).strip(),
                            "path": str(f), "game": "Game" in cats and not LAUNCHERS.match(aid),
                            "tool": folder == self.folders()[-1] and not EVERYDAY.match(aid), "browser": "WebBrowser" in cats,
                            "removable": "flatpak" in str(f)})
        return sorted(out, key=lambda a: a["name"].lower())

    def list(self):
        return [a for a in self.all() if not a["game"]]

    def games(self):
        """Linux games, and shortcuts that Heroic, Lutris and other stores make."""
        opened, played = self.prefs.get("opened", {}), self.prefs.get("played", {})
        return [{"id": f"app:{a['id']}", "name": a["name"], "kind": "app", "ready": True, "size": 0,
                 "minutes": -(-played.get(a["id"], 0) // 60), "last": opened.get(a["id"], 0)} for a in self.all() if a["game"]]

    def get(self, aid):
        app = next((a for a in self.all() if a["id"] == aid), None)
        if not app:
            raise LobbyError("That app is no longer installed")
        return app

    def open(self, aid, extra=(), env=None):
        # A scope, not a service: apps that hand over to another process must not be closed with it
        app = self.get(aid)
        code, _ = self.sys.run("systemd-run", "--user", "--scope", "--collect", "--quiet", *extra,
                               *(["env", *[f"{k}={v}" for k, v in env.items()]] if env else []),
                               "gio", "launch", app["path"], timeout=20, quiet=True)
        if code:
            raise LobbyError(f"{app['name']} could not start")
        return {"started": True}

    def popular(self):
        have = {a["id"] for a in self.all()}
        return [{"id": i, "name": n, "about": t} for i, n, t in POPULAR if i not in have]

    def search(self, words):
        if len(words.strip()) < 2:
            return []
        have = {a["id"] for a in self.all()}
        text = self.sys.out("flatpak", "search", "--columns=application,name,description", "--", words.strip(), timeout=25)
        out = []
        for line in text.splitlines():
            part = line.split("\t")
            if len(part) >= 2 and FLATPAK_ID.match(part[0]) and part[0] not in have:
                out.append({"id": part[0], "name": part[1], "about": part[2] if len(part) > 2 else ""})
        return out[:8]

    def install(self, aid, say):
        if not FLATPAK_ID.match(aid):
            raise LobbyError("That is not an app")
        say("Installing")
        self.sys.slow("flatpak", "install", "-y", "--noninteractive", "flathub", aid, say="The install failed")
        self.emit("apps", None)
        say("Ready to use", "done", app=aid)

    def remove(self, aid):
        app = self.get(aid)
        if not app["removable"]:
            raise LobbyError(f"{app['name']} is part of the system")
        self.sys.must("flatpak", "uninstall", "-y", "--noninteractive", aid, timeout=300, say="Could not remove it")
        self.emit("apps", None)
        return {"say": f"{app['name']} was removed"}
