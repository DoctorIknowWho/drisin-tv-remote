#!/usr/bin/env python3
"""
TV Remote for Stremio - control Stremio on a laptop plugged into a TV
from your phone's browser.

Run this on the laptop, open the printed URL on your phone (same Wi-Fi),
pair the phone with the code that appears on the TV, and you get: D-pad
navigation, play/pause, fullscreen, system volume, a touchpad for the
mouse, and a text box for typing searches.

https://github.com/DoctorIknowWho/drisin-tv-remote
"""

__version__ = "1.3.0"

import argparse
import hashlib
import ipaddress
import json
import os
import platform
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    from pynput.keyboard import Controller as KeyboardController, Key
    from pynput.mouse import Controller as MouseController, Button
except ImportError:
    sys.exit("pynput is required. Install it with:  pip install pynput")

keyboard = KeyboardController()
mouse = MouseController()

HERE = Path(__file__).resolve().parent
PAGE = (HERE / "static" / "index.html").read_bytes()
POPUP_SCRIPT = HERE / "popup.py"


# --------------------------------------------------------------------------- input

def _k(name):
    """Look up a pynput special key, tolerating platforms that lack it."""
    return getattr(Key, name, None)


# The only named keys the API will press. Deliberately no modifier keys
# (Ctrl/Alt/Win/Cmd), so the API can't send shortcuts like Win+R.
KEYS = {
    "up": _k("up"), "down": _k("down"), "left": _k("left"), "right": _k("right"),
    "enter": _k("enter"), "esc": _k("esc"), "space": _k("space"),
    "backspace": _k("backspace"), "tab": _k("tab"),
    "page_up": _k("page_up"), "page_down": _k("page_down"),
    "vol_up": _k("media_volume_up"), "vol_down": _k("media_volume_down"),
    "mute": _k("media_volume_mute"), "play_pause": _k("media_play_pause"),
    "next": _k("media_next"), "prev": _k("media_previous"),
}


# Fixed shortcuts that need a modifier. The API still can't send modifiers on
# its own; these exact combos are the only exceptions.
COMBOS = {
    "next_episode": ("shift", "n"),  # Stremio: play the next episode
}


def clamp(v, lo, hi):
    return max(lo, min(hi, int(v)))


def press(name):
    if name in COMBOS:
        mod, key = _k(COMBOS[name][0]), COMBOS[name][1]
        keyboard.press(mod)
        try:
            keyboard.press(key)
            keyboard.release(key)
        finally:
            keyboard.release(mod)
        return
    if len(name) == 1 and name.isprintable():
        key = name
    else:
        key = KEYS.get(name)
    if key is None:
        raise ValueError(f"unknown or unsupported key: {name!r}")
    keyboard.press(key)
    keyboard.release(key)


# ------------------------------------------------------------------- focus
# Key presses go to whichever window is in front, so before each one we bring
# Stremio forward if it's running. If it isn't running, nothing changes.

def _focus_windows():
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetForegroundWindow.restype = wintypes.HWND

    def is_stremio(hwnd):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        proc = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not proc:
            return False
        try:
            buf, size = ctypes.create_unicode_buffer(260), wintypes.DWORD(260)
            if not kernel32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size)):
                return False
            return os.path.basename(buf.value).lower().startswith("stremio")
        finally:
            kernel32.CloseHandle(proc)

    if is_stremio(user32.GetForegroundWindow()):
        return
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) and is_stremio(hwnd):
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(visit, 0)
    if not found:
        return
    hwnd = found[0]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    if not user32.SetForegroundWindow(hwnd):
        # Windows only lets the app that last received input change focus. A
        # synthetic Alt tap counts as input, which unlocks it.
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(hwnd)


def _focus_command():
    system = platform.system()
    if system == "Darwin":
        return ["osascript", "-e",
                'if application "Stremio" is running then tell application "Stremio" to activate']
    if shutil.which("wmctrl"):
        return ["wmctrl", "-x", "-a", "stremio"]
    if shutil.which("xdotool"):
        return ["xdotool", "search", "--limit", "1", "--class", "stremio", "windowactivate"]
    return None


_focus_lock = threading.Lock()
_focus_last = 0.0


