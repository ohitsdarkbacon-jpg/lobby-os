"""The only place that touches the real machine. Tests replace it with a fake."""
import json
import os
import shutil
import signal
import subprocess
from pathlib import Path


class LobbyError(Exception):
    """A problem worth telling the user about, in plain words."""


class System:
    def __init__(self, root="/", home=None):
        self.root = Path(root)
        self.home = Path(home or os.path.expanduser("~"))

    def run(self, *cmd, timeout=15):
        """Run a command and return (exit code, output). Never raises."""
        env = {**os.environ, "LC_ALL": "C.UTF-8"}
        try:
            p = subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL, capture_output=True,
                               text=True, errors="replace", timeout=timeout, env=env)
            return p.returncode, p.stdout if p.returncode == 0 else (p.stderr or p.stdout)
        except FileNotFoundError:
            return 127, f"{cmd[0]} is not installed"
        except subprocess.TimeoutExpired:
            return 124, f"{cmd[0]} took too long"

    def out(self, *cmd, timeout=15):
        code, text = self.run(*cmd, timeout=timeout)
        return text if code == 0 else ""

    def must(self, *cmd, timeout=60, say=None):
        code, text = self.run(*cmd, timeout=timeout)
        if code:
            last = (text.strip().splitlines() or ["unknown error"])[-1]
            raise LobbyError(f"{say or 'That did not work'}: {last}")
        return text

    def start(self, *cmd, env=None, unit=None, cwd=None, wait=False, extra=()):
        """Start a program in its own systemd unit, so it outlives the shell and can be frozen."""
        full = ["systemd-run", "--user", "--collect", "--quiet", *extra]
        if unit:
            full.append(f"--unit={unit}")
        if cwd:
            full.append(f"--working-directory={cwd}")
        if wait:
            full.append("--wait")
        full += [f"--setenv={k}={v}" for k, v in (env or {}).items()]
        return self.run(*full, "--", *cmd, timeout=None if wait else 20)

    def signal(self, pids, sig):
        for pid in pids:
            try:
                os.kill(pid, getattr(signal, sig))
            except (ProcessLookupError, PermissionError):
                pass

    def which(self, name):
        return shutil.which(name)

    def path(self, *parts):
        """A path below the system root, such as path('proc')."""
        return self.root.joinpath(*parts)

    def read(self, path, default=""):
        try:
            return Path(path).read_text(errors="replace")
        except OSError:
            return default


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def save_json(path, data):
    """Write through a temporary file, so a crash never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".new")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(path)
