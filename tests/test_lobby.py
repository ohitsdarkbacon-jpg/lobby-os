"""Runs in the image build, and on any computer in a browser through tests/index.html."""
import json
import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from fake import FakeSystem, desktop, exe, furnish, write  # noqa: E402
from lobby import installs, pad, perf, steam  # noqa: E402
from lobby.core import Core  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        self.s = furnish(FakeSystem())
        self.events = []
        self.c = Core(self.s, emit=lambda n, d: self.events.append((n, d)), background=lambda fn: fn())

    def ok(self, name, /, **args):
        r = self.c.call(name, args)
        self.assertNotIn("error", r, r)
        json.dumps(r)                                          # everything must survive the trip to the interface
        return r["ok"]

    def bad(self, name, /, **args):
        r = self.c.call(name, args)
        self.assertIn("error", r)
        return r["error"]

    def games(self):
        return {g["name"]: g for g in self.ok("state")["games"]}

    def last_job(self):
        return [d for n, d in self.events if n == "job"][-1]


class Library(Case):
    def test_steam_games_from_every_drive(self):
        g = self.games()
        self.assertEqual((g["Portal 2"]["minutes"], g["Portal 2"]["ready"], g["Portal 2"]["art"]), (2520, True, True))
        self.assertFalse(g["Stardew Valley"]["ready"])         # still downloading
        self.assertNotIn("Proton Experimental", g)
        self.assertEqual(self.ok("state")["games"][0]["name"], "Portal 2")     # last played comes first

    def test_other_stores_and_apps(self):
        self.assertIn("Hades", self.games())
        apps = {a["name"]: a["tool"] for a in self.ok("state")["apps"]}
        self.assertEqual(apps, {"Dolphin": True, "Firefox": False, "Steam": False, "Steam Big Picture Mode": True})
        self.assertEqual(Core(self.s, lang="zh_CN").apps.get("org.kde.dolphin")["name"], "文件")

    def test_no_steam_at_all(self):
        c = Core(FakeSystem(), background=lambda fn: fn())
        self.assertEqual(c.call("state")["ok"]["games"], [])

    def test_vdf_escapes(self):
        self.assertEqual(steam.parse_vdf('"a" { "p" "C:\\\\x \\"y\\"" "b" { } "q" "1" }'), {"a": {"p": 'C:\\x "y"', "b": {}, "q": "1"}})


class Names(unittest.TestCase):
    def test_titles(self):
        for file, want in {"Setup_Sky.Runner_v1.2.0_(64bit).exe": "Sky Runner", "setup_stardew_valley_1.6.8.exe": "Stardew Valley", "Portal 2.zip": "Portal 2",
                           "CoolGame-win64-v3.zip": "CoolGame", "installer.exe": "installer", "Half-Life 2 Setup.msi": "Half Life 2", "超级游戏_v1.0.zip": "超级游戏"}.items():
            self.assertEqual(installs.clean_title(file).lower(), want.lower())

    def test_kinds(self):
        s = FakeSystem()
        for file, data, want in [("Game Setup.exe", b"", "installer"), ("plain.exe", exe(marks=b"Nullsoft"), "installer"), ("plain2.exe", exe(), "windows"), ("a.msi", b"", "installer"),
                                 ("a.zip", b"", "archive"), ("a.part1.rar", b"", "archive"), ("a.part2.rar", b"", None), ("a.AppImage", b"", "linux"), ("a.deb", b"", "package"), ("a.pdf", b"", None)]:
            self.assertEqual(installs.classify(write(s.home / file, data)), want, file)

    def test_picks_the_game_not_its_helpers(self):
        s = FakeSystem()
        for file, n in {"Sky Runner/SkyRunner.exe": 600_000, "Sky Runner/UnityCrashHandler64.exe": 1_000_000, "Sky Runner/unins000.exe": 3_000_000,
                        "Sky Runner/_CommonRedist/vcredist_x64.exe": 20_000_000, "Sky Runner/Engine/Binaries/SkyRunner-Win64-Shipping.exe": 30_000_000}.items():
            write(s.home / file, b"0" * n)
        found = installs.candidates(s.home, "Sky Runner")
        self.assertEqual(installs.choose(found).name, "SkyRunner.exe")
        self.assertEqual(len(found), 2)

    def test_asks_when_unsure(self):
        s = FakeSystem()
        for f in ("one.exe", "two.exe"):
            write(s.home / f, b"0" * 5000)
        self.assertIsNone(installs.choose(installs.candidates(s.home, "Mystery")))


