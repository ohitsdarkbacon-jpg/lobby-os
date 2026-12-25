"""Starts the finished system on a pretend PC, uses it like a player would, and takes pictures.

    drive.py DISK FOLDER

FOLDER gets the pictures, the logs and a README that shows them. The exit code is 1 when something essential did not work.
"""
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

DISK, OUT = sys.argv[1], Path(sys.argv[2])
WORK = Path("pretend-pc")
AS_PLAYER = "runuser -u gamer -- env XDG_RUNTIME_DIR=/run/user/$(id -u gamer) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u gamer)/bus"
LOOK = f"""echo "start $(head -c 8 /proc/sys/kernel/random/boot_id)"
echo "login screen $(systemctl is-active display-manager.service)"
echo "player $([ -S /run/user/$(id -u gamer)/bus ] && echo in || echo out)"
echo "Lobby $({AS_PLAYER} busctl --user status org.lobby.Shell >/dev/null 2>&1 && echo up || echo down)"
echo "KDE desktop $(pgrep -x plasmashell >/dev/null && echo up || echo down)" """
LOBBY_UP = "busctl --user status org.lobby.Shell >/dev/null"
GAME_UP = "pgrep -f lobby-test/[g]ame.py"                       # the brackets keep it from finding itself
FIREFOX_UP = "flatpak ps --columns=application | grep -q org.mozilla.firefox"
checks, pictures, facts = [], [], []


def say(text):
    print(f"[{time.time() - began:5.0f}s] {text}", flush=True)


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))
    say(f"{'ok  ' if ok else 'FAIL'} {name} {detail}")
    return ok


def connect(path):
    for _ in range(100):
        s = socket.socket(socket.AF_UNIX)
        try:
            s.connect(str(path))
            return s
        except OSError:
            s.close()
            time.sleep(.2)
    raise SystemExit(f"The pretend PC did not switch on: {path}")


class Outside:
    """The screen, keyboard and mouse of the pretend PC."""
    def __init__(self, path):
        self.pipe = connect(path).makefile("rw")
        self.pipe.readline()
        self.ask("qmp_capabilities")

    def ask(self, name, **args):
        self.pipe.write(json.dumps({"execute": name, "arguments": args}) + "\n")
        self.pipe.flush()
        for line in self.pipe:
            r = json.loads(line)
            if "error" in r:
                say(f"{name}: {r['error']}")
            if "error" in r or "return" in r:
                return r
        raise SystemExit("The pretend PC switched itself off")

    def picture(self, name, about):
        file = f"{len(pictures) + 1:02d}-{name}.png"
        self.ask("screendump", filename=str((OUT / file).resolve()), format="png")
        pictures.append((file, about))
        say(f"picture {file}")

    def look(self):
        """The screen right now, thinned out, to compare with later."""
        file = (WORK / "look.ppm").resolve()
        self.ask("screendump", filename=str(file), format="ppm")
        return file.read_bytes()[::997]

    def press(self, *keys, wait=.3):
        self.ask("send-key", keys=[{"type": "qcode", "data": k} for k in keys], **{"hold-time": 90})
        time.sleep(.12 + wait)

    def write(self, text):
        for c in text:
            self.press(c, wait=.08)

    def click(self, x, y):
        """x and y from 0 to 1, from the top left."""
        self.ask("input-send-event", events=[{"type": "abs", "data": {"axis": a, "value": int(v * 32767)}} for a, v in (("x", x), ("y", y))])
        time.sleep(.2)
        for down in (True, False):
            self.ask("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": "left"}}])
            time.sleep(.1)


