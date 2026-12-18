"""Optional VITS scratch auditions. Never overwrite the installed NextRouter cast."""
import argparse
from pathlib import Path
import sys
import wave

import numpy as np
import sherpa_onnx as sherpa

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from knock.story import STUDIO_LINES

MODEL = ROOT / ".local/models/sherpa-onnx-vits-zh-ll"
PROFILES = {"brewer": (3, .92, 1.045), "gull": (2, .97, 1.12),
            "taoist": (1, .94, .935), "wind": (0, .95, 1.025)}


def engine(*, deterministic=False):
    vits = sherpa.OfflineTtsVitsModelConfig(
        model=str(MODEL / "model.onnx"), tokens=str(MODEL / "tokens.txt"),
        lexicon=str(MODEL / "lexicon.txt"), noise_scale=0. if deterministic else .41,
        noise_scale_w=0. if deterministic else .44)
    model = sherpa.OfflineTtsModelConfig(vits=vits, num_threads=3, provider="cpu")
    return sherpa.OfflineTts(sherpa.OfflineTtsConfig(model=model, silence_scale=.64))


def synth(tts, line, profile):
    sid, speed, pitch = profile
    clip = tts.generate(text=line, sid=sid, speed=speed)
    samples = np.asarray(clip.samples, dtype=np.float32)
    rate = int(clip.sample_rate * pitch)
    if len(samples) < rate // 4 or not np.isfinite(samples).all():
        raise RuntimeError("Invalid speech output")
    # Keep the quiet onset of consonants and a short tail. Normalize per line.
    start, end = np.flatnonzero(abs(samples) > .009)[[0, -1]]
    samples = samples[max(0, start-rate//18):end+rate//10]
    scale = min(.9/abs(samples).max(), .142/np.sqrt(np.mean(samples**2)))
    return samples * scale, rate


def save(path, samples, rate):
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(np.round(samples * 32767).astype("<i2").tobytes())


def pitch_estimate(samples, rate):
    pitches = []
    for start in range(0, len(samples)-rate//20, rate//40):
        data = samples[start:start+rate//20]
        if np.sqrt(np.mean(data**2)) < .06:
            continue
        ac = np.correlate(data, data, "full")[len(data)-1:]
        lag = np.argmax(ac[rate//360:rate//78])+rate//360
        if ac[lag] > .34*ac[0]:
            pitches.append(rate/lag)
    return round(np.median(pitches)) if pitches else 0


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--audition", type=int)
    cli.add_argument("--key")
    args = cli.parse_args()
    tts = engine()
    (ROOT/".local/vits-lines").mkdir(exist_ok=True,parents=True)
    print(tts.num_speakers, tts.sample_rate)
    if args.audition:
        folder = ROOT / ".local/audition"
        folder.mkdir(exist_ok=True)
        for sid in range(args.audition):
            x, rate = synth(tts, "我在青岛等你多时了。", (sid, 1., 1.))
            save(folder / f"{sid}.wav", x, rate)
            print(sid, pitch_estimate(x, rate), "%.2fs" % (len(x)/rate))
    else:
        for key, lines in STUDIO_LINES.items():
            if args.key and args.key != key:
                continue
            for field, line in lines.items():
                x, rate = synth(tts, line, PROFILES[key])
                print(key, field, "%.2fs" % (len(x)/rate))
                save(ROOT / ".local/vits-lines" / f"{key}-{field}.wav", x, rate)