class Installing(Case):
    def put(self, name, data=b""):
        return str(write(self.s.home / "Downloads" / name, data))

    def installer_makes(self, files):
        def fn(cmd):
            prefix = next(c for c in cmd if c.startswith("--setenv=WINEPREFIX=")).split("=", 2)[2]
            write(Path(prefix) / "drive_c/windows/system32/notepad.exe", exe())
            write(Path(prefix) / "drive_c/Program Files/Internet Explorer/iexplore.exe", exe())
            for f, d in files.items():
                write(Path(prefix) / "drive_c" / f, d)
        self.s.on("umu-run", fn)

    def test_downloads_show_up(self):
        self.put("Sky.Runner_v1.2_setup.exe")
        self.put("movie.mp4")
        self.put("half.zip.part")
        self.assertEqual([d["name"] for d in self.ok("downloads")], ["Sky Runner"])
        self.ok("downloads.skip", path=self.ok("downloads")[0]["path"])
        self.assertEqual(self.ok("downloads"), [])

    def test_installer_to_playable(self):
        path = self.put("Sky.Runner_v1.2_setup.exe")
        self.installer_makes({"Program Files (x86)/Sky Runner/SkyRunner.exe": exe("Sky Runner: Deluxe", size=900_000), "Program Files (x86)/Sky Runner/unins000.exe": exe()})
        self.ok("games.install", path=path)
        job = self.last_job()
        self.assertEqual((job["state"], job["title"]), ("done", "Sky Runner: Deluxe"))
        cmd = self.s.ran("umu-run", "--wait")[0]
        self.assertIn("--setenv=PROTONPATH=GE-Proton", cmd)
        self.assertIn("Sky Runner: Deluxe", self.games())
        self.assertEqual(self.ok("downloads"), [])             # done with that file
        again = Core(self.s, background=lambda fn: fn())       # still there after a restart
        self.assertIn("Sky Runner: Deluxe", [g["name"] for g in again.call("state")["ok"]["games"]])

    def test_msi(self):
        self.installer_makes({"Program Files/Tool/Tool.exe": exe()})
        self.ok("games.install", path=self.put("Tool.msi"))
        self.assertTrue(self.s.ran("umu-run msiexec /i"))
        self.assertEqual(self.last_job()["state"], "done")

    def test_zip_with_a_game(self):
        self.s.on("7z", lambda cmd: write(Path(next(c for c in cmd if c.startswith("-o"))[2:]) / "Cave/Cave.exe", exe(size=50_000)))
        self.ok("games.install", path=self.put("Cave v2.zip"))
        self.assertEqual(self.last_job()["state"], "done")
        self.assertIn("Cave", self.games())

    def test_zip_with_an_installer_inside(self):
        self.s.on("rar", lambda cmd: write(Path(cmd[-1]) / "setup.exe", exe()))
        self.installer_makes({"Games/Deep/Deep.exe": exe()})
        self.ok("games.install", path=self.put("Deep.rar"))
        self.assertEqual(self.last_job()["state"], "done")
        self.assertIn("Deep", self.games())

    def test_question_when_unsure(self):
        def fn(cmd):
            out = Path(next(c for c in cmd if c.startswith("-o"))[2:])
            write(out / "alpha.exe", exe()), write(out / "beta.exe", exe())
        self.s.on("7z", fn)
        self.ok("games.install", path=self.put("Mystery.7z"))
        job = self.last_job()
        self.assertEqual((job["state"], len(job["choices"])), ("ask", 2))
        self.assertIn("already", self.bad("games.install", path=job["file"]))
        self.ok("games.answer", job=job["id"], path=job["choices"][1]["path"])
        self.assertIn("Mystery", self.games())
        self.bad("games.answer", job=job["id"], path=job["choices"][1]["path"])

    def test_nothing_installed_cleans_up(self):
        self.ok("games.install", path=self.put("Broken setup.exe"))
        self.assertEqual(self.last_job()["state"], "failed")
        self.assertEqual(list((self.s.home / "Games/Lobby").iterdir()), [])

    def test_appimage_and_packages(self):
        self.ok("games.install", path=self.put("Tux.AppImage", b"x"))
        self.assertIn("Tux", self.games())
        g = next(iter(self.c.games.own.values()))
        self.assertTrue(os.access(g["exe"], os.X_OK) or os.stat(g["exe"]).st_mode & 0o100)
        self.ok("games.install", path=self.put("thing.deb"))
        self.assertIn("Find", self.last_job()["text"])

    def test_same_name_twice(self):
        for _ in range(2):
            self.ok("games.install", path=self.put("Solo.exe", exe()))
        self.assertEqual(len([g for g in self.ok("state")["games"] if g["name"] == "Solo"]), 2)


