"""Reads the Steam library from disk, so it shows up without opening Steam."""
import re

TOOLS = re.compile(r"^(Proton|Steam Linux Runtime|Steamworks Common)", re.I)
TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])')
ART = {"hero": ["library_hero", "header"], "tile": ["library_header", "header", "library_hero", "library_600x900"]}


def parse_vdf(text):
    """Valve's key/value format: "key" "value" and "key" { ... }."""
    root, key = {}, None
    stack = [root]
    for word, brace in TOKEN.findall(text):
        if brace == "{":
            child = {}
            stack[-1][key or ""] = child
            stack.append(child)
            key = None
        elif brace == "}":
            if len(stack) > 1:
                stack.pop()
            key = None
        else:
            word = re.sub(r"\\(.)", r"\1", word)
            if key is None:
                key = word
            else:
                stack[-1][key] = word
                key = None
    return root


def dig(data, *keys):
    """Walk nested VDF without caring about upper or lower case."""
    for k in keys:
        if not isinstance(data, dict):
            return {}
        data = next((v for name, v in data.items() if name.lower() == k.lower()), {})
    return data


class Steam:
    def __init__(self, system):
        self.sys = system

    @property
    def base(self):
        h = self.sys.home
        for p in (h / ".local/share/Steam", h / ".steam/steam", h / ".var/app/com.valvesoftware.Steam/.local/share/Steam"):
            if (p / "steamapps").is_dir():
                return p
        return None

    def libraries(self):
        if not self.base:
            return []
        found = [self.base / "steamapps"]
        folders = dig(parse_vdf(self.sys.read(found[0] / "libraryfolders.vdf")), "libraryfolders")
        for entry in folders.values() if isinstance(folders, dict) else []:
            path = dig(entry, "path") if isinstance(entry, dict) else None
            if path:
                p = self.sys.path(path.lstrip("/")) / "steamapps"
                if p.is_dir() and p.resolve() not in [f.resolve() for f in found]:
                    found.append(p)
        return found

    def minutes(self):
        """Minutes played, by app id, from the most recent local account."""
        users = sorted((self.base / "userdata").glob("*/config/localconfig.vdf"), key=lambda p: p.stat().st_mtime)
        if not users:
            return {}
        apps = dig(parse_vdf(self.sys.read(users[-1])), "UserLocalConfigStore", "Software", "Valve", "Steam", "apps")
        return {k: int(dig(v, "Playtime") or 0) for k, v in apps.items() if isinstance(v, dict)}

    def games(self):
        if not self.base:
            return []
        played, out = self.minutes(), []
        for lib in self.libraries():
            for f in lib.glob("appmanifest_*.acf"):
                a = dig(parse_vdf(self.sys.read(f)), "AppState")
                appid, name = dig(a, "appid"), dig(a, "name")
                if not appid or not name or TOOLS.match(name):
                    continue
                out.append({"id": f"steam:{appid}", "name": name, "kind": "steam",
                            "ready": bool(int(dig(a, "StateFlags") or 0) & 4),
                            "size": int(dig(a, "SizeOnDisk") or 0),
                            "last": int(dig(a, "LastPlayed") or 0),
                            "minutes": played.get(appid, 0)})
        return out

    def art(self, appid, kind):
        """Steam has moved its cached pictures around over the years, so look in every known place."""
        if not self.base or not appid.isdigit():
            return None
        cache = self.base / "appcache/librarycache"
        for name in ART.get(kind, []):
            for ext in ("jpg", "png"):
                old = cache / f"{appid}_{name}.{ext}"
                if old.is_file():
                    return old
                new = sorted((cache / appid).rglob(f"{name}.{ext}")) if (cache / appid).is_dir() else []
                if new:
                    return new[0]
        return None

    def running(self):
        """Steam wraps every game in 'reaper SteamLaunch AppId=123 -- ...'."""
        found = {}
        for p in self.sys.path("proc").glob("[0-9]*/cmdline"):
            words = self.sys.read(p).split("\0")
            if "SteamLaunch" in words:
                app = next((w[6:] for w in words if w.startswith("AppId=")), None)
                if app:
                    found[f"steam:{app}"] = int(p.parent.name)
        return found
