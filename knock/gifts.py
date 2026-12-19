"""Explicitly enabled USB control for the existing UNO/PCA9685 firmware.

Never retry a write: a lost acknowledgement may still mean a gift was released.
"""
import threading
import time


CHANNELS = {"gull": 0, "wind": 1, "taoist": 2, "brewer": 3}


class GiftController:
    def __init__(self, port, *, serial_factory=None, sleep=time.sleep):
        self.port = port
        self.serial = None
        self.ready = False
        self.error = None
        self.lock = threading.Lock()
        try:
            if serial_factory is None:
                import serial
                serial_factory = serial.Serial
            self.serial = serial_factory(port, 115200, timeout=.2, write_timeout=1)
            sleep(2)  # Opening an UNO serial port usually resets it.
            self.serial.reset_input_buffer()
            self.serial.write(b"help\n")
            self.serial.flush()
            self._wait("  4     only CH3 moves 90deg and returns", 3)
            self.ready = True
        except Exception as exc:
            self.error = type(exc).__name__
            self.close()

    def _wait(self, expected, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            line = self.serial.readline().decode("ascii", errors="replace").rstrip("\r\n")
            if line.startswith("ERR") or "init failed" in line:
                raise OSError("Firmware rejected command")
            if line == expected:
                return
        raise TimeoutError("No firmware acknowledgement")

    def status(self):
        return dict(enabled=True, port=self.port, ready=self.ready,
                    error=self.error, channels=CHANNELS.copy())

    def dispense(self, resident):
        channel = CHANNELS[resident]
        with self.lock:
            if not self.ready:
                return dict(state="unavailable", channel=channel)
            try:
                self.serial.reset_input_buffer()
                # A partial or failed write is ambiguous too. Never resend it.
                if self.serial.write(f"{channel + 1}\n".encode("ascii")) != 2:
                    raise OSError("Incomplete command")
                self.serial.flush()
                self._wait(f"CH{channel} returned to start", 6)
                return dict(state="completed", channel=channel)
            except Exception as exc:
                self.error = type(exc).__name__
                self.close()
                return dict(state="uncertain", channel=channel)

    def close(self):
        self.ready = False
        if self.serial is not None:
            try:
                self.serial.close()
            except Exception:
                pass


def configured_gifts(args, mode):
    if not args.servo_port:
        return None
    if mode == "demo":
        raise ValueError("Servo control requires --board or --desktop; rehearsal never dispenses")
    gifts = GiftController(args.servo_port)
    print("Gift controller:", gifts.status(), flush=True)
    return gifts
