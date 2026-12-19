"""One foreground viewer per exhibit. Raw frames are never queued or written to disk."""
import base64
import json
import shlex
import threading
import time
from pathlib import Path
from .board import Busy, BoardLink, SENSORS

SOURCE = SENSORS.split('if __name__ == "__main__":')[0] + "\n" + Path(
    __file__).with_name("live_worker.py").read_text("utf8")


class Preview:
    def __init__(self, device, key, on_candidate=None):
        self.key=key
        self.device=device
        self.gate=threading.Condition()
        self.touched=time.monotonic()
        self.closed=False
        self.serial=0
        self.frame=None
        self.updated=0.
        self.seq=0
        self.op="idle"
        self.stop=None
        self.result=None
        self.on_candidate=on_candidate
        self.worker=threading.Thread(target=self._run,daemon=True)

    def alive(self):
        return not self.closed and time.monotonic()-self.touched < 3.8

    def close(self):
        with self.gate:
            self.closed=True
            self.frame=None
            self.gate.notify_all()

    def view(self, serial):
        with self.gate:
            if not self.alive():
                return {"closed":True}
            self.touched=time.monotonic()
            if str(self.serial)==serial:
                self.gate.wait_for(lambda:self.closed or str(self.serial)!=serial,.18)
            if self.closed:
                return {"closed":True}
            if not self.frame or time.monotonic()-self.updated>.54:
                return {"waiting":True}
            if str(self.serial)==serial:
                return {}
            return {"serial":self.serial,"jpeg":self.frame}

    def command(self):
        with self.gate:
            return self.seq,self.op

    def accept(self, data):
        callback = None
        candidate = None
        with self.gate:
            if not self.alive() or data.get("seq")!=self.seq:
                return
            jpeg=data.get("jpeg")
            if isinstance(jpeg,str) and jpeg.startswith("/9j/") and len(jpeg)<1150000:
                self.serial+=1
                self.frame=jpeg
                self.updated=time.monotonic()
                self.gate.notify_all()
                if data.get("candidate") and self.on_candidate:
                    callback = self.on_candidate
                    candidate = (jpeg, int(data.get("count") or len(data.get("checks") or ()) or 1))
            stop=self.stop
            if not stop or stop.is_set() or self.result is not None:
                pass
            elif "pcm" in data and self.op=="talk":
                stop.audio(base64.b64decode(data["pcm"],validate=True))
            if stop and not stop.is_set() and self.result is None:
                if "marker" in data:
                    if self.op=="listen":
                        stop.report(data["marker"])
                    else:
                        stop.pose(data)
                if "result" in data:
                    self.result=data["result"]
                    self.gate.notify_all()
        if callback and candidate:
            try:
                callback(*candidate)
            except Exception as exc:
                print("Background portrait unavailable:",type(exc).__name__,flush=True)

    def sense(self, op, stop):
        with self.gate:
            if self.stop:
                raise Busy
            self.stop=stop
            self.result=None
            self.seq+=1
            self.op=op
            limit={"listen":91,"party":5,"booth":58,"talk":39}.get(op,26)
            try:
                start=time.monotonic()
                while self.alive() and not stop.is_set():
                    if self.result is not None:
                        return self.result
                    if stop.done or time.monotonic()-start>limit:
                        return {"event":"ended" if op=="talk" else "timeout"}
                    self.gate.wait(.05)
                if stop.is_set():
                    return {"event":"cancelled"}
                raise OSError("Preview lost")
            finally:
                self.seq+=1
                self.stop=self.result=None
                self.op="idle"

    def _run(self):
        try:
            if isinstance(self.device,BoardLink):
                board=self.device.device
                if not board or not board.lock.acquire(timeout=6):  # a cancelled sensor may still be closing
                    raise Busy
                try:
                    self._usb(board)
                finally:
                    board.lock.release()
            else:
                self.device.stream(self)
        except Exception as exc:
            if not self.closed:
                print("Local view stopped:",type(exc).__name__,flush=True)
        finally:
            self.close()

    def _usb(self, board, source=SOURCE):
        cmd="python3 -Bu -c "+shlex.quote(source)
        stdin,out,_errors=board.ssh.exec_command(cmd,timeout=10)
        channel=out.channel
        current=-1
        data=bytearray()
        try:
            channel.settimeout(.09)
            last=time.monotonic()
            while self.alive() and time.monotonic()-last<7:
                seq,op=self.command()
                if seq!=current:
                    channel.sendall((json.dumps([seq,op])+"\n").encode())
                    current=seq
                while channel.recv_stderr_ready():
                    channel.recv_stderr(32768)
                try:
                    chunk=channel.recv(131072)
                except TimeoutError:
                    continue
                if not chunk:
                    break
                data.extend(chunk)
                if len(data)>1400000:
                    raise ValueError("Preview packet too large")
                while b"\n" in data:
                    line,sep,data=data.partition(b"\n")
                    if line.startswith(b"STAGE "):
                        last=time.monotonic()
                        self.accept(json.loads(line[6:]))
        finally:
            try:
                channel.shutdown_write()
                end=time.monotonic()+1.8
                while not channel.exit_status_ready() and time.monotonic()<end:
                    if channel.recv_ready():
                        channel.recv(131072)
                    else:
                        time.sleep(.015)
            finally:
                channel.close()
