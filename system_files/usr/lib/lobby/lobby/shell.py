"""The window. It shows the interface as the desktop itself, or on top of a game when asked.

There is no web server: the page loads from lobby://ui and talks to Core through WebKit's message channel,
so nothing else on the computer, and no website, can reach it.
"""
import ctypes
import ctypes.util
import json
import locale
import mimetypes
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

for lib in ("libgtk4-layer-shell.so.0", "libgtk4-layer-shell.so"):    # must load before GTK does
    try:
        ctypes.CDLL(lib)
        break
    except OSError:
        pass

import gi  # noqa: E402

for part, version in (("Gdk", "4.0"), ("Gtk", "4.0"), ("Gtk4LayerShell", "1.0"), ("JavaScriptCore", "6.0"), ("WebKit", "6.0")):
    gi.require_version(part, version)
from gi.repository import Gdk, Gio, GLib, Gtk, Gtk4LayerShell as Layer, JavaScriptCore, WebKit  # noqa: E402

from .core import Core  # noqa: E402
from .pad import Pads  # noqa: E402
from .system import System  # noqa: E402

UI = Path(os.environ.get("LOBBY_UI", "/usr/share/lobby/ui"))
SHELL_XML = """<node><interface name="org.lobby.Shell">
<method name="Do"><arg type="s" direction="in"/><arg type="s" direction="in"/></method>
<method name="Windows"><arg type="s" direction="in"/></method></interface></node>"""
NOTES_XML = """<node><interface name="org.freedesktop.Notifications">
<method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/>
<arg type="s" direction="in"/><arg type="as" direction="in"/><arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/></method>
<method name="CloseNotification"><arg type="u" direction="in"/></method>
<method name="GetCapabilities"><arg type="as" direction="out"/></method>
<method name="GetServerInformation"><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/></method>
<signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal><signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal>
</interface></node>"""
WINDOW_JS = {"use": "for (const w of workspace.windowList()) if (String(w.internalId) === ID) { w.minimized = false; workspace.activeWindow = w; }",
             "close": "for (const w of workspace.windowList()) if (String(w.internalId) === ID) w.closeWindow();",
             "back": "const l = workspace.stackingOrder.filter((w) => w.normalWindow && !w.skipTaskbar && !w.minimized); if (l.length) workspace.activeWindow = l[l.length - 1];"}


