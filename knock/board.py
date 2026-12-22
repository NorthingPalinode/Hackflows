"""One trusted USB board, no network service or credentials installed on it."""
import base64
import getpass
import os
import json
import shlex
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SENSORS = Path(__file__).with_name("sensors.py").read_text(encoding="utf-8").replace(
    "from .party import ACTION, HOLD, Booth, attendance, hands_to_faces, split_party",
    Path(__file__).with_name("party.py").read_text(encoding="utf-8"))


def stored_password():
    """Decrypt the PineaCam password saved for this Windows user, if present."""
    store = Path.home() / ".hackflows" / "cam-password.dpapi"
    if not store.is_file():
        return None
    script = (
        "$p = $env:HACKFLOWS_CAM_PASSWORD_FILE; "
        "$s = (Get-Content -LiteralPath $p -Raw).Trim() | ConvertTo-SecureString; "
        "$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s); "
        "try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) } "
        "finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }")
    try:
        done = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True, text=True, timeout=15,
            env={**os.environ, "HACKFLOWS_CAM_PASSWORD_FILE": str(store)})
    except (OSError, subprocess.SubprocessError):
        return None
    password = done.stdout.strip()
    return password or None


class Busy(Exception):
    pass


class BoardLink:
    """Keep the station usable when the USB cable is unplugged."""

    def __init__(self, host, password=None):
        self.host = host
        configured = os.environ.get("KNOCK_CAM_PASSWORD")
        if configured is not None and not configured.strip():
            configured = None
        self._password = password if password is not None else configured
        if self._password is None:
            self._password = stored_password()
        if self._password is None:
            self._password = getpass.getpass(
            f"松果 CAM root@{host} 的 SSH 密码（仅本次进程内使用）> ")
        self.device = None
        self.lock = threading.Lock()

    def reconnect(self):
        if not self.lock.acquire(blocking=False):
            raise Busy
        try:
            if self.ready:
                return True
            if self.device:
                self.device.close()
            self.device = CameraBoard(self.host, self._password)
            return self.ready
        except Exception as exc:
            print("USB connection unavailable:", type(exc).__name__, flush=True)
            return False
        finally:
            self.lock.release()

    @property
    def ready(self):
        return bool(self.device and self.device.ready)

    def sense(self, action, stop):
        return self.device.sense(action, stop)

    def close(self):
        self._password = None
        if self.device:
            self.device.close()


class CameraBoard:
    def __init__(self, host, password=None):
        import paramiko

        local = ROOT / ".local"
        local.mkdir(exist_ok=True)
        pins = local / "known_hosts"
        client = paramiko.SSHClient()
        if pins.exists():
            client.load_host_keys(str(pins))
        if not client.get_host_keys().lookup(host):
            # First connection over the board's direct USB cable only.
            class PinFirstUse(paramiko.MissingHostKeyPolicy):
                def missing_host_key(self, ssh, name, key):
                    ssh.get_host_keys().add(name, key.get_name(), key)
                    ssh.save_host_keys(str(pins))
            client.set_missing_host_key_policy(PinFirstUse())
        if password is None:
            password = getpass.getpass(f"松果 CAM root@{host} 的 SSH 密码（仅本次使用）> ")
        try:
            client.connect(host, username="root", password=password, look_for_keys=False,
                           allow_agent=False, timeout=4, auth_timeout=5, banner_timeout=5)
            client.get_transport().set_keepalive(10)
        except Exception:
            client.close()
            raise
        self.ssh = client
        self.lock = threading.Lock()

    @property
    def ready(self):
        transport = self.ssh.get_transport()
        return bool(transport and transport.is_active())

    def close(self):
        self.ssh.close()

    def sense(self, action, stop=None):
        if action not in {"listen","palm","ok","push","fist","wave","choice","peace","party","talk",
                          "booth","test-mic","test-camera"}:
            raise ValueError("Unknown action")
        if not self.lock.acquire(blocking=False):
            raise Busy
        try:
            seconds = {"listen":98,"talk":46,"party":9,"booth":63,"test-mic":8,"test-camera":8}.get(action,31)
            cmd = f"timeout -k 2 {seconds} python3 -Bu -c " + shlex.quote(SENSORS) + " " + action
            inp, out, err = self.ssh.exec_command(cmd,timeout=seconds+4)
            chan = out.channel
            try:
                chan.settimeout(.14)
                pending = bytearray()
                trouble = bytearray()
                deadline = time.monotonic() + seconds + 4
                closed = False
                result = None
                while time.monotonic()<deadline:
                    if not closed and stop is not None and (stop.is_set() or getattr(stop,"done",False)):
                        chan.shutdown_write()
                        closed = True
                        deadline = min(deadline,time.monotonic()+4)
                    while chan.recv_stderr_ready():
                        trouble.extend(chan.recv_stderr(32768))
                        if len(trouble) > 8192:
                            del trouble[:-4096]
                    try:
                        chunk = chan.recv(65536)
                    except TimeoutError:
                        if self.ready:
                            continue
                        raise
                    if not chunk:
                        break
                    pending.extend(chunk)
                    if len(pending)>1250000:
                        raise ValueError("Oversize sensor packet")
                    while b"\n" in pending:
                        line, _, pending = pending.partition(b"\n")
                        if line.startswith(b"KNOCK_EVENT "):
                            result = json.loads(line[12:])
                        elif not closed and stop is not None:
                            if line.startswith(b"KNOCK_HINT "):
                                stop.report(line[11:].decode("ascii",errors="ignore").strip())
                            elif line.startswith(b"KNOCK_PCM ") and action=="talk":
                                stop.audio(base64.b64decode(line[10:],validate=True))
                            elif line.startswith(b"KNOCK_POSE ") and action in {"booth","ok","push","palm","fist","wave"}:
                                stop.pose(json.loads(line[11:]))
                if result is not None:
                    return result
                while chan.recv_stderr_ready():
                    trouble.extend(chan.recv_stderr(32768))
                reason = [ln.strip() for ln in trouble.decode(errors="replace").splitlines() if ln.strip()]
                raise OSError("Sensor did not return an event" + (": " + reason[-1][:180] if reason else ""))
            finally:
                chan.close()
        finally:
            self.lock.release()
