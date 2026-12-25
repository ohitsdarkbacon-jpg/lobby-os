"""The settings people change every week. Everything rarer opens the full KDE settings page."""
import json
import re

from .system import LobbyError

SINK, MIC = "@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"
MAC = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$", re.I)

# Find lists these by what people call them. The page names are KDE's.
PAGES = [
    ("Mouse", "kcm_mouse", "sensitivity dpi acceleration pointer speed scroll"),
    ("Keyboard", "kcm_keyboard", "layout language typing repeat"),
    ("Shortcuts", "kcm_keys", "hotkeys keybind"),
    ("Touchpad", "kcm_touchpad", "trackpad tap gestures"),
    ("Controllers", "kcm_gamecontroller", "gamepad joystick xbox playstation calibrate"),
    ("Printers", "kcm_printer_manager", "print scanner paper"),
    ("Users and password", "kcm_users", "account login picture change password family"),
    ("Date and time", "kcm_clock", "clock timezone"),
    ("Language and region", "kcm_regionandlang", "translate country format chinese"),
    ("Input method", "kcm_virtualkeyboard", "chinese japanese korean pinyin ime typing"),
    ("Accessibility", "kcm_access", "screen reader large text contrast colour blind"),
    ("Default apps", "kcm_componentchooser", "browser open with"),
    ("Startup apps", "kcm_autostart", "boot login start automatically"),
    ("Screen lock", "kcm_screenlocker", "lock timeout"),
    ("Sleep and battery", "kcm_powerdevilprofilesconfig", "energy saver screen off lid"),
    ("VPN and network details", "kcm_networkmanagement", "proxy dns ip address ethernet"),
    ("Night light", "kcm_nightlight", "blue light warm eyes"),
    ("Graphics tablet", "kcm_tablet", "pen drawing wacom"),
    ("App permissions", "kcm_app-permissions", "camera microphone privacy flatpak"),
    ("About this computer", "kcm_about-distro", "version specs hardware processor memory"),
]


def split_terse(line):
    """nmcli separates fields with ':' and writes a real one as '\\:'."""
    return [p.replace("\\:", ":").replace("\\\\", "\\") for p in re.split(r"(?<!\\):", line)]


