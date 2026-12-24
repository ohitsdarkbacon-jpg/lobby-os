#!/bin/bash
# Runs inside the image while it is being built. Any failure stops the build, so a broken system never gets published.
set -ouex pipefail

cp -avf /ctx/system_files/. /
chmod 0755 /usr/bin/lobby-ctl /usr/libexec/lobby/session

### Software the shell needs. Steam, Proton support (umu), MangoHud and gamescope are already in Bazzite.
dnf5 install -y webkitgtk6.0 gtk4-layer-shell python3-gobject brightnessctl pulseaudio-utils icoutils

### The typeface. Without it the interface falls back to the system font.
mkdir -p /usr/share/fonts/lobby
curl -fsSL --retry 3 -o /usr/share/fonts/lobby/Archivo.ttf \
    'https://raw.githubusercontent.com/google/fonts/main/ofl/archivo/Archivo%5Bwdth%2Cwght%5D.ttf' || rm -f /usr/share/fonts/lobby/Archivo.ttf
fc-cache -f /usr/share/fonts/lobby

### More fps
# Laptops: lets the graphics card borrow power that the processor is not using
if [[ -f /usr/lib/systemd/system/nvidia-powerd.service ]]; then
    systemctl enable nvidia-powerd.service
fi
# Lobby starts Steam when a game needs it, on the fast graphics card. It should not already sit in the background.
# Bazzite's own welcome window would cover Lobby's. New accounts get both from /etc/skel.
rm -f /etc/xdg/autostart/steam.desktop /etc/skel/.config/autostart/{steam,bazzite-portal}.desktop
# Window manager: no blur, short animations, and frames shown the moment they are ready
kwriteconfig6 --file /etc/xdg/kwinrc --group Compositing --key AllowTearing true
kwriteconfig6 --file /etc/xdg/kwinrc --group Plugins --key blurEnabled false
kwriteconfig6 --file /etc/xdg/kwinrc --group Plugins --key contrastEnabled false
kwriteconfig6 --file /etc/xdg/kdeglobals --group KDE --key AnimationDurationFactor 0.5

### Double-clicking a Windows program or AppImage hands it to Lobby
python3 - <<'PY'
import configparser, pathlib
path = pathlib.Path("/etc/xdg/kde-mimeapps.list")
c = configparser.RawConfigParser(strict=False, delimiters=("=",))
c.optionxform = str
c.read(path)
if not c.has_section("Default Applications"):
    c.add_section("Default Applications")
for kind in ("application/x-ms-dos-executable", "application/vnd.microsoft.portable-executable", "application/x-msdownload",
             "application/x-msi", "application/vnd.appimage"):
    c.set("Default Applications", kind, "lobby-install.desktop")
with path.open("w") as f:
    c.write(f, space_around_delimiters=False)
PY
update-desktop-database /usr/share/applications || true

### Name
sed -i 's/^PRETTY_NAME=.*/PRETTY_NAME="Lobby OS"/' /usr/lib/os-release

### Check the work inside the finished system
bash -n /usr/bin/lobby-ctl /usr/libexec/lobby/session
[[ -f /usr/lib/systemd/user/plasma-plasmashell.service ]]    # the service Lobby takes over must still have this name
PYTHONPATH=/usr/lib/lobby python3 -m unittest discover -s /ctx/tests -v
PYTHONPATH=/usr/lib/lobby python3 - <<'PY'
# Every library the window uses must load, and have the functions it calls
import lobby.shell as s
for thing in (s.Layer.set_namespace, s.Layer.set_keyboard_mode, s.WebKit.UserContentManager.register_script_message_handler_with_reply,
              s.WebKit.ScriptMessageReply.return_value, s.WebKit.WebView.evaluate_javascript):
    assert callable(thing)
print("shell libraries: ok")
PY
for tool in umu-run steam mangohud gamescope gio systemd-run nmcli bluetoothctl wpctl pactl brightnessctl kscreen-doctor flatpak 7z wrestool icotool spectacle systemsettings; do
    command -v "$tool" >/dev/null || { echo "missing: $tool"; exit 1; }
done
find /usr/lib/lobby -name __pycache__ -type d -prune -exec rm -rf {} +