class Inside:
    """Runs commands in the pretend PC, as the player or as the system."""
    def __init__(self, path):
        self.sock, self.rest, self.n = connect(path), b"", 0

    def run(self, cmd, player=True, wait=30):
        self.n += 1
        self.sock.settimeout(10)
        self.sock.sendall(json.dumps({"id": self.n, "cmd": cmd, "player": player, "wait": wait}).encode() + b"\n")
        end = time.time() + wait + 5
        while time.time() < end:
            self.sock.settimeout(max(.1, end - time.time()))
            try:
                piece = self.sock.recv(65536)
            except TimeoutError:
                break
            *lines, self.rest = (self.rest + piece).split(b"\n")
            for line in lines:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r["id"] == self.n:
                    return r["code"], base64.b64decode(r["out"]).decode(errors="replace").strip()
        return None, ""

    def works(self, cmd, **more):
        return self.run(cmd, **more)[0] == 0

    def until(self, cmd, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if self.works(cmd):
                return True
            time.sleep(1)
        return False

    def cpu(self, seconds=10):
        """How much of one processor core Lobby uses."""
        read = 'grep -oP "^usage_usec \\K.*" "/sys/fs/cgroup$(systemctl --user show -P ControlGroup plasma-plasmashell.service)/cpu.stat"'
        a = self.run(read)[1]
        time.sleep(seconds)
        b = self.run(read)[1]
        return round((int(b) - int(a)) / seconds / 10_000, 1) if a.isdigit() and b.isdigit() else None

    def game(self):
        """The last note of the pretend game, and how old it is."""
        code, text = self.run('f=$XDG_RUNTIME_DIR/pretend-game.json; echo "$(( $(date +%s) - $(stat -c %Y $f) ))"; cat $f')
        age, _, note = text.partition("\n")
        try:
            return int(age), json.loads(note)
        except ValueError:
            return None, {}


def same(a, b):
    """Whether two looks at the screen show the same thing, give or take a clock."""
    return len(a) == len(b) and sum(abs(x - y) < 8 for x, y in zip(a, b)) > .95 * len(a)


def switch_on():
    code = next(p for p in ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_CODE.fd") if Path(p).exists())
    shutil.copy(code.replace("_CODE", "_VARS"), WORK / "vars.fd")
    return subprocess.Popen([
        "qemu-system-x86_64", "-name", "lobby", "-machine", "q35,accel=kvm", "-cpu", "host", "-smp", "4", "-m", "8G",
        "-drive", f"if=pflash,format=raw,readonly=on,file={code}", "-drive", f"if=pflash,format=raw,file={WORK / 'vars.fd'}",
        "-drive", f"file={DISK},format=raw,if=virtio,cache=unsafe", "-nic", "user,model=virtio-net-pci",
        "-vga", "none", "-device", "virtio-vga,xres=1920,yres=1080", "-display", "none",
        "-device", "qemu-xhci", "-device", "usb-tablet", "-audiodev", "none,id=quiet", "-device", "intel-hda", "-device", "hda-duplex,audiodev=quiet",
        "-device", "virtio-rng-pci", "-device", "virtio-serial-pci", "-serial", f"file:{OUT / 'startup.txt'}",
        "-chardev", f"socket,id=agent,path={WORK / 'agent.sock'},server=on,wait=off", "-device", "virtserialport,chardev=agent,name=lobby.test",
        "-qmp", f"unix:{WORK / 'qmp.sock'},server=on,wait=off"])


def wait_for_lobby(pc, inside):
    """Follow the start. Bazzite restarts by itself once, the first time."""
    before, logged_in, last_picture = "", None, 0
    while time.time() - began < 15 * 60:
        code, text = inside.run(LOOK, player=False, wait=15)
        state = text.replace("\n", ", ") if code == 0 else "no answer yet"
        if state != before:
            say(state)
            if time.time() - last_picture > 8 and len(pictures) < 8:
                pc.picture("starting", state)
                last_picture = time.time()
        before = state
        if "Lobby up" in state:
            return True
        logged_in = (logged_in or time.time()) if "player in" in state else None
        if logged_in and time.time() - logged_in > 150:
            return False                                       # logged in, but Lobby does not come
        time.sleep(3)
    return False


def play(pc, inside):
    """What a player does in the first minutes."""
    up = time.time()
    gone = inside.until("! pgrep -x ksplashqml >/dev/null", 60)
    took = round(time.time() - up)
    check("The loading screen makes way for Lobby", gone and took < 20, f"{took} seconds")
    time.sleep(3)
    pc.picture("first-look", "The very first thing you see")
    time.sleep(15)
    check("Lobby stays up", inside.works(LOBBY_UP))
    check("The normal KDE desktop is not running", not inside.works("pgrep -x plasmashell"))

    pc.press("esc", wait=2)
    keys = inside.works('grep -q \'"welcome": true\' ~/.config/lobby/settings.json')
    check("The keyboard works without clicking first", keys)
    if not keys:
        pc.click(.5, .12)
        pc.press("esc", wait=2)
    pc.picture("home", "Home")
    facts.append(f"On its home screen Lobby uses {inside.cpu()}% of one processor core")
    for tab, x in (("apps", 198), ("files", 275), ("games", 108)):
        pc.click(x / 1920, 44 / 1080)
        time.sleep(3)
        if tab != "games":
            pc.picture(tab, f"{tab.title()}, opened with the mouse")

    pc.write("pret")
    time.sleep(2)
    pc.picture("find", "Typing finds things")
    pc.press("ret", wait=1)
    running = inside.until("[ -s $XDG_RUNTIME_DIR/pretend-game.json ]", 30)
    time.sleep(12)
    age, note = inside.game()
    check("A game starts from Lobby", running and age is not None and age < 4, f"{note}")
    pc.picture("game", "A pretend game that fills the screen")
    busy = inside.cpu()
    check("Lobby rests while a game runs", busy is not None and busy < 3, f"{busy}% of one core")

    pc.press("meta_l", "q", wait=4)
    pc.picture("panel-over-game", "Windows + Q during the game")
    age, note = inside.game()
    check("The panel over a game gets the keyboard", note.get("keys") is False, f"{note}")
    pc.press("esc", wait=4)
    pc.picture("back-in-game", "Escape goes back to the game")
    age, note = inside.game()
    check("Escape gives the game the screen and keyboard back", age is not None and age < 4 and note.get("keys"), f"{note}")

    pc.press("meta_l", "h", wait=7)
    pc.picture("home-with-game", "Windows + H: home, and the game waits")
    age, note = inside.game()
    check("The game is paused while you are home", age is not None and age >= 4, f"last frame {age}s ago")
    say(inside.run("systemctl --user list-units --no-legend --all '*game*' '*scope'")[1])
    pc.press("ret", wait=5)
    age, later = inside.game()
    check("Enter resumes it where it was", age is not None and age < 4 and later.get("keys") and later["frame"] > note["frame"], f"{later}")
    pc.press("meta_l", "q", wait=3)
    pc.press("down", wait=.5)
    pc.press("ret", wait=5)
    check("Quit game closes it", not inside.works(GAME_UP))
    pc.picture("after-quit", "Home again after quitting the game")
    home = pc.look()
    inside.run("systemctl --user thaw $(systemctl --user list-units --no-legend --plain 'lobby-game-*' | cut -d' ' -f1); pkill -9 -f lobby-test/[g]ame.py")
    time.sleep(3)

    if check("A web browser installs by itself", inside.until("flatpak info org.mozilla.firefox >/dev/null", 420)):
        time.sleep(6)
        pc.write("firefox")
        time.sleep(2)
        pc.press("ret", wait=1)
        opened = inside.until(FIREFOX_UP, 40)
        time.sleep(20)
        check("Apps open from Lobby", opened and inside.works(FIREFOX_UP))
        pc.picture("browser", "Firefox, opened from Lobby")
        pc.press("meta_l", "q", wait=4)
        pc.picture("panel-over-app", "Windows + Q over an app")
        pc.press("ret", wait=4)
        check("The panel's Home button leaves an app", same(home, pc.look()))
        pc.press("meta_l", wait=4)
        app = pc.look()
        pc.press("meta_l", wait=4)
        pc.picture("home-over-app", "The Windows key goes home from an app")
        check("The Windows key switches between Lobby and an app", not same(home, app) and same(home, pc.look()))

        inside.run("rm -f $XDG_RUNTIME_DIR/pretend-game.json")
        pc.press("ret", wait=1)
        running = inside.until("[ -s $XDG_RUNTIME_DIR/pretend-game.json ]", 30)
        time.sleep(6)
        pc.press("meta_l", wait=5)
        age, note = inside.game()
        check("The Windows key does nothing during a game", running and age is not None and age < 4 and note.get("keys"), f"{note}")
        pc.press("meta_l", "q", wait=3)
        pc.press("down", wait=.5)
        pc.press("ret", wait=5)
        check("After a game you are home, not in the app behind it", not inside.works(GAME_UP) and same(home, pc.look()))
        inside.run("flatpak kill org.mozilla.firefox")
        time.sleep(4)
    else:
        say(inside.run("flatpak list; nmcli networking connectivity; systemctl --user list-units --no-legend '*flatpak*' 'run-*'")[1])

    pc.press("tab", wait=3)
    pc.picture("quick-panel", "Tab opens the Quick panel")
    pc.press("esc", wait=1)

    inside.run("pkill -9 -f '[p]ython3 -m lobby'")             # the brackets keep it from finding itself
    time.sleep(3)
    check("Lobby comes back after a crash", inside.until(LOBBY_UP, 30))
    time.sleep(8)
    pc.picture("after-crash", "A few seconds after Lobby crashed on purpose")

    inside.run("lobby-ctl classic", wait=60)
    check("The classic desktop opens", inside.until("pgrep -x plasmashell", 40))
    time.sleep(20)
    pc.picture("classic", "The normal KDE desktop, the way out if Lobby fails")
    before = pc.look()
    pc.press("meta_l", wait=4)
    check("There, the Windows key opens the start menu", not same(before, pc.look()))
    pc.picture("classic-menu", "The Windows key opens the start menu there")
    inside.run("lobby-ctl lobby", wait=60)
    check("Back from the classic desktop to Lobby", inside.until(LOBBY_UP, 40))
    time.sleep(8)
    pc.picture("back-in-lobby", "Back in Lobby")


def logs(inside):
    user = f"{AS_PLAYER} "
    for file, cmd in {
        "lobby.txt": "journalctl -b --no-pager -o short-monotonic _SYSTEMD_USER_UNIT=plasma-plasmashell.service",
        "windows.txt": "journalctl -b --no-pager -o short-monotonic _SYSTEMD_USER_UNIT=plasma-kwin_wayland.service | tail -n 400",
        "login.txt": "journalctl -b --no-pager -o short-monotonic -u display-manager.service -u plasmalogin.service -u bazzite-hardware-setup.service -u lobby-test-player.service | tail -n 300",
        "warnings.txt": "journalctl -b --no-pager -o short-monotonic -p warning | tail -n 500",
        "everything.txt": "journalctl -b --no-pager -o short-monotonic | tail -n 6000",
        "computer.txt": f"""cat /usr/lib/os-release; uname -r; cat /proc/cmdline
            rpm -q plasma-login-manager sddm kwin plasma-workspace webkitgtk6.0 gtk4-layer-shell bazzite-portal
            echo; echo "--- failed"; systemctl --failed --no-pager; {user} systemctl --user --failed --no-pager
            echo; echo "--- memory"; free -m; echo; echo "--- busiest"; ps aux --sort=-%mem | head -n 25
            echo; echo "--- start-up time"; systemd-analyze; systemd-analyze blame --no-pager | head -n 20
            echo; echo "--- starts by itself"; ls /etc/xdg/autostart ~gamer/.config/autostart
            echo; echo "--- screens"; {user} systemd-run --user --pipe --wait --quiet kscreen-doctor -o
            echo; echo "--- Lobby"; {user} systemctl --user status plasma-plasmashell.service --no-pager -n 0; cat ~gamer/.config/lobby/settings.json
            echo; echo "--- bootc"; bootc status""",
    }.items():
        code, text = inside.run(cmd, player=False, wait=60)
        (OUT / file).write_text(text + "\n")


def report():
    good = checks and all(ok for _, ok, _ in checks)
    lines = ["# Test start", "", f"{time.strftime('%Y-%m-%d %H:%M')} UTC. {'Everything worked.' if good else 'Something did not work.'}", "",
             *[f"- {'✅' if ok else '❌'} {name}{f' ({detail})' if detail else ''}" for name, ok, detail in checks], "", *facts, ""]
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("\n".join(lines))
    for file, about in reversed(pictures):
        lines += [f"## {about}", "", f"![{about}]({file})", ""]
    (OUT / "README.md").write_text("\n".join(lines))
    return good


began = time.time()
WORK.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)
computer = switch_on()
try:
    pc, inside = Outside(WORK / "qmp.sock"), Inside(WORK / "agent.sock")
    if check("Lobby starts", wait_for_lobby(pc, inside)):
        play(pc, inside)
    else:
        pc.picture("stuck", "This is where it stopped")
    logs(inside)
except Exception as e:
    check("The test itself", False, re.sub(r"\s+", " ", repr(e))[:200])
    raise
finally:
    good = report()
    computer.kill()
sys.exit(0 if good else 1)