def focus_stremio():
    """Bring Stremio to the front. Never raises: focus is a convenience."""
    global _focus_last
    with _focus_lock:
        try:
            if platform.system() == "Windows":
                _focus_windows()  # cheap enough to check on every press
                return
            # Other platforms start a process, so check at most every 2 seconds.
            if time.monotonic() - _focus_last < 2:
                return
            _focus_last = time.monotonic()
            cmd = _focus_command()
            if cmd:
                subprocess.run(cmd, capture_output=True, timeout=2)
        except Exception:
            pass


# ------------------------------------------------------------------- roles

ROLES = ("user", "admin")

# Commands are grouped into capabilities. Admins have every capability;
# standard users get USER_CAPS_DEFAULT unless --user-can says otherwise.
CAPABILITIES = ("remote", "touchpad", "typing")
COMMAND_CAP = {
    "key": "remote",
    "move": "touchpad", "click": "touchpad", "scroll": "touchpad",
    "text": "typing",
}
USER_CAPS_DEFAULT = frozenset({"remote"})

# Without "typing", the "key" command only accepts named keys plus these
# characters, so a user can't spell things out one key at a time.
# Stremio: f = fullscreen, 0 = search, 1-6 = sidebar tabs (Home, Discover,
# Library, Calendar, Add-ons, Settings), c = subtitles on/off, a = audio track menu.
REMOTE_CHARS = set("f0123456ca")


def caps_for(role, user_caps):
    return set(CAPABILITIES) if role == "admin" else set(user_caps)


def authorize(cmd, caps):
    """Raise PermissionError if a device with these capabilities can't run cmd."""
    t = cmd.get("type")
    if t in ("hello", "unpair"):
        return
    cap = COMMAND_CAP.get(t)
    if cap is None:
        raise ValueError(f"unknown command type: {t!r}")
    if cap not in caps:
        raise PermissionError(f"this phone isn't allowed to use {cap}")
    if t == "key" and "typing" not in caps:
        # Only single characters are restricted here. Unknown key names fall
        # through to press(), which rejects them with a 400 as before.
        key = str(cmd.get("key", ""))
        if len(key) == 1 and key.isprintable() and key not in REMOTE_CHARS:
            raise PermissionError(f"this phone can't press {key!r}")


def handle(cmd, focus=False):
    t = cmd.get("type")
    if focus and t in ("key", "text"):
        focus_stremio()
    if t == "key":
        press(str(cmd.get("key", "")))
    elif t == "move":
        mouse.move(clamp(cmd.get("dx", 0), -500, 500), clamp(cmd.get("dy", 0), -500, 500))
    elif t == "click":
        btn = Button.right if cmd.get("button") == "right" else Button.left
        mouse.click(btn, 1)
    elif t == "scroll":
        mouse.scroll(0, clamp(cmd.get("dy", 0), -20, 20))
    elif t == "text":
        # Printable characters only: no newlines, tabs or control codes.
        text = "".join(c for c in str(cmd.get("text", ""))[:300] if c.isprintable())
        keyboard.type(text)
    elif t == "hello":
        pass  # lets the page check that it's paired
    else:
        raise ValueError(f"unknown command type: {t!r}")


# ------------------------------------------------------------------- security

def default_config_dir():
    if platform.system() == "Windows":
        return Path(os.environ.get("APPDATA", Path.home())) / "tv-remote"
    return Path.home() / ".config" / "tv-remote"