class Shell(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.lobby.Shell", flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.pool = ThreadPoolExecutor(max_workers=8)
        self.front, self.code, self.window, self.known = False, 0, None, set()
        self.typing, self.top = None, None                    # the window with the keyboard, and the topmost one

    # ---- start ----
    def do_activate(self):
        if self.window:
            return self.bring(True)
        lang = (locale.getlocale()[0] or "")
        self.core = Core(System(), emit=self.emit, lang=lang)
        self.core.api.update({"shell.ready": self.on_ready, "shell.front": self.on_front,
                              "win.use": lambda id: self.kwin("use", id), "win.close": lambda id: self.kwin("close", id)})
        self.build()
        self.dbus()
        self.pads = Pads(GLib, self.on_pad)
        self.pool.submit(self.core.begin)
        self.pool.submit(lambda: self.load_script(UI.parent / "kwin.js", "lobby"))
        GLib.timeout_add_seconds(4, self.tick)

    def build(self):
        context = WebKit.WebContext.get_default()
        context.register_uri_scheme("lobby", self.serve)
        context.get_security_manager().register_uri_scheme_as_secure("lobby")
        manager = WebKit.UserContentManager()
        manager.connect("script-message-with-reply-received::lobby", self.on_message)
        manager.register_script_message_handler_with_reply("lobby", None)
        self.view = WebKit.WebView(user_content_manager=manager)
        self.view.set_background_color(Gdk.RGBA(0, 0, 0, 0))
        opts = self.view.get_settings()
        opts.set_enable_back_forward_navigation_gestures(False)
        opts.set_enable_write_console_messages_to_stdout(True)
        self.view.connect("decide-policy", self.on_navigate)
        self.view.connect("context-menu", lambda *a: True)
        self.view.connect("web-process-terminated", lambda view, why: view.reload())

        css = Gtk.CssProvider()
        css.load_from_string("window { background: transparent; border-radius: 0; }")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        w = self.window = Gtk.ApplicationWindow(application=self, title="Lobby")
        Layer.init_for_window(w)
        Layer.set_namespace(w, "desktop")                     # KWin treats a surface with this name as the desktop
        for edge in (Layer.Edge.LEFT, Layer.Edge.RIGHT, Layer.Edge.TOP, Layer.Edge.BOTTOM):
            Layer.set_anchor(w, edge, True)
        Layer.set_exclusive_zone(w, -1)
        w.set_child(self.view)
        self.place()
        self.view.load_uri("lobby://ui/index.html")
        w.present()

    def on_ready(self):
        """The page is drawn. KDE's loading screen waits for the normal desktop, would stay half a minute and eat every key."""
        self.core.sys.run("systemctl", "--user", "--no-block", "stop", "plasma-ksplash.service")

    # ---- behind the windows, or in front of them ----
    def place(self):
        Layer.set_layer(self.window, Layer.Layer.OVERLAY if self.front else Layer.Layer.BACKGROUND)
        Layer.set_keyboard_mode(self.window, Layer.KeyboardMode.NONE if self.front else Layer.KeyboardMode.ON_DEMAND)

    def bring(self, front):
        changed, self.front = front != self.front, front
        if changed:
            self.core.games.below = self.typing or self.top
            self.place()
        self.rest()
        if changed and front:
            self.view.grab_focus()
            GLib.timeout_add(50, self.take_keys, 1)
        elif changed and self.core.windows:
            self.kwin("back")                                 # the game gets the keyboard again

    def take_keys(self, turn):
        """KWin only hands over the keyboard at the moment a visible surface starts to ask for it.

        So Lobby asks once it is on the screen, and again for as long as a window still has the keyboard.
        """
        ask = turn % 2
        if self.front and (ask or (self.typing and turn < 40)):
            Layer.set_keyboard_mode(self.window, Layer.KeyboardMode.EXCLUSIVE if ask else Layer.KeyboardMode.NONE)
            GLib.timeout_add(80, self.take_keys, turn + 1)
        return False

    def rest(self):
        """A game that fills the screen gets the graphics card to itself: Lobby stops drawing completely."""
        busy = not self.front and self.core.games.fullscreen
        if self.window.get_visible() == busy:
            self.window.set_visible(not busy)
        self.pads.take(self.front or not self.core.windows)

    def on_front(self, front):
        """Lobby steps aside, except for a paused game: that is only a still picture."""
        GLib.idle_add(lambda: (front or not self.core.games.is_paused(self.top)) and self.bring(front) and False)

    # ---- the page talking to the system ----
    def on_message(self, manager, value, reply):
        ctx = value.get_context()
        try:
            msg = json.loads(value.to_string())
        except ValueError:
            return False

        def work():
            text = json.dumps(self.core.call(msg["name"], msg.get("args")))
            GLib.idle_add(lambda: reply.return_value(JavaScriptCore.Value.new_string(ctx, text)) and False)
        self.pool.submit(work)
        return True

    def emit(self, name, data):
        """Events for the page. Safe to call from any thread."""
        if name == "quit":
            self.code = data
            return GLib.idle_add(lambda: self.quit() and False)
        script = f"window.lobby && lobby.event({json.dumps(name)}, {json.dumps(data)})"
        GLib.idle_add(lambda: self.view.evaluate_javascript(script, -1, None, None, None, None) and False)

    def on_navigate(self, view, decision, kind):
        """The page may never become a website. Links open in the browser."""
        if kind == WebKit.PolicyDecisionType.RESPONSE:
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        if uri.startswith("lobby://ui/"):
            return False
        decision.ignore()
        if uri.startswith("https://"):
            self.core.sys.start("xdg-open", uri, extra=["--property=KillMode=process"])
        return True

    def serve(self, request):
        """lobby://ui/... files, game art and app icons."""
        path = GLib.uri_unescape_string(request.get_path(), None).lstrip("/") or "index.html"
        first, _, rest = path.partition("/")
        file = None
        if first == "art":
            gid, _, kind = rest.rpartition("/")
            file = self.core.games.art(gid, kind)
        elif first == "icon":
            file = self.icon(rest)
        else:
            inside = (UI / path).resolve()
            file = inside if inside.is_file() and UI.resolve() in inside.parents else None
        if not file:
            return request.finish_error(GLib.Error.new_literal(Gio.io_error_quark(), "Not found", Gio.IOErrorEnum.NOT_FOUND))
        data = Path(file).read_bytes()
        mime = mimetypes.guess_type(str(file))[0] or "application/octet-stream"
        request.finish(Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data)), len(data), mime)

    def icon(self, name):
        if name.startswith("/"):
            return name if Path(name).is_file() else None
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        found = theme.lookup_icon(name, None, 128, 1, Gtk.TextDirection.NONE, Gtk.IconLookupFlags.PRELOAD) if theme.has_icon(name) else None
        return found.get_file().get_path() if found and found.get_file() else None

    # ---- the rest of the desktop talking to Lobby ----
    def dbus(self):
        bus = self.get_dbus_connection()
        bus.register_object("/org/lobby/Shell", Gio.DBusNodeInfo.new_for_xml(SHELL_XML).interfaces[0], self.on_shell_call, None, None)
        bus.register_object("/org/freedesktop/Notifications", Gio.DBusNodeInfo.new_for_xml(NOTES_XML).interfaces[0], self.on_note_call, None, None)
        Gio.bus_own_name_on_connection(bus, "org.freedesktop.Notifications", Gio.BusNameOwnerFlags.REPLACE, None, None)

    def on_shell_call(self, bus, sender, path, iface, method, params, call):
        if method == "Windows":
            self.on_windows(json.loads(params.unpack()[0]))
        else:
            action, arg = params.unpack()
            if action in ("guide", "find", "home"):
                self.summon(action)
            elif action == "start":
                self.windows_key()
            elif action == "open":
                self.bring(True)
                self.pool.submit(lambda: self.core.call("files.open", {"path": arg}))
        call.return_value(None)

    def on_windows(self, windows):
        """KWin reports every change, with the topmost window last."""
        ids, before = {w["id"] for w in windows}, self.typing
        self.typing = next((w["id"] for w in windows if w["active"]), None)
        self.top = next((w["id"] for w in reversed(windows) if w["normal"] and not w["small"]), None)
        came = self.typing and self.typing not in (before, self.core.games.below)
        if self.front and (ids - self.known or came):          # a window that opens wins over Lobby, or dialogs would hide behind it
            self.front = False
            self.place()
            self.emit("away", None)
        self.known = ids
        self.core.on_windows([w for w in windows if w["normal"]])
        self.rest()
        if not self.front and self.core.games.is_paused(self.top):      # the app over a paused game closed
            self.bring(True)
            self.emit("summon", {"what": "home", "over": False})

    def kwin(self, action, wid=""):
        """Run a one-line script inside KWin, which is how KWin lets others switch windows."""
        folder = Path(os.environ["XDG_RUNTIME_DIR"]) / "lobby"
        folder.mkdir(exist_ok=True)
        file = folder / f"{action}.js"
        file.write_text(f"const ID = {json.dumps(wid)};\n{WINDOW_JS[action]}\n")
        self.load_script(file, f"lobby-{action}")
        if action == "use":
            self.on_front(False)

    def load_script(self, file, name):
        bus = self.get_dbus_connection()

        def call(path, iface, method, args=None):
            return bus.call_sync("org.kde.KWin", path, iface, method, args, None, Gio.DBusCallFlags.NONE, 3000, None)
        call("/Scripting", "org.kde.kwin.Scripting", "unloadScript", GLib.Variant("(s)", (name,)))
        num = call("/Scripting", "org.kde.kwin.Scripting", "loadScript", GLib.Variant("(ss)", (str(file), name))).unpack()[0]
        call(f"/Scripting/Script{num}", "org.kde.kwin.Script", "run")

    def on_note_call(self, bus, sender, path, iface, method, params, call):
        if method == "Notify":
            app, replaces, icon, title, text, actions, hints, timeout = params.unpack()
            note = self.core.notify(app, title, text, icon)
            call.return_value(GLib.Variant("(u)", (replaces or note["id"],)))
        elif method == "GetCapabilities":
            call.return_value(GLib.Variant("(as)", (["body"],)))
        elif method == "GetServerInformation":
            call.return_value(GLib.Variant("(ssss)", ("Lobby", "Lobby", "1", "1.2")))
        else:
            call.return_value(None)

    def on_pad(self, action):
        """The guide button works everywhere. The others only while Lobby is in front."""
        if action == "guide":
            self.summon("guide")
        elif self.front or not self.core.windows:
            self.emit("pad", action)

    def summon(self, action):
        """Open a part of Lobby from anywhere, with a key or the guide button."""
        over = bool(self.core.windows) and not self.front
        if over:
            self.bring(True)
        self.emit("summon", {"what": action, "over": over})

    def windows_key(self):
        """From an app to Lobby and back. During a full-screen game it does nothing, so a wrong press never throws anyone out."""
        if not self.front:
            if not self.core.games.fullscreen:
                self.summon("home")
        elif not self.core.games.is_paused(self.top):
            self.emit("away", None)
            self.bring(False)

    def tick(self):
        self.pool.submit(self.core.tick)
        return True


def main():
    shell = Shell()
    shell.run([])
    sys.stdout.flush()
    os._exit(shell.code)                     # at once, even when an install is still running in its own unit


if __name__ == "__main__":
    main()