class Settings:
    def __init__(self, system):
        self.sys = system

    # ---- everything the quick panel shows ----
    def status(self):
        vol, mute = self.volume(SINK)
        return {"vol": vol, "mute": mute, "bri": self.brightness(), "wifi": self.wifi_status(),
                "bt": "Powered: yes" in self.sys.out("bluetoothctl", "show", timeout=4), "battery": self.battery()}

    def volume(self, what):
        m = re.search(r"Volume: ([\d.]+)(.*MUTED)?", self.sys.out("wpctl", "get-volume", what, timeout=4))
        return (round(float(m[1]) * 100), bool(m[2])) if m else (0, False)

    def set_volume(self, value):
        self.sys.run("wpctl", "set-mute", SINK, "0")
        self.sys.run("wpctl", "set-volume", SINK, f"{max(0, min(100, int(value))) / 100:.2f}")

    def set_mute(self, on, mic=False):
        self.sys.run("wpctl", "set-mute", MIC if mic else SINK, "1" if on else "0")

    def brightness(self):
        m = re.search(r",(\d+)%", self.sys.out("brightnessctl", "-m", "-c", "backlight", timeout=4))
        return int(m[1]) if m else None                        # None on desktops, where the monitor has its own buttons

    def set_brightness(self, value):
        self.sys.run("brightnessctl", "-c", "backlight", "set", f"{max(5, min(100, int(value)))}%")

    def battery(self):
        for b in sorted(self.sys.path("sys/class/power_supply").glob("BAT*")):
            pct = self.sys.read(b / "capacity").strip()
            if pct.isdigit():
                return {"pct": int(pct), "charging": self.sys.read(b / "status").strip() in ("Charging", "Full", "Not charging")}
        return None

    # ---- wi-fi ----
    def wifi_status(self):
        on = self.sys.out("nmcli", "radio", "wifi", timeout=4).strip() == "enabled"
        name, wired, here = "", False, False
        for line in self.sys.out("nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "device", timeout=4).splitlines():
            part = split_terse(line)
            here = here or part[0] == "wifi"                   # many desktop PCs have no Wi-Fi at all
            if len(part) == 3 and part[1] == "connected":
                wired = wired or part[0] == "ethernet"
                name = part[2] if part[0] == "wifi" else name
        return {"on": on, "name": name, "wired": wired, "here": here}

    def set_wifi(self, on):
        self.sys.must("nmcli", "radio", "wifi", "on" if on else "off")

    def wifi_list(self):
        text = self.sys.out("nmcli", "-t", "-f", "IN-USE,SIGNAL,SECURITY,SSID", "device", "wifi", "list", timeout=25)
        saved = {split_terse(x)[0] for x in self.sys.out("nmcli", "-t", "-f", "NAME,TYPE", "connection").splitlines()}
        best = {}
        for line in text.splitlines():
            part = split_terse(line)
            if len(part) < 4 or not part[3]:
                continue
            n = {"name": part[3], "signal": int(part[1] or 0), "locked": part[2] not in ("", "--"), "used": part[0] == "*",
                 "saved": part[3] in saved, "work": "802.1X" in part[2]}
            old = best.get(n["name"])                          # one row per name, however many access points
            if not old or n["used"] or (n["signal"] > old["signal"] and not old["used"]):
                best[n["name"]] = n
        return sorted(best.values(), key=lambda n: (not n["used"], -n["signal"]))

    def wifi_connect(self, name, password=""):
        cmd = ["nmcli", "--wait", "30", "device", "wifi", "connect", name]
        code, text = self.sys.run(*cmd, *(["password", password] if password else []), timeout=40)
        if code:
            if re.search(r"secrets|password|psk|802-11", text, re.I):
                self.sys.run("nmcli", "connection", "delete", "id", name)     # do not keep a wrong password
                raise LobbyError("That password did not work")
            raise LobbyError("Could not connect. Move closer and try again")
        return {"say": f"Connected to {name}"}

    def wifi_forget(self, name):
        self.sys.must("nmcli", "connection", "delete", "id", name)
        return {"say": f"Forgot {name}"}

    # ---- bluetooth ----
    def set_bluetooth(self, on):
        if on:
            self.sys.run("rfkill", "unblock", "bluetooth")
        self.sys.must("bluetoothctl", "power", "on" if on else "off", say="Bluetooth did not respond")

    def bluetooth_list(self, scan=False):
        if scan:
            self.sys.run("bluetoothctl", "--timeout", "8", "scan", "on", timeout=12)
        out = []
        for m in re.finditer(r"^Device (\S+) (.+)$", self.sys.out("bluetoothctl", "devices"), re.M):
            if not MAC.match(m[1]) or re.fullmatch(r"([0-9A-F]{2}-){5}[0-9A-F]{2}", m[2], re.I):
                continue                                       # devices without a name are only noise
            info = self.sys.out("bluetoothctl", "info", m[1], timeout=4)
            level = re.search(r"Battery Percentage: \S+ \((\d+)\)", info)
            out.append({"id": m[1], "name": m[2], "paired": "Paired: yes" in info, "on": "Connected: yes" in info,
                        "battery": int(level[1]) if level else None})
        return sorted(out, key=lambda d: (not d["on"], not d["paired"], d["name"].lower()))

    def bluetooth_use(self, mac, action):
        if not MAC.match(mac) or action not in ("connect", "disconnect", "remove"):
            raise LobbyError("That device is gone")
        if action == "connect":
            if "Paired: yes" not in self.sys.out("bluetoothctl", "info", mac):
                self.sys.must("bluetoothctl", "--timeout", "25", "pair", mac, timeout=30, say="Could not pair. Put it in pairing mode")
                self.sys.run("bluetoothctl", "trust", mac)
        self.sys.must("bluetoothctl", action, mac, timeout=25, say="It did not respond")

    # ---- sound ----
    def sounds(self):
        """Speakers and microphones, each marked when in use."""
        try:
            now = json.loads(self.sys.out("pactl", "-f", "json", "info"))
            lists = {k: json.loads(self.sys.out("pactl", "-f", "json", "list", k)) for k in ("sinks", "sources")}
        except ValueError:
            return {"out": [], "in": []}
        pick = lambda items, used: [{"id": s["name"], "name": s.get("description", s["name"]), "used": s["name"] == used}
                                    for s in items if not s["name"].endswith(".monitor")]
        return {"out": pick(lists["sinks"], now.get("default_sink_name")), "in": pick(lists["sources"], now.get("default_source_name"))}

    def use_sound(self, name, mic=False):
        self.sys.must("pactl", "set-default-source" if mic else "set-default-sink", name)

    # ---- screens ----
    def screens(self):
        try:
            data = json.loads(self.sys.out("kscreen-doctor", "-j"))
        except ValueError:
            return []
        out = []
        for o in data.get("outputs", []):
            if not o.get("connected") or not o.get("enabled", True):
                continue
            modes, now = [], None
            for m in o.get("modes", []):
                size = m.get("size", {})
                row = {"id": str(m["id"]), "w": size.get("width", 0), "h": size.get("height", 0), "hz": round(m.get("refreshRate", 0))}
                if row["id"] == str(o.get("currentModeId")):
                    now = row
                if not any((x["w"], x["h"], x["hz"]) == (row["w"], row["h"], row["hz"]) for x in modes):
                    modes.append(row)
            modes.sort(key=lambda m: (-m["w"] * m["h"], -m["hz"]))
            out.append({"id": o["name"], "name": "Built-in screen" if o["name"].startswith(("eDP", "LVDS")) else o["name"],
                        "now": now, "modes": modes, "scale": o.get("scale", 1), "hdr": o.get("hdr"), "primary": o.get("priority") == 1})
        return sorted(out, key=lambda s: not s["primary"])

    def main_size(self):
        s = self.screens()
        return (s[0]["now"]["w"], s[0]["now"]["h"]) if s and s[0]["now"] else (1920, 1080)

    def set_screen(self, screen, **change):
        s = next((x for x in self.screens() if x["id"] == screen), None)
        if not s:
            raise LobbyError("That screen is not connected")
        args = []
        if "mode" in change:
            if change["mode"] not in [m["id"] for m in s["modes"]]:
                raise LobbyError("That screen cannot do that")
            args.append(f"output.{screen}.mode.{change['mode']}")
        if "scale" in change:
            args.append(f"output.{screen}.scale.{max(0.5, min(3, float(change['scale']))):g}")
        if "hdr" in change:
            word = "enable" if change["hdr"] else "disable"
            args += [f"output.{screen}.hdr.{word}", f"output.{screen}.wcg.{word}"]
        self.sys.must("kscreen-doctor", *args, say="The screen did not accept that")
        return {"before": s["now"]["id"] if s["now"] else None}

    def fastest(self):
        """The highest refresh rate at the size already in use. Many screens start at 60 Hz without saying so."""
        changed = []
        for s in self.screens():
            if not s["now"]:
                continue
            same = [m for m in s["modes"] if (m["w"], m["h"]) == (s["now"]["w"], s["now"]["h"])]
            best = max(same, key=lambda m: m["hz"], default=None)
            if best and best["hz"] > s["now"]["hz"] + 1:
                self.sys.run("kscreen-doctor", f"output.{s['id']}.mode.{best['id']}")
                changed.append(f"{s['name']} now runs at {best['hz']} Hz")
            self.sys.run("kscreen-doctor", f"output.{s['id']}.vrrpolicy.automatic")
        return changed

    # ---- updates and storage ----
    def system_version(self):
        try:
            deps = json.loads(self.sys.out("rpm-ostree", "status", "--json", timeout=30)).get("deployments", [])
        except ValueError:
            return {"version": "", "waiting": False, "undo": False}
        now = next((i for i, d in enumerate(deps) if d.get("booted")), 0)
        return {"version": deps[now].get("version", "") if deps else "", "waiting": now > 0, "undo": len(deps) > now + 1}

    def update(self, say):
        say("Updating the system")
        self.sys.must("pkexec", "bootc", "upgrade", timeout=None, say="The update failed")
        say("Updating apps")
        try:
            self.sys.slow("flatpak", "update", "-y", "--noninteractive")
        except LobbyError:
            pass                                               # the system is what matters here, and apps get another chance tomorrow
        ready = self.system_version()["waiting"]
        say("Restart when you are ready to switch to the new version" if ready else "Everything is up to date", "done", restart=ready)

    def undo_update(self):
        self.sys.must("pkexec", "bootc", "rollback", timeout=120, say="Could not go back")
        return {"say": "Restart to go back to the version before"}

    def storage(self):
        out = self.sys.out("df", "-B1", "--output=size,avail", self.sys.home).split()
        return {"size": int(out[-2]), "free": int(out[-1])} if len(out) >= 2 and out[-1].isdigit() else {"size": 0, "free": 0}

    # ---- power, and the full settings app ----
    def power(self, what):
        cmd = {"sleep": ["systemctl", "suspend"], "off": ["systemctl", "poweroff"], "restart": ["systemctl", "reboot"],
               "lock": ["loginctl", "lock-session"], "logout": ["busctl", "--user", "call", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", "logout"],
               "firmware": ["systemctl", "reboot", "--firmware-setup"]}.get(what)
        if not cmd:
            raise LobbyError("There is no such power option")
        self.sys.must(*cmd)

    def page(self, name=None):
        if name and name not in [p[1] for p in PAGES]:
            raise LobbyError("That settings page does not exist")
        self.sys.start("systemsettings", *([name] if name else []))
        return {"opened": True}
