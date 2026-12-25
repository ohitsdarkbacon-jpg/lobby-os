// Runs inside KWin. Tells Lobby which windows exist, and adds the keys that open Lobby from anywhere.
function tell() {
    const list = workspace.stackingOrder.filter((w) => (w.normalWindow || w.dialog) && !w.deleted).map((w) => ({
        id: String(w.internalId), name: w.caption, app: w.resourceClass, active: w.active,
        full: w.fullScreen, small: w.minimized, normal: w.normalWindow && !w.skipTaskbar,
    }));
    callDBus("org.lobby.Shell", "/org/lobby/Shell", "org.lobby.Shell", "Windows", JSON.stringify(list));
}
function follow(w) {
    w.fullScreenChanged.connect(tell);      // not captionChanged: some games write their fps in the title many times a second
    w.minimizedChanged.connect(tell);
}
// An app gets the whole screen, like on a console. Its extra windows, small tools, installers and games keep their own size.
const GAME = /^(steam_app|steam_proton|gamescope|wine)|\.exe$/i;
function fill(w) {
    if (!w.normalWindow || !w.maximizable || w.transient || w.fullScreen || GAME.test(w.resourceClass)) return;
    const first = !workspace.windowList().some((o) => o.normalWindow && o.resourceClass === w.resourceClass && String(o.internalId) !== String(w.internalId));
    if ((w.resourceClass === "steam" ? w.caption === "Steam" : first) && w.width * 4 > w.output.geometry.width) w.setMaximize(true, true);
}
function open(what) {
    return () => callDBus("org.lobby.Shell", "/org/lobby/Shell", "org.lobby.Shell", "Do", what, "");
}
workspace.windowList().forEach(follow);
workspace.windowAdded.connect((w) => { follow(w); tell(); fill(w); });
workspace.windowRemoved.connect(tell);
workspace.windowActivated.connect(tell);
registerShortcut("Lobby quick panel", "Lobby: quick panel", "Meta+Q", open("guide"));
registerShortcut("Lobby find", "Lobby: find anything", "Meta+S", open("find"));
registerShortcut("Lobby home", "Lobby: home", "Meta+H", open("home"));
registerShortcut("Lobby start", "Lobby: from an app to Lobby and back", "Meta", open("start"));
tell();