class Playing(Case):
    def setUp(self):
        super().setUp()
        self.ok("games.install", path=str(write(self.s.home / "Downloads/Solo.exe", exe())))
        self.id = "windows:solo"
        self.s.log.clear()

    def up(self, *units):
        self.s.say("systemctl --user list-units", "\n".join(f"{u if u.endswith('.scope') else u + '.service'} loaded active running x" for u in units))

    def steam_runs(self, appid=620):
        write(self.s.root / "proc/100/cmdline", f"/steam/reaper\0SteamLaunch\0AppId={appid}\0--\0game")
        for pid, parent in ((100, 1), (101, 100), (102, 101), (200, 1)):
            write(self.s.root / f"proc/{pid}/stat", f"{pid} (a (b) c) S {parent} 0 0")

    def test_max_mode_adds_nothing_to_the_game(self):
        self.ok("games.play", id=self.id)
        cmd = self.s.ran("umu-run")[0]
        self.assertIn("__NV_PRIME_RENDER_OFFLOAD=1", cmd)       # the fast card on a laptop
        self.assertIn("--property=CPUWeight=1000", cmd)
        self.assertNotIn("MANGOHUD", cmd)
        self.assertTrue(self.s.ran("busctl", "performance"))
        self.assertTrue(self.s.ran("app.slice", "CPUWeight=20"))
        self.assertLess(self.s.log.index(self.s.ran("busctl", "performance")[0]), self.s.log.index(cmd))      # full power first

    def test_caps(self):
        self.ok("power.mode", mode="balanced")
        self.ok("games.play", id=self.id)
        self.assertIn("MANGOHUD=1", self.s.ran("umu-run")[0])
        self.assertIn("fps_limit=60", self.c.perf.hud.read_text())
        self.ok("power.mode", mode="quiet")
        self.assertIn("fps_limit=30", self.c.perf.hud.read_text())     # while it runs
        self.assertTrue(self.s.ran("busctl", "power-saver"))
        self.bad("power.mode", mode="warp")

    def test_power_goes_back_after_playing(self):
        self.ok("games.play", id=self.id)
        self.up("lobby-game-windows-solo")
        self.c.tick()
        self.assertTrue(self.c.perf.gaming)
        self.up()
        self.c.games.since[self.id] = time.time() - 600
        self.s.log.clear()
        self.assertTrue(self.c.tick())
        self.assertFalse(self.c.perf.gaming)
        self.assertTrue(self.s.ran("busctl", "s balanced"))
        self.assertTrue(self.s.ran("app.slice", "CPUWeight=100"))
        self.assertEqual(self.games()["Solo"]["minutes"], 10)

    def test_boost(self):
        self.ok("games.boost", id=self.id)
        self.ok("games.play", id=self.id)
        cmd = self.s.ran("umu-run")[0]
        self.assertIn("gamescope -f -W 1920 -H 1080 -w 1280 -h 720 -F fsr -- umu-run", cmd)
        self.assertIn("DLSS", self.bad("games.boost", id="steam:620"))

    def test_measure(self):
        self.ok("games.play", id=self.id, measure=True)
        self.assertIn("autostart_log=20", self.c.perf.hud.read_text())
        rows = "\n".join(f"100,{10 if i % 100 else 40},5" for i in range(1000))
        write(self.c.perf.logs / "Solo_2026.csv", f"os,cpu\nx,y\nfps,frametime,cpu_load\n{rows}\n")
        self.up()
        self.c.games.since[self.id] -= 300
        self.c.tick()
        self.assertEqual(self.games()["Solo"]["fps"], {"avg": 97, "low": 25, "frames": 1000})
        self.ok("games.fix", id=self.id)
        self.assertIsNone(self.games()["Solo"]["fps"])          # a different setup has its own result

    def test_measure_a_steam_game(self):
        self.ok("games.play", id="steam:620", measure=True)
        write(self.c.perf.logs / "portal2_2026.csv", "fps,frametime\n" + "200,5\n" * 500)
        self.c.games.since["steam:620"] -= 300
        self.c.tick()
        self.assertEqual(self.games()["Portal 2"]["fps"], {"avg": 200, "low": 200, "frames": 500})

    def test_measure_ignores_junk(self):
        self.assertIsNone(perf.summarize("nothing\nhere"))
        self.assertIsNone(perf.summarize("fps,frametime\n60,16\n"))

    def test_steam_start_and_pause(self):
        self.ok("games.play", id="steam:620")
        self.assertIn("steam://rungameid/620", self.s.ran("steam -silent")[0])
        self.steam_runs()
        self.ok("games.pause", id="steam:620")
        self.assertEqual(self.s.signals[-1], ([100, 101, 102], "SIGSTOP"))
        self.assertTrue(self.games()["Portal 2"]["paused"])
        self.ok("games.play", id="steam:620")                  # Play on a paused game resumes it
        self.assertEqual(self.s.signals[-1][1], "SIGCONT")

    def test_starting_another_game_pauses_the_first(self):
        self.steam_runs()
        self.ok("games.play", id=self.id)
        self.assertEqual(self.s.signals[-1][1], "SIGSTOP")

    def test_quit_thaws_first(self):
        self.up("lobby-game-windows-solo")
        self.ok("games.pause", id=self.id)
        self.s.log.clear()
        self.ok("games.quit", id=self.id)
        verbs = [c.split()[2] for c in self.s.log if "lobby-game-windows-solo" in c]
        self.assertEqual(verbs, ["thaw", "stop"])

    def test_games_from_other_places_pause_too(self):
        self.ok("games.play", id="app:Hades")
        cmd = self.s.ran("gio launch", "Hades.desktop")[0]
        self.assertTrue(all(w in cmd for w in ("--scope", "--unit=lobby-game-app-hades", "--slice=games.slice", "__NV_PRIME_RENDER_OFFLOAD=1")), cmd)
        self.up("lobby-game-app-hades.scope")
        self.c.tick()
        self.assertTrue(self.games()["Hades"]["running"])
        self.c.games.below = "window-1"
        self.ok("games.pause", id="app:Hades")
        self.assertTrue(self.s.ran("systemctl --user freeze lobby-game-app-hades.scope"))
        self.assertEqual([self.c.games.is_paused(w) for w in ("window-1", "window-2", None)], [True, False, False])
        self.c.tick()
        self.assertFalse(self.c.perf.gaming)                   # a paused game needs no power
        self.ok("games.play", id="app:Hades")
        self.assertTrue(self.s.ran("systemctl --user thaw lobby-game-app-hades.scope"))
        self.assertFalse(self.c.games.is_paused("window-1"))
        self.c.games.since["app:Hades"] -= 90
        self.up()
        self.c.tick()
        g = self.games()["Hades"]
        self.assertEqual((g["running"], g["minutes"]), (False, 2))
        self.assertEqual(Core(self.s).prefs["played"], {"Hades": 90})

    def test_flatpak_games(self):
        self.ok("games.play", id="app:net.tux-kart.Kart")
        unit = "app-flatpak-net.tux\\x2dkart.Kart-1234.scope"
        self.up(unit, "app-flatpak-org.mozilla.firefox-99.scope")
        self.c.tick()
        self.assertEqual(self.c.games.running(), {"app:net.tux-kart.Kart": [unit]})
        self.assertTrue(self.s.ran("set-property", unit, "CPUWeight=1000"))
        self.assertTrue(self.s.ran("set-property", "app.slice CPUWeight=1000"))
        self.assertFalse(self.s.ran("set-property", "firefox"))
        self.s.log.clear()
        self.c.tick()
        self.assertFalse(self.s.ran("set-property"))           # once is enough
        self.ok("games.quit", id="app:net.tux-kart.Kart")
        self.assertTrue(self.s.ran("systemctl --user stop", unit))

    def test_a_shortcut_that_hands_over_keeps_full_power(self):
        self.ok("games.play", id="app:Hades")
        self.up("lobby-game-app-hades.scope")
        self.c.tick()
        self.up()                                              # Heroic has it now
        self.c.tick()
        self.assertTrue(self.c.perf.gaming)
        self.c.games.outside -= 300
        self.c.on_windows([{"id": "1", "full": True, "small": False, "active": False}])
        self.c.tick()
        self.assertTrue(self.c.perf.gaming)                    # it still fills the screen
        self.c.on_windows([])
        self.c.tick()
        self.assertFalse(self.c.perf.gaming)

    def test_slow_starts_are_not_failures(self):
        self.ok("games.play", id="steam:620", measure=True)
        self.c.games.since["steam:620"] -= 60
        self.c.tick()
        self.assertNotIn("fps", [n for n, _ in self.events])
        self.assertTrue(self.c.perf.gaming)

    def test_problems_are_plain(self):
        self.assertIn("not running", self.bad("games.pause", id=self.id))
        self.s.say("systemd-run", "x\numu-run: no network", code=1)
        self.assertEqual(self.bad("games.play", id=self.id), "It could not start: umu-run: no network")
        Path(self.c.games.own[self.id]["exe"]).unlink()
        self.assertIn("missing its files", self.bad("games.play", id=self.id))
        self.assertEqual(self.bad("games.play", id="app:Hades"), "Hades could not start")
        self.assertIn("cannot do", self.bad("format.disk"))

    def test_fix_steps_through_and_comes_back(self):
        said = [self.ok("games.fix", id=self.id)["say"] for _ in range(4)]
        self.assertEqual(len(set(said)), 4)
        self.assertEqual(self.c.games.own[self.id]["fix"], 0)

    def test_remove_and_move(self):
        self.ok("games.app", id=self.id)
        self.assertIn("Solo", [a["name"] for a in self.ok("state")["apps"]])
        self.ok("games.remove", id=self.id)
        self.assertTrue(self.s.ran("gio trash", "Games/Lobby/solo"))
        self.assertNotIn("Solo", [a["name"] for a in self.ok("state")["apps"]])

    def test_steam_app_uses_the_fast_card(self):
        self.ok("apps.open", id="steam")
        self.assertIn("__NV_PRIME_RENDER_OFFLOAD=1", self.s.ran("systemd-run", "-- steam")[0])


