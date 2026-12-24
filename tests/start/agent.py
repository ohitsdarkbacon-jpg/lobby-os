"""Inside the pretend PC: runs what the test asks for, and sends back the answer."""
import base64
import json
import pwd
import subprocess
import time

PORT = "/dev/virtio-ports/lobby.test"


def run(job):
    cmd = ["bash", "-c", job["cmd"]]
    if job.get("player"):
        who = pwd.getpwnam("gamer")
        run_dir = f"/run/user/{who.pw_uid}"
        cmd = ["runuser", "-u", "gamer", "--", "env", f"HOME={who.pw_dir}", f"XDG_RUNTIME_DIR={run_dir}",
               f"DBUS_SESSION_BUS_ADDRESS=unix:path={run_dir}/bus", "WAYLAND_DISPLAY=wayland-0", *cmd]
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=job.get("wait", 30), cwd="/")
        return p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        return 124, e.stdout or b""


def serve(port):
    rest = b""
    while True:
        piece = port.read(65536)
        if not piece:                                          # nobody is listening yet
            time.sleep(.3)
            continue
        *lines, rest = (rest + piece).split(b"\n")
        for line in lines:
            try:
                job = json.loads(line)
            except ValueError:
                continue
            try:
                code, out = run(job)
            except Exception as e:                             # the account may not exist yet
                code, out = 125, repr(e).encode()
            left = memoryview(json.dumps({"id": job["id"], "code": code, "out": base64.b64encode(out).decode()}).encode() + b"\n")
            while left:
                left = left[port.write(left) or 0:]


with open(PORT, "r+b", buffering=0) as p:
    serve(p)
