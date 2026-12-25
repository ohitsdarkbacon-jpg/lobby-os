"""A pretend computer: real files in a temporary folder, and scripted answers for every command."""
import json
import tempfile
from pathlib import Path

from lobby.system import System


def write(path, text=""):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text) if isinstance(text, bytes) else path.write_text(text)
    return path


def exe(product="", marks=b"", size=2000):
    """Enough of a Windows program for Lobby: some bytes, and maybe a product name."""
    name = "ProductName\0\0".encode("utf-16-le") + product.encode("utf-16-le") + b"\0\0\0\0" if product else b""
    return b"MZ" + marks + b"\0" * size + name


class FakeSystem(System):
    def __init__(self):
        self.box = tempfile.TemporaryDirectory()
        base = Path(self.box.name)
        super().__init__(root=base, home=base / "home/player")
        self.home.mkdir(parents=True)
        self.log, self.answers, self.hooks, self.signals, self.tools = [], [], [], [], {"rar"}

    def say(self, start, text, code=0):
        """Answer every command that begins with these words. The newest rule wins."""
        self.answers.insert(0, (start.split(" "), code, text if isinstance(text, str) else json.dumps(text)))

    def on(self, word, fn):
        """Do something real when a command contains this word, such as creating the files an installer would."""
        self.hooks.append((word, fn))

    def run(self, *cmd, timeout=15, quiet=False):
        cmd = [str(c) for c in cmd]
        self.log.append(" ".join(cmd))
        for word, fn in self.hooks:
            if word in cmd:
                fn(cmd)
        for start, code, text in self.answers:
            if cmd[:len(start)] == start:
                return code, text
        return 0, ""

    def signal(self, pids, sig):
        self.signals.append((sorted(pids), sig))

    def which(self, name):
        return f"/usr/bin/{name}" if name in self.tools else None

    def ran(self, *words):
        """The commands that contain all of these words."""
        return [c for c in self.log if all(w in c for w in words)]


LIBRARY = '"libraryfolders"\n{\n "0"\n {\n  "path" "/home/player/.local/share/Steam"\n }\n "1"\n {\n  "path" "/mnt/games"\n }\n}\n'


def manifest(appid, name, flags=4, size=1000, last=5):
    return f'"AppState"\n{{\n "appid" "{appid}"\n "name" "{name}"\n "StateFlags" "{flags}"\n "SizeOnDisk" "{size}"\n "LastPlayed" "{last}"\n}}\n'


def desktop(name, extra="", cats="Utility;"):
    return f"[Desktop Entry]\nType=Application\nName={name}\nExec=run\nCategories={cats}\n{extra}\n[Desktop Action x]\nName=Wrong\n"


