"""Open the local exhibit in its own browser profile. No media permission flags."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import webbrowser
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from knock.__main__ import APP, config, device, parser, serve
from knock.gifts import configured_gifts


def running(port, mode):
    client = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        client.request("GET", "/api/status")
        response = client.getresponse()
        data = json.loads(response.read(256 * 1024))
        return (response.status == 200 and data.get("app") == APP
                and data.get("mode") == mode)
    except (OSError, ValueError, AttributeError):
        return False
    finally:
        client.close()


def stage_url(port, mode):
    query = {}
    if mode == "demo":
        query["voice"] = "1"
    if os.environ.get("HACKFLOWS_AUTO") == "1":
        query["auto"] = "1"
    if os.environ.get("HACKFLOWS_AR") == "1":
        query["ar"] = "1"
    suffix = "?" + urlencode(query) if query else ""
    return f"http://127.0.0.1:{port}/{suffix}"


def browser_command(port, mode):
    url = stage_url(port, mode)
    for browser in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
        for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            if env not in os.environ:
                continue
            path = Path(os.environ[env]) / browser
            if path.is_file():
                return [str(path), "--user-data-dir=" + str(ROOT / ".local/kiosk" / mode),
                        "--app=" + url, "--start-fullscreen",
                        "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
                        "--autoplay-policy=no-user-gesture-required"]
    return None


def open_stage(port, mode):
    url = stage_url(port, mode)
    for _ in range(40):
        if running(port, mode):
            command = browser_command(port, mode)
            if command:
                subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                webbrowser.open(url)
            return
        time.sleep(.15)


def main():
    args = parser().parse_args()
    mode, port = config(args)
    print(f"http://127.0.0.1:{port}/")
    if running(port, mode):
        if args.servo_port:
            sys.exit("服务已在运行。请先关闭旧服务，再带 --servo-port 重启以启用机关。")
        open_stage(port, mode)
        return
    if mode == "desktop":
        print("真人模式在前台持续显示本机预览，按环节使用麦克风，语音与手势在本机处理。")
        from knock.desktop import HANDS, MODELS
        if not HANDS.is_file() or not (MODELS / "yunet.onnx").is_file():
            sys.exit("缺少离线感知模型。请先按 README 的重装说明准备好模型。")
    if mode in ("board", "desktop"):
        from knock.dialogue import ASR, SILERO
        from knock.local_chat import WEIGHTS, EXE
        if not all(p.is_file() for p in [ASR/"model.int8.onnx",ASR/"tokens.txt",SILERO,EXE,WEIGHTS]):
            print("离线对话模型不完整，当前只能使用部分互动功能。请按 README 安装本机模型。")
    sensors = device(args)
    gifts = configured_gifts(args, mode)
    print("F1 查看展台操作。关闭展台会停止采集，在终端按 Ctrl+C 结束服务。")
    threading.Thread(target=open_stage, args=(port, mode), daemon=True).start()
    serve(port, sensors, mode, gifts=gifts)


if __name__ == "__main__":
    main()
