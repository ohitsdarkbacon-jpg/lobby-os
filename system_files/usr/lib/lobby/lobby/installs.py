"""Works out what a downloaded file is, and which .exe inside a folder is the actual game."""
import re
from pathlib import Path

ARCHIVES = {".zip", ".7z", ".rar", ".iso"}
LINUX_PACKAGES = {".deb", ".rpm"}
UNFINISHED = {".part", ".crdownload", ".download", ".tmp"}

SETUP_NAME = re.compile(r"(^|[^a-z])(setup|install|installer)([^a-z]|$)|setup$|installer$", re.I)
SETUP_MARKS = (b"Inno Setup", b"Nullsoft", b"NullsoftInst", b"InstallShield", b"WixBundle", b"Squirrel")
JUNK_WORDS = {"setup", "install", "installer", "win", "win32", "win64", "windows", "pc", "x64", "x86", "x86_64", "amd64",
              "64bit", "32bit", "portable", "final", "release", "build", "full", "latest", "exe"}

# Files that ship next to a game but are never the game
NOT_THE_GAME = re.compile(
    r"unins|vc_?redist|vcredist|dotnet|ndp\d|dxsetup|dxwebsetup|directx|oalinst|physx|redist|prereq|crash|"
    r"report|cefprocess|subprocess|helper|handler|easyanticheat|eac_|battleye|beservice|updater|7za?$|"
    r"dedicated|benchmark|touchup|cleanup|activation|quicksfv", re.I)
MAYBE_NOT = re.compile(r"launcher|config|settings|editor|server|tool|update|language|register", re.I)


def clean_title(filename):
    """'Setup_Sky.Runner_v1.2.0_(64bit).exe' becomes 'Sky Runner'."""
    stem = Path(filename).stem
    s = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", stem.replace("_", " "))
    s = re.sub(r"(?i)(?<![a-z0-9])v?\d+(?:\.\d+)+[a-z]?\d*(?![a-z0-9])", " ", s)
    s = re.sub(r"(?i)(?<![a-z0-9])v\d+(?![a-z0-9])", " ", s)
    words = [w for w in re.split(r"[\s.\-+]+", s) if w and w.lower() not in JUNK_WORDS]
    if not words:
        words = [w for w in re.split(r"[\s._\-+]+", stem) if w] or [stem]
    title = " ".join(words)
    return title.title() if title == title.lower() else title


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "game"


def looks_like_installer(path):
    path = Path(path)
    if path.suffix.lower() == ".msi" or SETUP_NAME.search(path.stem):
        return True
    try:
        with path.open("rb") as f:
            head = f.read(3_000_000)
    except OSError:
        return False
    return any(m in head for m in SETUP_MARKS)


def classify(path):
    """archive, installer, windows, linux, store, package or None (not something to install)."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext in ARCHIVES:
        return None if re.search(r"\.part0*([2-9]|[1-9]\d+)$", path.stem, re.I) else "archive"
    if ext in (".exe", ".msi"):
        return "installer" if looks_like_installer(path) else "windows"
    return {".appimage": "linux", ".flatpakref": "store", ".deb": "package", ".rpm": "package"}.get(ext)


def product_name(exe):
    """The ProductName text that Windows shows in a file's properties."""
    try:
        with Path(exe).open("rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 12_000_000))
            data = f.read()
    except OSError:
        return ""
    key = "ProductName".encode("utf-16-le")
    at = data.find(key)
    if at < 0:
        return ""
    raw = data[at + len(key):at + len(key) + 260]
    if len(raw) % 2:
        raw = raw[:-1]
    text = raw.decode("utf-16-le", "ignore").lstrip("\0").split("\0")[0].strip()
    return text if 1 < len(text) < 80 and text.isprintable() else ""


def score(exe, root, title, size):
    """Higher means more likely to be the file that starts the game."""
    exe, root = Path(exe), Path(root)
    name = exe.stem.lower()
    if NOT_THE_GAME.search(name) or NOT_THE_GAME.search("/".join(exe.relative_to(root).parts[:-1])):
        return -100
    points = min(size / 1_000_000, 40) / 4                       # bigger, up to a point
    points -= 3 * (len(exe.relative_to(root).parts) - 1)         # close to the top
    flat, want = re.sub(r"[^a-z0-9]", "", name), re.sub(r"[^a-z0-9]", "", title.lower())
    if want and flat:
        if flat == want:
            points += 30
        elif flat in want or want in flat:
            points += 18
        elif flat == "".join(w[0] for w in title.lower().split()):   # initials, such as 'hk'
            points += 12
    parent = re.sub(r"[^a-z0-9]", "", exe.parent.name.lower())
    if flat and flat == parent:
        points += 10
    if MAYBE_NOT.search(name):
        points -= 12
    if name.endswith("-shipping"):                               # Unreal: the small exe above it is the right one
        points -= 6
    if SETUP_NAME.search(name):
        points -= 15
    return points


def candidates(root, title):
    """Every plausible game file below root, best first, as (score, path)."""
    root, found = Path(root), []
    for exe in root.rglob("*"):
        if exe.suffix.lower() != ".exe" or not exe.is_file():
            continue
        s = score(exe, root, title, exe.stat().st_size)
        if s > -100:
            found.append((s, exe))
    return sorted(found, key=lambda x: (-x[0], str(x[1])))


def choose(found):
    """The clear winner, or None when it is too close to call and the user should pick."""
    if not found:
        return None
    if len(found) == 1 or found[0][0] - found[1][0] >= 6:
        return found[0][1]
    return None


def scan(folder, known=()):
    """Things in Downloads that could be installed, newest first."""
    out = []
    try:
        files = [f for f in Path(folder).iterdir() if f.is_file() and not f.name.startswith(".")]
    except OSError:
        return out
    for f in files:
        if f.suffix.lower() in UNFINISHED or str(f) in known or f.with_name(f.name + ".part").exists():
            continue
        ext = f.suffix.lower()
        if ext not in ARCHIVES and ext not in (".exe", ".msi", ".appimage", ".flatpakref"):
            continue
        if ext in ARCHIVES and classify(f) is None:
            continue
        st = f.stat()
        out.append({"path": str(f), "file": f.name, "name": clean_title(f.name), "size": st.st_size, "time": int(st.st_mtime)})
    return sorted(out, key=lambda x: -x["time"])