class DeviceStore:
    """Paired devices, saved to disk. Only a SHA-256 hash of each device key is stored."""

    """The file is re-read whenever it changes on disk, so --make-admin / --revoke run
    in another terminal take effect on a running remote, and aren't overwritten by it."""

    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.devices = []
        self._stamp = None
        self._refresh()

    def _file_stamp(self):
        try:
            st = os.stat(self.path)
            return (st.st_mtime_ns, st.st_size, st.st_ino)
        except FileNotFoundError:
            return None

    def _refresh(self):
        """Reload from disk if the file changed since we last read or wrote it."""
        with self.lock:
            stamp = self._file_stamp()
            if stamp == self._stamp:
                return
            try:
                devices = json.loads(self.path.read_text()) if stamp else []
            except (OSError, ValueError):
                return  # mid-write or unreadable: keep what we have and try next time
            # Devices paired before roles existed become standard users.
            for d in devices:
                d.setdefault("role", "user")
            self.devices, self._stamp = devices, stamp

    def admin(self):
        self._refresh()
        return next((d for d in self.devices if d["role"] == "admin"), None)

    @staticmethod
    def _hash(key):
        return hashlib.sha256(key.encode()).hexdigest()

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.devices, indent=2))
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, self.path)
        self._stamp = self._file_stamp()

    def add(self, name):
        """Pairing always creates a standard user. Admin is granted from the terminal."""
        key = secrets.token_urlsafe(32)  # 256 bits
        device = {"id": secrets.token_hex(3), "name": name, "role": "user",
                  "paired": time.strftime("%Y-%m-%d %H:%M"), "key_sha256": self._hash(key)}
        with self.lock:
            self._refresh()
            # Two phones both called "iPhone" would make --revoke/--make-admin by name
            # ambiguous, so later ones become "iPhone 2", "iPhone 3", ...
            taken, n = {d["name"] for d in self.devices}, 2
            while device["name"] in taken:
                device["name"] = f"{name[:36]} {n}"
                n += 1
            self.devices.append(device)
            self._save()
        return device, key

    def check(self, key):
        if not key:
            return None
        h = self._hash(key)
        self._refresh()
        for d in self.devices:
            if secrets.compare_digest(d["key_sha256"], h):
                return d
        return None

    def remove(self, id_or_name):
        with self.lock:
            self._refresh()
            keep = [d for d in self.devices if id_or_name not in (d["id"], d["name"])]
            removed = len(self.devices) - len(keep)
            self.devices = keep
            self._save()
        return removed

    def make_admin(self, id_or_name):
        """Make exactly one device the admin; any previous admin becomes a user.
        Returns the device, or raises LookupError if the match isn't unique."""
        with self.lock:
            self._refresh()
            matches = [d for d in self.devices if id_or_name in (d["id"], d["name"])]
            if len(matches) != 1:
                raise LookupError(f"{len(matches)} devices match {id_or_name!r}; use the id")
            for d in self.devices:
                d["role"] = "user"
            matches[0]["role"] = "admin"
            self._save()
            return matches[0]

    def demote_admin(self):
        with self.lock:
            self._refresh()
            for d in self.devices:
                d["role"] = "user"
            self._save()

    def public(self):
        """Device list without key hashes, for the admin panel."""
        self._refresh()
        return [{k: d[k] for k in ("id", "name", "role", "paired")} for d in self.devices]

    def clear(self):
        with self.lock:
            removed, self.devices = len(self.devices), []
            self._save()
        return removed