class AppsAndFiles(Case):
    def test_store(self):
        self.s.say("flatpak search", "org.videolan.VLC\tVLC\tPlays\norg.mozilla.firefox\tFirefox\tWeb\nNo matches found\n")
        self.assertEqual([a["id"] for a in self.ok("apps.search", q="vl")], ["org.videolan.VLC"])
        self.ok("apps.install", id="org.videolan.VLC", name="VLC")
        self.assertTrue(self.s.ran("flatpak install", "flathub org.videolan.VLC"))
        self.ok("apps.install", id="--from=evil", name="x")
        self.assertEqual(self.last_job()["state"], "failed")
        self.assertIn("part of the system", self.bad("apps.remove", id="org.kde.dolphin"))
        self.ok("apps.remove", id="org.mozilla.firefox")

    def test_gets_a_browser_once(self):
        def go(online):
            self.s.say("nmcli networking connectivity", online)
            c = Core(self.s, background=lambda fn: fn())
            c.begin()
            c.tick()
            return len(self.s.ran("flatpak install", "org.mozilla.firefox"))
        self.assertEqual(go("full\n"), 0)                      # there already is one
        (self.s.root / "var/lib/flatpak/exports/share/applications/org.mozilla.firefox.desktop").unlink()
        self.assertEqual(go("none\n"), 0)
        self.assertEqual(go("full\n"), 1)
        self.assertEqual(go("full\n"), 1)                      # not again when the player removes it

    def test_files(self):
        home = str(self.s.home)
        self.ok("files.mkdir", path=home, name="School")
        self.ok("files.mkdir", path=home, name="School")
        write(self.s.home / "School/essay.txt", "hello")
        names = [i["name"] for i in self.ok("files.list")["items"]]
        self.assertEqual(names, ["Downloads", "School", "School 2"])
        self.ok("files.copy", path=home + "/School/essay.txt", to=home + "/School")
        self.assertTrue((self.s.home / "School/essay 2.txt").exists())
        self.ok("files.rename", path=home + "/School/essay 2.txt", name="copy.txt")
        self.ok("files.move", path=home + "/School/copy.txt", to=home + "/School 2")
        self.assertTrue((self.s.home / "School 2/copy.txt").exists())
        self.assertIn("already", self.bad("files.rename", path=home + "/School 2", name="School"))
        for name in ("", "..", "a/b"):
            self.bad("files.mkdir", path=home, name=name)
        self.ok("files.copy", path=home + "/School", to=home + "/School")
        self.assertIn("inside itself", self.last_job()["text"])
        self.assertIn("needed by the system", self.bad("files.trash", path=home))
        self.assertIn("gone", self.bad("files.list", path=home + "/nope"))

    def test_opening_a_download_installs_it(self):
        p = write(self.s.home / "Downloads/Solo.exe", exe())
        self.ok("files.open", path=str(p))
        self.assertIn("Solo", self.games())
        self.ok("files.open", path=str(write(self.s.home / "a.pdf")))
        self.assertTrue(self.s.ran("xdg-open", "a.pdf"))

    def test_drives(self):
        drives = [p for p in self.ok("files.places") if p.get("drive")]
        self.assertEqual([d["name"] for d in drives], ["STICK"])      # no boot partition, no system disk
        self.bad("files.mount", device="/dev/nvme0n1p3")


