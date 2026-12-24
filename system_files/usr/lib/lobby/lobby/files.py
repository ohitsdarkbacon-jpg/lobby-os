"""A plain file browser: look, open, copy, move, rename, delete, unpack, and use USB drives."""
import json
import shutil
from pathlib import Path

from .system import LobbyError

KINDS = {
    "picture": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".bmp", ".avif", ".heic"},
    "video": {".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v"},
    "music": {".mp3", ".flac", ".ogg", ".wav", ".m4a", ".opus"},
    "document": {".pdf", ".txt", ".md", ".doc", ".docx", ".odt", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp", ".csv"},
    "install": {".exe", ".msi", ".appimage", ".flatpakref"},
    "archive": {".zip", ".7z", ".rar", ".iso", ".tar", ".gz", ".xz", ".zst"},
}


def kind(path):
    if path.is_dir():
        return "folder"
    ext = path.suffix.lower()
    return next((k for k, v in KINDS.items() if ext in v), "file")


def free_name(target):
    """'photo.png' becomes 'photo 2.png' when there already is one."""
    target, n = Path(target), 2
    first = target
    while target.exists():
        target, n = first.with_name(f"{first.stem} {n}{first.suffix}"), n + 1
    return target


def clean_name(name):
    name = name.strip()
    if not name or name in (".", "..") or "/" in name or "\0" in name:
        raise LobbyError("That name cannot be used")
    return name


class Files:
    def __init__(self, system):
        self.sys = system

    def places(self):
        h = self.sys.home
        out = [{"name": "Home", "path": str(h)}]
        out += [{"name": n, "path": str(h / n)} for n in ("Downloads", "Documents", "Pictures", "Videos", "Music", "Desktop") if (h / n).is_dir()]
        if (h / "Games").is_dir():
            out.append({"name": "Games", "path": str(h / "Games")})
        return out + self.drives()

    def drives(self):
        """USB sticks, external drives and Windows partitions."""
        try:
            tree = json.loads(self.sys.out("lsblk", "-J", "-b", "-o", "PATH,LABEL,SIZE,FSTYPE,MOUNTPOINT,TYPE,PARTTYPENAME"))
        except ValueError:
            return []
        out, todo = [], list(tree.get("blockdevices", []))
        while todo:
            d = todo.pop(0)
            todo += d.get("children") or []
            fs, at, size = d.get("fstype"), d.get("mountpoint"), int(d.get("size") or 0)
            if fs not in ("ntfs", "exfat", "vfat", "ext4", "btrfs", "xfs", "iso9660", "udf") or size < 100_000_000:
                continue
            if "EFI" in (d.get("parttypename") or "") or (at and not at.startswith(("/run/media", "/var/mnt", "/mnt", "/media"))):
                continue
            out.append({"name": d.get("label") or f"{round(size / 1e9)} GB drive", "path": at or "", "device": d["path"], "drive": True})
        return out

    def mount(self, device):
        if device not in [d["device"] for d in self.drives()]:
            raise LobbyError("That drive is gone")
        self.sys.must("udisksctl", "mount", "-b", device, "--no-user-interaction", say="Could not open the drive")
        return next((d for d in self.drives() if d["device"] == device), {})

    def eject(self, device):
        if device not in [d["device"] for d in self.drives()]:
            raise LobbyError("That drive is gone")
        self.sys.must("udisksctl", "unmount", "-b", device, "--no-user-interaction", say="Something is still using that drive")
        return {"say": "You can unplug it now"}

    def list(self, path=None, hidden=False):
        here = Path(path or self.sys.home)
        try:
            entries = [p for p in here.iterdir() if hidden or not p.name.startswith(".")]
        except PermissionError:
            raise LobbyError("You do not have access to that folder")
        except OSError:
            raise LobbyError("That folder is gone")
        items = []
        for p in entries:
            try:
                st = p.stat()
            except OSError:
                continue
            items.append({"name": p.name, "path": str(p), "kind": kind(p), "size": st.st_size, "time": int(st.st_mtime)})
        items.sort(key=lambda i: (i["kind"] != "folder", i["name"].lower()))
        parent = str(here.parent) if here != here.parent else None
        return {"path": str(here), "name": "Home" if here == self.sys.home else here.name or "/", "parent": parent,
                "items": items[:3000], "more": max(0, len(items) - 3000)}

    def there(self, path):
        p = Path(path)
        if not p.exists():
            raise LobbyError(f"{p.name} is gone")
        return p

    def open(self, path):
        self.sys.start("xdg-open", self.there(path), extra=["--property=KillMode=process"])
        return {"opened": True}

    def mkdir(self, path, name):
        target = free_name(Path(path) / clean_name(name))
        target.mkdir()
        return {"path": str(target)}

    def rename(self, path, name):
        p = self.there(path)
        target = p.with_name(clean_name(name))
        if target.exists():
            raise LobbyError("There already is one with that name")
        p.rename(target)
        return {"path": str(target)}

    def trash(self, path):
        p = self.there(path)
        if p in (self.sys.home, *self.sys.home.parents):
            raise LobbyError("That folder is needed by the system")
        self.sys.must("gio", "trash", p, timeout=300, say="Could not move it to the trash")
        return {"say": f"{p.name} is in the trash"}

    def transfer(self, path, to, move):
        """Copy or move. Runs as a background job because it can take a while."""
        p, folder = self.there(path), self.there(to)
        if p == folder or p in folder.parents:
            raise LobbyError("A folder cannot go inside itself")
        if move and p.parent == folder:
            return {"path": str(p)}
        target = free_name(folder / p.name)
        try:
            if move:
                shutil.move(str(p), str(target))
            elif p.is_dir():
                shutil.copytree(p, target, symlinks=True)
            else:
                shutil.copy2(p, target)
        except OSError as e:
            raise LobbyError("The drive is full" if e.errno == 28 else f"Could not finish: {e.strerror}")
        return {"path": str(target)}

    def unpack(self, path):
        p = self.there(path)
        target = free_name(p.with_name(p.name.split(".")[0]))
        target.mkdir()
        cmd = ["tar", "-xf", p, "-C", target] if ".tar" in p.name or p.suffix == ".tgz" else ["7z", "x", "-y", "-p", f"-o{target}", p]
        self.sys.must(*cmd, timeout=None, say="Could not unpack it")
        return {"path": str(target)}
