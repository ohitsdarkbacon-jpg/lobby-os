"""A pretend game: fills the screen, draws a new frame as often as it can, and writes down its fps."""
import json
import os
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

NOTE = Path(os.environ["XDG_RUNTIME_DIR"]) / "pretend-game.json"
CSS = """window { background: linear-gradient(160deg, #0b3d2e, #1f7a4d 60%, #e0a526); }
label { color: white; font-size: 64px; font-weight: 800; }"""


class Game(Gtk.Application):
    def do_activate(self):
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.label = Gtk.Label()
        self.frames, self.total, self.since = 0, 0, time.monotonic()
        w = self.window = Gtk.ApplicationWindow(application=self, title="Pretend Game", child=self.label)
        w.fullscreen()
        w.add_tick_callback(self.frame)
        w.present()

    def frame(self, *_):
        self.frames += 1
        self.total += 1
        self.label.set_text(f"Pretend Game\nframe {self.total}")
        now = time.monotonic()
        if now - self.since >= 1:
            NOTE.write_text(json.dumps({"fps": round(self.frames / (now - self.since)), "frame": self.total, "keys": self.window.is_active()}))
            self.frames, self.since = 0, now
        return True


Game(application_id="org.lobby.PretendGame").run([])
