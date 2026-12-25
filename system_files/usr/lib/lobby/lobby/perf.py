"""Everything that exists to get more frames per second."""
import csv
from pathlib import Path

from .system import LobbyError

FPS = {"quiet": 30, "balanced": 60, "max": 0}
PROFILE = {"quiet": "power-saver", "balanced": "balanced", "max": "performance"}
PPD = ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles", "net.hadess.PowerProfiles", "ActiveProfile")
NVIDIA = "0x10de"

# Games get ten times the processor and disk share of everything else while they run
GAME_UNIT = ["--slice=games.slice", "--property=CPUWeight=1000", "--property=IOWeight=1000"]


class Perf:
    def __init__(self, system, prefs):
        self.sys, self.prefs = system, prefs
        self.hud = system.home / ".config/lobby/mangohud.conf"
        self.logs = system.home / ".local/share/lobby/fps"
        self.gaming = False

    @property
    def mode(self):
        return self.prefs.get("power", "max")

    # ---- graphics card ----
    def vendors(self):
        return {self.sys.read(p).strip() for p in self.sys.path("sys/class/drm").glob("card[0-9]/device/vendor")}

    def gpu_env(self):
        """Always the fast card. Laptops otherwise start some games on the slow built-in one."""
        v, env = self.vendors(), {}
        if NVIDIA in v:
            env["PROTON_ENABLE_NVAPI"] = "1"                         # DLSS and Reflex
            env["__GL_SHADER_DISK_CACHE_SKIP_CLEANUP"] = "1"         # keep compiled shaders, so less stutter next time
            if len(v) > 1:
                env.update({"__NV_PRIME_RENDER_OFFLOAD": "1", "__GLX_VENDOR_LIBRARY_NAME": "nvidia",
                            "__VK_LAYER_NV_optimus": "NVIDIA_only"})
        elif len(v) > 1:
            env["DRI_PRIME"] = "1"
        return env

    # ---- frame cap, counter and measuring, all through MangoHud ----
    def needs_hud(self, measure=False):
        """In Max mode without a counter there is nothing to add, so nothing is loaded into the game."""
        return bool(measure or FPS[self.mode] or self.prefs.get("fps"))

    def write_hud(self, measure=False):
        """MangoHud watches this file, so a new cap applies while the game runs."""
        lines = [f"fps_limit={FPS[self.mode] if not measure else 0}"]
        lines += ["fps_only", "font_size=20", "background_alpha=0.3"] if self.prefs.get("fps") or measure else ["no_display"]
        if measure:
            self.logs.mkdir(parents=True, exist_ok=True)
            lines += [f"output_folder={self.logs}", "autostart_log=20", "log_duration=60", "log_interval=0"]
        self.hud.parent.mkdir(parents=True, exist_ok=True)
        self.hud.write_text("\n".join(lines) + "\n")

    def env(self, measure=False):
        self.write_hud(measure)
        hud = {"MANGOHUD": "1", "MANGOHUD_CONFIGFILE": str(self.hud)} if self.needs_hud(measure) else {}
        return {**self.gpu_env(), **hud}

    def boost(self, screen):
        """Draw two thirds of the pixels in each direction and sharpen the result back up (AMD FSR)."""
        w, h = screen
        cap = FPS[self.mode]
        return ["gamescope", "-f", "-W", str(w), "-H", str(h), "-w", str(w * 2 // 3 // 2 * 2), "-h", str(h * 2 // 3 // 2 * 2),
                "-F", "fsr", *(["-r", str(cap)] if cap else []), "--"]

    # ---- the machine as a whole ----
    def profile(self, name):
        self.sys.run("busctl", "--system", "set-property", *PPD, "s", name)

    def set_mode(self, mode):
        if mode not in FPS:
            raise LobbyError("There is no such mode")
        self.prefs["power"] = mode
        self.write_hud()
        self.apply()
        return {"power": mode}

    def apply(self):
        """Full power only while something is being played: same fps, but a cool and quiet desktop."""
        self.profile(PROFILE[self.mode] if self.gaming or self.mode == "quiet" else "balanced")

    def game_time(self, on):
        """Called when the first game starts and when the last one ends."""
        if on == self.gaming:
            return False
        self.gaming = on
        self.apply()
        for part in ("app.slice", "background.slice"):               # browsers, chat, updates, indexing
            self.sys.run("systemctl", "--user", "set-property", "--runtime", part,
                         f"CPUWeight={20 if on else 100}", f"IOWeight={20 if on else 100}")
        self.sys.run("balooctl6", "suspend" if on else "resume")     # file indexing
        return True

    def first(self, units):
        """Flatpak puts its games between the other apps, so there the game has to be lifted out."""
        for part in ("app.slice", *units):
            self.sys.run("systemctl", "--user", "set-property", "--runtime", part, "CPUWeight=1000", "IOWeight=1000")

    # ---- proof ----
    def result(self, since):
        """Average fps and the slowest 1% from the newest MangoHud log, or None."""
        logs = [p for p in self.logs.glob("*.csv") if p.stat().st_mtime >= since - 1 and "summary" not in p.name] if self.logs.is_dir() else []
        if not logs:
            return None
        return summarize(max(logs, key=lambda p: p.stat().st_mtime).read_text(errors="replace"))


def summarize(text):
    """MangoHud logs start with system details, then a header row containing 'fps' and 'frametime'."""
    rows = list(csv.reader(text.splitlines()))
    head = next((i for i, r in enumerate(rows) if "frametime" in r), None)
    if head is None:
        return None
    col, times = rows[head].index("frametime"), []
    for r in rows[head + 1:]:
        try:
            t = float(r[col])
        except (ValueError, IndexError):
            continue
        if t > 0:
            times.append(t)
    if len(times) < 100:
        return None
    if sum(times) / len(times) > 1000:                                # some versions log microseconds
        times = [t / 1000 for t in times]
    slow = sorted(times)[-max(1, len(times) // 100):]
    return {"avg": round(1000 * len(times) / sum(times)), "low": round(1000 * len(slow) / sum(slow)), "frames": len(times)}