class SettingsCase(Case):
    def test_status(self):
        s = self.ok("status")
        self.assertEqual((s["vol"], s["bri"], s["bt"], s["battery"]), (40, 75, True, {"pct": 84, "charging": True}))
        self.assertEqual(s["wifi"], {"on": True, "name": "My:Home", "wired": False, "here": True})
        self.s.say("nmcli -t -f TYPE,STATE,CONNECTION", "ethernet:connected:Wired connection 1\nloopback:connected (externally):lo\n")
        self.assertEqual(self.ok("status")["wifi"], {"on": True, "name": "", "wired": True, "here": False})

    def test_wifi(self):
        l = self.ok("wifi.list")
        self.assertEqual([(n["name"], n["used"], n["locked"], n["work"]) for n in l], [("My:Home", True, True, False), ("Cafe", False, False, False), ("Office", False, True, True)])
        self.assertTrue(l[0]["saved"])
        self.s.say("nmcli --wait", "Error: Secrets were required, but not provided.", code=4)
        self.assertEqual(self.bad("wifi.connect", name="Cafe", password="no"), "That password did not work")

    def test_bluetooth_and_sound(self):
        self.assertEqual([(d["name"], d["battery"]) for d in self.ok("bt.list")], [("Xbox Controller", 76)])
        self.bad("bt.use", id="; rm", action="connect")
        s = self.ok("sound.list")
        self.assertEqual([[x["name"] for x in s["out"]], [x["name"] for x in s["in"]]], [["Speakers", "Headphones"], ["Mic"]])

    def test_screen(self):
        s = self.ok("screen.list")
        self.assertEqual((len(s), s[0]["now"]["hz"], [m["id"] for m in s[0]["modes"]]), (1, 60, ["1", "2", "3"]))
        self.assertEqual(self.ok("screen.set", id="eDP-1", mode="1"), {"before": "2"})
        self.assertTrue(self.s.ran("kscreen-doctor output.eDP-1.mode.1"))
        self.bad("screen.set", id="eDP-1", mode="99")

    def test_first_login_picks_the_fastest_refresh_rate_once(self):
        self.c.begin()
        self.assertTrue(self.s.ran("output.eDP-1.mode.1"))
        self.assertIn("144 Hz", self.ok("state")["notes"][0]["text"])
        self.s.log.clear()
        Core(self.s).begin()
        self.assertFalse(self.s.ran("output.eDP-1.mode"))

    def test_first_login_stops_what_bazzite_starts_by_itself(self):
        steam = write(self.s.home / ".config/autostart/steam.desktop", b"x")
        other = write(self.s.home / ".config/autostart/discord.desktop", b"x")
        self.c.begin()
        self.assertEqual((steam.exists(), other.exists()), (False, True))
        write(steam, b"x")                                     # switched on again by the player: stays
        Core(self.s).begin()
        self.assertTrue(steam.exists())

    def test_updates_storage_power(self):
        self.assertEqual(self.ok("update.status"), {"version": "45.1", "waiting": True, "undo": True})
        self.assertEqual(self.ok("storage"), {"size": 512000000000, "free": 214000000000})
        self.ok("update.now")
        self.assertTrue(self.last_job()["restart"])
        self.ok("power", what="sleep")
        self.bad("power", what="explode")
        self.bad("settings.page", page="kcm_nope")

    def test_quiet_notifications(self):
        self.ok("pref", name="dnd", value=True)
        self.events.clear()
        self.c.notify("Chat", "Hi", "there")
        self.assertEqual((self.events, len(self.ok("state")["notes"])), ([], 1))