def furnish(s):
    """A lived-in computer: Steam with two drives, some apps, a laptop with two graphics cards."""
    steam = s.home / ".local/share/Steam"
    write(steam / "steamapps/libraryfolders.vdf", LIBRARY)
    write(steam / "steamapps/appmanifest_620.acf", manifest(620, "Portal 2", last=50, size=12_000_000_000))
    write(steam / "steamapps/appmanifest_1493710.acf", manifest(1493710, "Proton Experimental"))
    write(s.root / "mnt/games/steamapps/appmanifest_413150.acf", manifest(413150, "Stardew Valley", flags=1026, last=9))
    write(steam / "userdata/77/config/localconfig.vdf", '"UserLocalConfigStore"{"Software"{"valve"{"Steam"{"apps"{"620"{"Playtime" "2520"}}}}}}')
    write(steam / "appcache/librarycache/620/abc123/library_hero.jpg", b"jpg")
    write(steam / "appcache/librarycache/413150_header.jpg", b"jpg")
    apps = s.root / "usr/share/applications"
    write(apps / "org.kde.dolphin.desktop", desktop("Dolphin", "Name[zh_CN]=文件\nKeywords=files;folders;"))
    write(apps / "steam.desktop", desktop("Steam", cats="Network;Game;"))
    write(apps / "bazzite-steam-bpm.desktop", desktop("Steam Big Picture Mode", cats="Network;FileTransfer;Game;"))
    write(apps / "hidden.desktop", desktop("Hidden", "NoDisplay=true"))
    write(apps / "gnome-only.desktop", desktop("Gnome Only", "OnlyShowIn=GNOME;"))
    write(s.root / "var/lib/flatpak/exports/share/applications/org.mozilla.firefox.desktop", desktop("Firefox", cats="Network;WebBrowser;"))
    write(s.root / "var/lib/flatpak/exports/share/applications/net.tux-kart.Kart.desktop", desktop("Tux Kart", cats="Game;"))
    write(apps / "lobby.desktop", desktop("Back to Lobby", cats="System;"))
    write(s.home / ".local/share/applications/Hades.desktop", desktop("Hades", cats="Game;"))
    write(s.root / "sys/class/drm/card0/device/vendor", "0x8086\n")
    write(s.root / "sys/class/drm/card1/device/vendor", "0x10de\n")
    write(s.root / "sys/class/power_supply/BAT0/capacity", "84\n")
    write(s.root / "sys/class/power_supply/BAT0/status", "Charging\n")
    (s.home / "Downloads").mkdir()
    s.say("wpctl get-volume", "Volume: 0.40")
    s.say("brightnessctl -m", "intel_backlight,backlight,300,75%,400")
    s.say("nmcli radio wifi", "enabled\n")
    s.say("nmcli -t -f TYPE,STATE,CONNECTION", "wifi:connected:My\\:Home\nethernet:unavailable:\n")
    s.say("nmcli -t -f IN-USE,SIGNAL,SECURITY,SSID", "*:55:WPA2:My\\:Home\n :90:WPA2:My\\:Home\n :70::Cafe\n :30:WPA2 802.1X:Office\n :10:WPA2:\n")
    s.say("nmcli -t -f NAME,TYPE", "My\\:Home:802-11-wireless\n")
    s.say("bluetoothctl show", "Controller AA\n\tPowered: yes\n")
    s.say("bluetoothctl devices", "Device AA:BB:CC:DD:EE:01 Xbox Controller\nDevice AA:BB:CC:DD:EE:02 AA-BB-CC-DD-EE-02\n")
    s.say("bluetoothctl info", "\tPaired: yes\n\tConnected: yes\n\tBattery Percentage: 0x4c (76)\n")
    s.say("pactl -f json info", {"default_sink_name": "spk", "default_source_name": "mic"})
    s.say("pactl -f json list sinks", [{"name": "spk", "description": "Speakers"}, {"name": "hp", "description": "Headphones"}])
    s.say("pactl -f json list sources", [{"name": "mic", "description": "Mic"}, {"name": "spk.monitor", "description": "Monitor"}])
    s.say("kscreen-doctor -j", {"outputs": [{"name": "eDP-1", "connected": True, "enabled": True, "currentModeId": "2", "scale": 1.25, "priority": 1, "modes": [
        {"id": "1", "size": {"width": 1920, "height": 1080}, "refreshRate": 143.98}, {"id": "2", "size": {"width": 1920, "height": 1080}, "refreshRate": 60.0},
        {"id": "3", "size": {"width": 1280, "height": 720}, "refreshRate": 240.0}]}, {"name": "HDMI-1", "connected": False}]})
    s.say("rpm-ostree status", {"deployments": [{"version": "45.2", "booted": False}, {"version": "45.1", "booted": True}, {"version": "45.0"}]})
    s.say("df", "   1B-blocks        Avail\n512000000000 214000000000\n")
    s.say("lsblk", {"blockdevices": [{"path": "/dev/sda", "type": "disk", "children": [
        {"path": "/dev/sda1", "label": "STICK", "size": 32_000_000_000, "fstype": "exfat", "mountpoint": None},
        {"path": "/dev/sda2", "label": "EFI", "size": 300_000_000, "fstype": "vfat", "mountpoint": None, "parttypename": "EFI System"}]},
        {"path": "/dev/nvme0n1p3", "size": 500_000_000_000, "fstype": "btrfs", "mountpoint": "/var"}]})
    return s
