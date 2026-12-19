"""Read project secrets without exporting them to child processes."""
import os
from pathlib import Path


PROJECT_ENV = Path(__file__).resolve().parents[1] / ".env"


def project_env(name):
    try:
        for raw in PROJECT_ENV.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() != name:
                continue
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            return value
    except (OSError, UnicodeError):
        pass
    return ""


def setting(name, default=""):
    return os.environ.get(name, "").strip() or project_env(name) or default