class Controllers(unittest.TestCase):
    def test_recognised(self):
        bits = 1 << pad.GAMEPAD | 1 << 315
        words = []
        while bits:
            words.insert(0, f"{bits & (1 << 64) - 1:x}")
            bits >>= 64
        self.assertTrue(pad.is_gamepad(" ".join(words)))
        self.assertFalse(pad.is_gamepad("7f 0 0"))

    def test_top_button_is_find_on_every_brand(self):
        self.assertEqual(pad.Decoder(vendor="045e").feed(1, 308, 1, 0), ["find"])        # Xbox Y
        self.assertEqual(pad.Decoder(vendor="045e").feed(1, 307, 1, 0), ["options"])     # Xbox X
        self.assertEqual(pad.Decoder(vendor="054c").feed(1, 307, 1, 0), ["find"])        # PlayStation triangle

    def test_games_only_leave_the_guide_button_to_lobby(self):
        bits = int.from_bytes(pad.wanted(pad.KEY, True), "little")
        self.assertEqual((bits, any(pad.wanted(pad.ABS, True)), len(pad.wanted(pad.KEY, False))), (1 << 316, False, 96))

    def test_buttons_sticks_and_repeat(self):
        d = pad.Decoder({0: (0, 255)})
        self.assertEqual(d.feed(1, 304, 1, 0), ["ok"])
        self.assertEqual(d.feed(1, 304, 1, 0), [])
        self.assertEqual(d.feed(3, 0, 128, 0), [])             # stick in the middle
        self.assertEqual(d.feed(3, 0, 255, 0), ["right"])
        self.assertEqual((d.repeat(0.2), d.repeat(0.5), d.repeat(0.55), d.repeat(0.7)), ([], ["right"], [], ["right"]))
        self.assertEqual(d.feed(3, 0, 0, 1), ["left"])
        self.assertEqual(d.feed(3, 17, -1, 1), ["up"])


if __name__ == "__main__":
    unittest.main()
