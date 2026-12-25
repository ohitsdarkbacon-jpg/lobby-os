# Lobby OS

A gaming operating system with one simple screen: Games, Apps, Files. Everything else is in Find (just type) or the Quick panel.

"Lobby" is a working name. The system underneath is [Bazzite](https://bazzite.gg), a Linux made for gaming that already has NVIDIA drivers, Steam and Proton. Lobby replaces its whole desktop, adds one-press installs for downloaded Windows games, and tunes it for fps.

**Status: never started on a real computer.** Since 25 December 2026 it starts on a pretend PC after every build, where a pretend game is played on it. Real games, real controllers and real fps are untested. Expect to fix things on the first try, and do not put it on your only computer without a backup.

## Put it on a computer

You need a free GitHub account, and a separate drive (an external SSD of 120 GB or more is ideal). With a separate drive, Windows stays as it is.

### 1. Let GitHub build it

1. On github.com, make a new **public** repository. Leave it empty.
2. Choose "uploading an existing file", drag in everything from this folder, and press Commit. Check that `.github` came along. The build does not start without it.
3. Open the **Actions** tab. "Build Lobby OS" starts by itself. If it turns red, open it: the last lines say what went wrong.
4. When it is green, the finished system is under **Packages** on your profile. It is public, like the repository, and GitHub does not let you make it private again. Your computer needs that to download it.
5. After every build, "Test start" starts the system on a pretend PC and uses it. The pictures are on the branch `test-pictures`.

`lobby-os-nvidia` is for NVIDIA cards from the GTX 16 and RTX series on. `lobby-os` is for AMD and Intel.

### 2. Before you install

- Copy anything you cannot lose to another drive.
- In Windows, find your **BitLocker recovery key** (account.microsoft.com/devices/recoverykey) and write it down. Changing boot settings can make Windows ask for it.
- Read Bazzite's page about [Secure Boot](https://docs.bazzite.gg/General/Installation_Guide/secure_boot/). It explains the one-time key you have to approve.

### 3. Install

**The safe way.** Install normal Bazzite from [bazzite.gg](https://bazzite.gg) (choose desktop, NVIDIA, KDE) on the separate drive. In the installer, check twice that you picked the right drive, because it gets erased. When Bazzite works, open Terminal and run this with your GitHub name in small letters:

```
sudo bootc switch ghcr.io/YOUR-GITHUB-NAME/lobby-os-nvidia:latest
```

Restart, and you are in Lobby. To go back to Bazzite, run `sudo bootc rollback` and restart.

**The direct way.** In the Actions tab, run "Make the installer". It gives you a zip with an ISO file. Write that to a USB stick with [Rufus](https://rufus.ie) or [Ventoy](https://ventoy.net) and start the computer from it.

### If Lobby does not start

After three failed starts in a row, the normal KDE desktop opens instead. From there you can fix things, or run `sudo bootc rollback`.

## Using it

| | Keyboard | Controller |
| --- | --- | --- |
| Find anything | start typing, or Windows + S | Y |
| Quick panel, also during a game | Tab, or Windows + Q | Guide button |
| Back to Lobby (pauses the game) | Windows + H | Guide, then Home |
| From an app to Lobby, and back | Windows | Guide, then Home |
| Options for a game, app or file | right click | X |

- **The Windows key does nothing during a full-screen game,** so a wrong press never throws you out.
- **Downloaded games:** save them in Downloads. Lobby shows an Install button.
- **A game does not start:** Options, then "It does not work". Each press tries another way to run it.
- **Classic desktop:** Quick panel, More, Classic desktop. The app "Back to Lobby" returns.
- **Web browser:** Firefox installs by itself the first time you are online.

## Fps

What Lobby does by itself:

- Games run on the fast graphics card, never the built-in one.
- **Max** (the default) has no fps cap, and nothing extra is loaded into the game.
- Full power switches on when a game starts and off when it ends.
- While you play, the game gets most of the processor and disk time, and Lobby stops drawing.
- The screen is set to its highest refresh rate on first login.

What only you can do:

- **Use the real numbers.** Options, then Measure fps, gives the average and the slowest moments. Compare with Windows in the same spot of the same game.
- **Laptops:** some have a setting that connects the screen straight to the NVIDIA card (MUX, "dGPU only", or "Discrete"). It is often worth more fps than anything else here.
- **Plug in the charger.** Laptops hold the graphics card back on battery.
- **Turn on DLSS or FSR** in the game. For downloaded games without it, use Options, then Fps boost.

## What it cannot do

- **Some online games.** Their anti-cheat blocks Linux on purpose, and nothing here can change that. Fortnite is one. Check yours at [areweanticheatyet.com](https://areweanticheatyet.com) before you switch.
- **Every Windows program.** Most games and many programs work. Microsoft Office, Adobe apps and programs with their own drivers often do not.
- **Beat Windows in every game.** Some games run faster, some slower.
- **Protect you from bad downloads.** A Windows game runs as you and can read your files, just like on Windows. Only install what you trust.
- **More than one screen.** Lobby shows on one. The others stay empty until you put windows there.
- **Other languages.** Lobby's own text is English for now.

## For whoever works on it

| | |
| --- | --- |
| `Containerfile`, `build_files/build.sh` | How the system is put together |
| `system_files/usr/lib/lobby/lobby/` | The system side, in Python. `core.py` lists every action |
| `system_files/usr/share/lobby/ui/` | The interface. Open `index.html` through a web server for a demo with sample data |
| `system_files/usr/libexec/lobby/session` | Starts Lobby in place of KDE's desktop |
| `tests/` | Run in every build, and in a browser through `tests/serve.ps1` |
| `tests/start/` | Starts the finished system on a pretend PC (QEMU) after every build |

The first things to check on a real computer, because no test here can: the Lobby window appears as the desktop, opens over a full-screen game, and goes away again; a real controller; freezing and resuming a real game; and installers that end in `.msi`.
