"""Explicit one-time setup for desktop input or voice authoring. Never run at show time."""
import argparse
import hashlib
from pathlib import Path
import shutil
import tarfile
import tempfile
from urllib.request import urlopen
import zipfile

DEST = Path(__file__).resolve().parents[1] / ".local" / "models"
ASR = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
SENSE = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09"
LLAMA = "llama-b13435-bin-win-cpu-x64"
QWEN = "Qwen3.5-2B-Q4_K_M.gguf"
SPEAK = {
    SENSE + ".tar.bz2": (ASR + SENSE + ".tar.bz2",
        "7305f7905bfcf77fa0b39388a313f3da35c68d971661a65475b56fb2162c8e63"),
    "silero_vad.onnx": (ASR + "silero_vad.onnx",
        "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),
    "sherpa-onnx-zipvoice-distill-int8-zh-en-emilia.tar.bz2": (
        "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/sherpa-onnx-zipvoice-distill-int8-zh-en-emilia.tar.bz2",
        "77219c8b40f4ee8d73a7f902305ff6c1128ef9b54461c41b4ca6ed890b6c2803"),
    "vocos_24khz.onnx": (
        "https://github.com/k2-fsa/sherpa-onnx/releases/download/vocoder-models/vocos_24khz.onnx",
        "bcb3b970e384161c4d634f0bb9e999ff1c471b34c9bc0b1049a5014065ed3cc0"),
    LLAMA + ".zip": ("https://github.com/ggml-org/llama.cpp/releases/download/b13435/" + LLAMA + ".zip",
        "370cb8d2d0c1735a5fb83eec6d4a6916f39566b9fbb864baee9f0d409b47189c"),
    QWEN: ("https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/f6d5376be1edb4d416d56da11e5397a961aca8ae/" + QWEN,
        "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"),
}
VULKAN = "llama-b13435-bin-win-vulkan-x64"
LARGE = "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
ACCELERATED = {
    VULKAN + ".zip": ("https://github.com/ggml-org/llama.cpp/releases/download/b13435/" + VULKAN + ".zip",
        "3944d9c22ea564b768eff65086dd701686912b9d4c4f88306dff6fe9c35fffc4"),
    LARGE: ("https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/" + LARGE,
        "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597"),
}
FILES = {
    "yunet.onnx": ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    "hand_landmarker.task": (
        "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
        "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"),
    "vosk-model-small-cn-0.22.zip": (
        "https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip",
        "3af8b0e7e0f835ae9d414ce5df580237a3cfb08d586c9fbbb0f7ff29ad5b14ba"),
    "sherpa-onnx-vits-zh-ll.tar.bz2": (
        "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/sherpa-onnx-vits-zh-ll.tar.bz2",
        "f7393d1bbc59709d5f52ea76cd5bceeec62f6a29f9c1f79ff64b4c15ec841f3a"),
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def install(name, source, expected):
    path = DEST / name
    if not path.exists() or sha(path) != expected:
        print("Downloading", name, flush=True)
        with tempfile.TemporaryDirectory(dir=DEST) as scratch:
            target = Path(scratch)/name
            with urlopen(source, timeout=180) as http, target.open("wb") as out:
                shutil.copyfileobj(http, out)
            if sha(target) != expected:
                raise ValueError("Checksum mismatch for " + name)
            target.replace(path)
    if name.endswith(".zip"):
        with zipfile.ZipFile(path) as archive:
            target = DEST / path.stem if path.stem in (LLAMA, VULKAN) else DEST
            if any(not (target/p).resolve().is_relative_to(DEST/path.stem) for p in archive.namelist()):
                raise ValueError("Unexpected ZIP path")
            archive.extractall(target)
    if name.endswith(".tar.bz2"):
        with tarfile.open(path) as archive:
            archive.extractall(DEST, filter="data")
    print("Verified", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dialogue", action="store_true", help="Install offline voice, speech and Qwen models")
    parser.add_argument("--board-only", action="store_true", help="Only install the offline dialogue stack")
    parser.add_argument("--voices", action="store_true", help="Also install the authoring model")
    parser.add_argument("--accelerate", action="store_true", help="Optional Windows NVIDIA acceleration and 4B dialogue model")
    opts = parser.parse_args()
    DEST.mkdir(exist_ok=True, parents=True)
    if opts.dialogue or opts.board_only:
        for name, details in SPEAK.items():
            install(name, *details)
    if opts.accelerate:
        for name, details in ACCELERATED.items():
            install(name, *details)
    if opts.board_only:
        raise SystemExit(0)
    for name, details in FILES.items():
        if not name.startswith(("sherpa-onnx-vits-", "vosk-model-")) or opts.voices:
            install(name, *details)