class Pairing:
    """One short-lived 6-digit code at a time, shown on the laptop's screen."""

    CODE_TTL = 120       # seconds a code stays valid
    MAX_TRIES = 5        # wrong guesses before the code is thrown away
    COOLDOWN = 10        # seconds between new codes

    def __init__(self, show_popup=True):
        self.show_popup = show_popup
        self.lock = threading.Lock()
        self.code = None
        self.expires = 0.0
        self.tries = 0
        self.last_start = -1e9
        self.popup = None

    def start(self):
        """Returns 'ok' or 'cooldown'."""
        with self.lock:
            now = time.monotonic()
            if self.code and now < self.expires:
                return "ok"  # a code is already on screen
            if now - self.last_start < self.COOLDOWN:
                return "cooldown"
            self.code = f"{secrets.randbelow(10**6):06d}"
            self.expires = now + self.CODE_TTL
            self.tries = 0
            self.last_start = now
            self._show()
            return "ok"

    def finish(self, code):
        with self.lock:
            if not self.code or time.monotonic() > self.expires:
                self._clear()
                return False
            if secrets.compare_digest(str(code), self.code):
                self._clear()
                return True
            self.tries += 1
            if self.tries >= self.MAX_TRIES:
                self._clear()
            return False

    def _show(self):
        print(f"  Pairing code: {self.code[:3]} {self.code[3:]}  (valid {self.CODE_TTL // 60} min)", flush=True)
        if self.show_popup:
            try:
                self.popup = subprocess.Popen(
                    [sys.executable, str(POPUP_SCRIPT), self.code, str(self.CODE_TTL)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                self.popup = None

    def _clear(self):
        self.code = None
        if self.popup and self.popup.poll() is None:
            self.popup.terminate()
        self.popup = None


class RateLimiter:
    """Blocks an IP for a while after too many failed auth attempts."""

    def __init__(self, max_failures=10, window=60):
        self.max_failures, self.window = max_failures, window
        self.failures = {}
        self.lock = threading.Lock()

    def _recent(self, ip):
        cutoff = time.monotonic() - self.window
        recent = [t for t in self.failures.get(ip, []) if t > cutoff]
        self.failures[ip] = recent
        return recent

    def blocked(self, ip):
        with self.lock:
            return len(self._recent(ip)) >= self.max_failures

    def fail(self, ip):
        with self.lock:
            self._recent(ip).append(time.monotonic())


LOCAL_SUFFIXES = (".local", ".lan", ".home", ".home.arpa", ".internal")


def host_allowed(host):
    """Defend against DNS rebinding: only answer to IPs and local hostnames."""
    host = (host or "").strip().lower()
    if host.startswith("["):  # [IPv6]:port
        host = host[1:host.find("]")]
    elif host.count(":") == 1:
        host = host.split(":")[0]
    if not host:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    return host == "localhost" or "." not in host or host.endswith(LOCAL_SUFFIXES)


def clean_name(name):
    name = "".join(c for c in str(name) if c.isprintable()).strip()[:40]
    return name or "Unnamed device"


# ------------------------------------------------------------------- web server

class Handler(BaseHTTPRequestHandler):
    # Configured in make_server()
    store = None
    pairing = None
    limiter = None
    require_auth = True
    allow_pairing = True   # the admin can change this at runtime
    user_caps = USER_CAPS_DEFAULT
    focus = False          # bring Stremio forward before key presses

    def _send(self, code, body=b"", ctype="text/plain; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body, ctype = json.dumps(body).encode(), "application/json"
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _json(self):
        length = min(int(self.headers.get("Content-Length") or 0), 4096)
        return json.loads(self.rfile.read(length) or b"{}")

    @property
    def ip(self):
        return self.client_address[0]

    def do_GET(self):
        if not host_allowed(self.headers.get("Host")):
            return self._send(421, b"unexpected Host header")
        if self.path.split("?", 1)[0] == "/":
            self._send(200, PAGE, "text/html; charset=utf-8")
        else:
            self._send(404, b"not found")

    def do_POST(self):
        if not host_allowed(self.headers.get("Host")):
            return self._send(421, b"unexpected Host header")
        # Requiring a JSON content type means a page on another site can't post here
        # without the browser first asking permission (a CORS preflight), which we never grant.
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._send(415, {"error": "expected application/json"})
        if self.limiter.blocked(self.ip):
            return self._send(429, {"error": "too many failed attempts, try again in a minute"})
        routes = {"/api": self._api, "/pair/start": self._pair_start, "/pair/finish": self._pair_finish,
                  "/admin/devices": self._admin_devices, "/admin/revoke": self._admin_revoke,
                  "/admin/pairing": self._admin_pairing}
        route = routes.get(self.path)
        if not route:
            return self._send(404, b"not found")
        try:
            route(self._json())
        except PermissionError as e:
            self._send(403, {"error": str(e)})
        except (ConnectionError, TimeoutError):
            # The phone hung up mid-request (screen locked, app switched, page reloaded).
            # There's nobody to reply to, so don't try.
            return
        except Exception as e:  # report the problem to the phone, keep running
            self._send(400, {"error": str(e)})

    def _device(self):
        """The paired device making this request, or None after sending a 401."""
        key = self.headers.get("X-Device-Key", "")
        device = self.store.check(key)
        if not device:
            if key:  # only count actual guesses, not "not paired yet"
                self.limiter.fail(self.ip)
            self._send(401, {"error": "not paired"})
        return device

    def _api(self, cmd):
        if not self.require_auth:  # --no-auth: old behaviour, everything allowed
            authorize(cmd, set(CAPABILITIES))
            if cmd.get("type") != "unpair":
                handle(cmd, self.focus)
            return self._send(200, {"ok": True})
        device = self._device()
        if not device:
            return
        caps = caps_for(device["role"], self.user_caps)
        authorize(cmd, caps)  # raises PermissionError -> 403
        t = cmd.get("type")
        if t == "unpair":
            self.store.remove(device["id"])
            print(f"  Unpaired: {device['name']}", flush=True)
            return self._send(200, {"ok": True})
        if t == "hello":  # tells the page which controls to show
            return self._send(200, {"ok": True, "name": device["name"],
                                    "role": device["role"], "caps": sorted(caps)})
        handle(cmd, self.focus)
        self._send(200, {"ok": True})

    # ---- admin-only endpoints. The page hides these for users, but the check is here.

    def _require_admin(self):
        if not self.require_auth:
            self._send(403, {"error": "admin features need pairing (not --no-auth)"})
            return None
        device = self._device()
        if device and device["role"] != "admin":
            self._send(403, {"error": "admin only"})
            return None
        return device

    def _admin_devices(self, _):
        if self._require_admin():
            self._send(200, {"devices": self.store.public(),
                             "pairing_allowed": type(self).allow_pairing})

    def _admin_revoke(self, body):
        admin = self._require_admin()
        if not admin:
            return
        target = str(body.get("id", ""))
        if target == admin["id"]:
            return self._send(400, {"error": "can't revoke the admin phone from itself; "
                                             "use --revoke on the laptop"})
        removed = self.store.remove(target) if target else 0
        self._send(200, {"removed": removed})

    def _admin_pairing(self, body):
        if self._require_admin():
            type(self).allow_pairing = bool(body.get("allow"))
            print(f"  Pairing {'unlocked' if type(self).allow_pairing else 'locked'} by admin", flush=True)
            self._send(200, {"pairing_allowed": type(self).allow_pairing})

    def _pair_start(self, _):
        if not self.require_auth:
            return self._send(400, {"error": "pairing is off (--no-auth)"})
        if not self.allow_pairing:
            return self._send(403, {"error": "pairing is locked on this laptop"})
        if self.pairing.start() == "cooldown":
            return self._send(429, {"error": "wait a few seconds and try again"})
        self._send(200, {"ok": True, "ttl": self.pairing.CODE_TTL})

    def _pair_finish(self, body):
        if not (self.require_auth and self.allow_pairing):
            return self._send(403, {"error": "pairing is not available"})
        if not self.pairing.finish(str(body.get("code", "")).replace(" ", "")):
            self.limiter.fail(self.ip)
            return self._send(403, {"error": "wrong or expired code"})
        device, key = self.store.add(clean_name(body.get("name", "")))
        print(f"  Paired: {device['name']} (id {device['id']})", flush=True)
        self._send(200, {"key": key, "name": device["name"]})

    def log_message(self, *args):  # keep the terminal quiet
        pass


def make_server(port, store, *, require_auth=True, allow_pairing=True, show_popup=True,
                bind="0.0.0.0", user_caps=USER_CAPS_DEFAULT, focus=False):
    attrs = dict(store=store, pairing=Pairing(show_popup), limiter=RateLimiter(),
                 require_auth=require_auth, allow_pairing=allow_pairing,
                 user_caps=frozenset(user_caps), focus=focus)
    handler = type("ConfiguredHandler", (Handler,), attrs)
    return QuietServer((bind, port), handler)


class QuietServer(ThreadingHTTPServer):
    """Phones drop connections all the time (screen lock, Wi-Fi blips). That's
    normal, so don't print a traceback for it. Real errors still get printed."""

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


# ------------------------------------------------------------------- launching

def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the LAN interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def stremio_command(path=None):
    """Work out how to launch Stremio so that the process lives as long as the app."""
    if path:
        return ["open", "-W", path] if path.endswith(".app") else [path]
    system = platform.system()
    if system == "Windows":
        local = os.environ.get("LOCALAPPDATA", "")
        for p in (os.path.join(local, "Programs", "Stremio", "stremio-shell-ng.exe"),       # v5
                  os.path.join(local, "Programs", "LNV", "Stremio-4", "stremio.exe"),       # v4
                  os.path.join(local, "Programs", "LNV", "Stremio", "stremio.exe")):
            if os.path.exists(p):
                return [p]
    elif system == "Darwin":
        return ["open", "-W", "-a", "Stremio"]  # -W waits until Stremio quits
    else:
        if shutil.which("stremio"):
            return ["stremio"]
        if shutil.which("flatpak"):
            return ["flatpak", "run", "com.stremio.Stremio"]
    sys.exit("Couldn't find Stremio. Pass its location: --with-stremio \"C:\\path\\to\\stremio-shell-ng.exe\"")


def manage_devices(args, store):
    """Handle --list-devices / --revoke / --revoke-all. Returns True if one ran."""
    if args.list_devices:
        if not store.devices:
            print("No paired devices.")
        for d in store.devices:
            print(f"  {d['id']}  {d['name']:<24} {d['role']:<6} paired {d['paired']}")
        return True
    if args.make_admin:
        try:
            d = store.make_admin(args.make_admin)
        except LookupError as e:
            sys.exit(str(e))
        print(f"{d['name']} (id {d['id']}) is now the admin. Any previous admin is now a user.")
        return True
    if args.demote_admin:
        store.demote_admin()
        print("No device is admin now.")
        return True
    if args.revoke:
        n = store.remove(args.revoke)
        print(f"Removed {n} device(s)." if n else f"No device with id or name {args.revoke!r}.")
        return True
    if args.revoke_all:
        print(f"Removed {store.clear()} device(s).")
        return True
    return False


def main():
    ap = argparse.ArgumentParser(description="Web remote for a laptop-as-TV setup.")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--with-stremio", nargs="?", const="", metavar="PATH",
                    help="launch Stremio too, and stop the remote when Stremio closes "
                         "(optionally give Stremio's path if it isn't found automatically)")
    ap.add_argument("--lock", action="store_true",
                    help="don't allow new devices to pair (already-paired ones still work)")
    ap.add_argument("--list-devices", action="store_true", help="show paired devices and exit")
    ap.add_argument("--revoke", metavar="ID_OR_NAME", help="unpair a device and exit")
    ap.add_argument("--revoke-all", action="store_true", help="unpair every device and exit")
    ap.add_argument("--make-admin", metavar="ID_OR_NAME",
                    help="make this paired phone the (only) admin and exit")
    ap.add_argument("--demote-admin", action="store_true", help="remove admin from every phone and exit")
    ap.add_argument("--user-can", default=",".join(sorted(USER_CAPS_DEFAULT)), metavar="CAPS",
                    help="what standard users may do, comma-separated from: "
                         + ", ".join(CAPABILITIES) + " (default: %(default)s)")
    ap.add_argument("--config-dir", type=Path, default=default_config_dir(),
                    help="where paired devices are saved (default: %(default)s)")
    ap.add_argument("--no-focus", action="store_true",
                    help="don't bring Stremio to the front before key presses")
    ap.add_argument("--no-auth", action="store_true",
                    help="INSECURE: skip pairing and let anyone on the network control this laptop")
    args = ap.parse_args()

    store = DeviceStore(args.config_dir / "devices.json")
    if manage_devices(args, store):
        return

    user_caps = {c.strip() for c in args.user_can.split(",") if c.strip()}
    if user_caps - set(CAPABILITIES):
        sys.exit(f"--user-can: unknown capability {', '.join(sorted(user_caps - set(CAPABILITIES)))}")

    server = make_server(args.port, store, require_auth=not args.no_auth,
                         allow_pairing=not args.lock, user_caps=user_caps,
                         focus=not args.no_focus)
    url = f"http://{lan_ip()}:{args.port}/"
    print("\n  TV Remote is running. Open this on your phone (same Wi-Fi):\n")
    print(f"    {url}\n")
    try:
        import qrcode  # optional: pip install qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.print_ascii(invert=True)
    except ImportError:
        pass
    if args.no_auth:
        print("  WARNING: --no-auth is on. Anyone on this network can control this laptop.\n")
    else:
        print(f"  Paired devices: {len(store.devices)}"
              + ("  (pairing locked)" if args.lock else "  - new phones pair with a code shown on this screen"))
        admin = store.admin()
        print(f"  Admin: {admin['name']} (id {admin['id']})" if admin else
              "  No admin yet. Pair your phone, then run:  python remote.py --make-admin <id>")
        try:
            import tkinter  # noqa: F401  (only checking it exists for the pairing popup)
        except ImportError:
            print("  Note: tkinter isn't available, so pairing codes will only appear in this terminal.")
        print()

    if args.with_stremio is None:
        print("  Ctrl+C to stop.\n")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        return

    cmd = stremio_command(args.with_stremio or None)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"  Starting Stremio: {' '.join(cmd)}")
    print("  The remote stops when Stremio closes.\n")
    started = time.time()
    try:
        subprocess.run(cmd)
    except KeyboardInterrupt:
        pass
    if time.time() - started < 5:
        # The launcher exited instantly (e.g. Stremio was already open and handed off).
        print("  Stremio's launcher returned immediately; keeping the remote up. Ctrl+C to stop.")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
    server.shutdown()


if __name__ == "__main__":
    main()
