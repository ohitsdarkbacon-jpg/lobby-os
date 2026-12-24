"""Game controllers. While Lobby is in front it takes the controller for itself, so the game behind it does not react."""
import ctypes
import os
import struct
import time

EVENT = struct.Struct("llHHi")
GRAB = 0x40044590                                    # EVIOCGRAB
MASK = 0x40104593                                    # EVIOCSMASK
KEY, ABS, MSC = 1, 3, 4
GUIDE = 316
BUTTONS = {304: "ok", 305: "back", 307: "find", 308: "options", 310: "prev", 311: "next", 315: "menu", 316: "guide",
           544: "up", 545: "down", 546: "left", 547: "right"}
AXES = {0: ("left", "right"), 1: ("up", "down"), 16: ("left", "right"), 17: ("up", "down")}
BY_PLACE = {"054c", "057e"}                          # Sony and Nintendo number the top button 307. Everyone else numbers the left one so
GAMEPAD = 304
REPEAT = {"up", "down", "left", "right"}


def is_gamepad(key_bits):
    """key_bits is /sys/class/input/eventN/device/capabilities/key: hex words, highest first."""
    value = 0
    for word in key_bits.split():
        value = value << 64 | int(word, 16)
    return bool(value >> GAMEPAD & 1)


def wanted(etype, playing):
    """Which events the kernel should pass on, one bit each. During a game that is only the guide button, so sticks cost nothing."""
    bits = bytearray(b"\0" if playing else b"\xff") * {KEY: 96, ABS: 8, MSC: 1}[etype]
    if playing and etype == KEY:
        bits[GUIDE // 8] |= 1 << GUIDE % 8
    return bytes(bits)


def abs_code(axis):
    return 0x80184540 + axis                         # EVIOCGABS(axis), a 24-byte struct input_absinfo


class Decoder:
    """Turns raw events into Lobby's actions, with key repeat for held directions."""

    def __init__(self, ranges=None, vendor="054c"):
        self.ranges, self.held = ranges or {}, {}
        self.buttons = BUTTONS if vendor in BY_PLACE else {**BUTTONS, 307: "options", 308: "find"}

    def feed(self, etype, code, value, now=None):
        now = time.monotonic() if now is None else now
        if etype == KEY and code in self.buttons:
            return self.set(self.buttons[code], bool(value), now)
        if etype == ABS and code in AXES:
            low, high = self.ranges.get(code, (-1, 1) if code >= 16 else (-32768, 32767))
            place = (value - low) / ((high - low) or 1) * 2 - 1
            minus, plus = AXES[code]
            return self.set(minus, place < -0.6, now) + self.set(plus, place > 0.6, now)
        return []

    def set(self, action, down, now):
        if down and action not in self.held:
            self.held[action] = now + 0.38
            return [action]
        if not down:
            self.held.pop(action, None)
        return []

    def repeat(self, now=None):
        now = time.monotonic() if now is None else now
        out = []
        for a, due in self.held.items():
            if a in REPEAT and now >= due:
                self.held[a] = now + 0.12
                out.append(a)
        return out


class Pads:
    """Follows every connected controller. Needs GLib from the shell, so it is not used in tests."""

    def __init__(self, glib, on_action):
        self.glib, self.on_action, self.open, self.taken = glib, on_action, {}, False
        self.look()
        glib.timeout_add_seconds(3, self.look)

    def look(self):
        for name in os.listdir("/sys/class/input"):
            if not name.startswith("event") or name in self.open:
                continue
            try:
                with open(f"/sys/class/input/{name}/device/capabilities/key") as f:
                    if not is_gamepad(f.read()):
                        continue
                fd = os.open(f"/dev/input/{name}", os.O_RDONLY | os.O_NONBLOCK)
            except (OSError, ValueError):
                continue
            watch = self.glib.io_add_watch(fd, self.glib.PRIORITY_DEFAULT, self.glib.IOCondition.IN | self.glib.IOCondition.HUP, self.read, name)
            self.open[name] = (fd, watch, Decoder(self.ranges(fd), self.vendor(name)))
            self.grab(fd, self.taken)
        return True

    def vendor(self, name):
        try:
            with open(f"/sys/class/input/{name}/device/id/vendor") as f:
                return f.read().strip().lower()
        except OSError:
            return ""

    def ranges(self, fd):
        import fcntl
        out = {}
        for axis in AXES:
            try:
                _, low, high, *_ = struct.unpack("6i", fcntl.ioctl(fd, abs_code(axis), bytes(24)))
                if high > low:
                    out[axis] = (low, high)
            except OSError:
                pass
        return out

    def grab(self, fd, on):
        import fcntl
        try:
            for etype in (KEY, ABS, MSC):
                bits = ctypes.create_string_buffer(wanted(etype, not on), len(wanted(etype, not on)))
                fcntl.ioctl(fd, MASK, struct.pack("IIQ", etype, len(bits), ctypes.addressof(bits)))
            fcntl.ioctl(fd, GRAB, 1 if on else 0)
        except OSError:
            pass

    def take(self, on):
        """Lobby came to the front, or went away again."""
        if on != self.taken:
            self.taken = on
            for fd, _, decoder in self.open.values():
                self.grab(fd, on)
                decoder.held.clear()
            if on:
                self.glib.timeout_add(40, self.repeat)

    def read(self, fd, condition, name):
        try:
            data = os.read(fd, EVENT.size * 64)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:                                  # unplugged
            self.open.pop(name, None)
            os.close(fd)
            return False
        decoder = self.open[name][2]
        for _, _, etype, code, value in EVENT.iter_unpack(data[:len(data) // EVENT.size * EVENT.size]):
            for action in decoder.feed(etype, code, value):
                self.on_action(action)
        return True

    def repeat(self):
        for _, _, decoder in list(self.open.values()) if self.taken else []:
            for action in decoder.repeat():
                self.on_action(action)
        return self.taken
