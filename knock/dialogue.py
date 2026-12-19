"""Voice activity, free Mandarin recognition and one conversational turn on this PC."""
from collections import deque
import re
import secrets
import threading
import time
import unicodedata

from .local_chat import LocalChat, MODELS, REPLY_TIMEOUT, spoken_line
from .encounter import decide, knowledge, line
from .script import SCRIPTS

ASR = MODELS / "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09"
SILERO = MODELS / "silero_vad.onnx"
RATE = 16000
# Window starts when audio packets arrive. A late starter can finish a sentence.
WAIT = 18
MAX_TURN = 20
STOP = {"跳过", "不说了", "下一步", "下一个", "不想说", "先不说", "略过", "不用了", "不想回答", "我不想回答", "我不想说", "我不说了", "跳过这题", "下一题", "下一个问题", "换一题"}


def opt_out(text):
    """A participant's request to stay off camera overrides every other answer."""
    if re.search(r"(?:不要|不用|不想|不许|禁止|别|不)(?:再|打开|开|用|开启|开着)?(?:镜头|摄像头|摄像机|相机|录像|摄像)|"
                 r"(?:关掉|关闭|关上|关了|停用|关)(?:掉|闭|上|了|一下|下)?(?:这个|你的|那个)?(?:摄像头|镜头|摄像机|相机)|"
                 r"(?:摄像头|镜头|摄像机|相机)(?:给我|请|先)?(?:关了|关闭|关掉|停用)", text):
        return "no_camera"
    if re.search(r"(?:不想|不愿意|不需要|不打算|不要|不希望|不喜欢|不能|不方便|不|别|不用|跳过|取消|拒绝)"
                 r"(?:再|一起|给我|跟你|跟我|和我|和你|让我们|给我们|让我)?(?:拍|照相|合照|合影|入镜|上镜|出镜)|"
                 r"(?:合影|合照|拍照|拍照片)(?:就)?(?:算了|不要|不必|不用|跳过|取消|不拍)|"
                 r"不(?:想|要|愿意)?被拍|(?:不|别)(?:想|要)?(?:照相|照片|照)(?!顾)", text):
        return "no_photo"
    return ""


def clean(text):
    text = unicodedata.normalize("NFKC", text).replace("〇", "零")
    text = re.sub("<\\|[^>]+\\|>", "", text)
    text = re.sub(r"(?<=\d)[.．](?=\d)", "点", text)
    text = re.sub(r"[^\u3400-\u9fffA-Za-z0-9]", "", text)
    # Keep only the control request even if the same sentence contains private data.
    if intent := opt_out(text):
        return "关闭摄像头" if intent=="no_camera" else "不拍照"
    if not text or re.fullmatch(r"[啊哦嗯呀喂呵哈哎唉额呃]+", text):
        return ""
    # Avoid echoing long numbers, addresses or handles to the room.
    if re.search(r"[0-9零一二三四五六七八九幺]{5}|身份证|手机号|加我微信|银行卡|密码|家庭住址", text):
        return ""
    return text[:70]


def in_context(key, text):
    """Correct homophones only in the relevant scene or clear travel context."""
    if key=="brewer":
        text = re.sub(r"([想要来]|这杯|一杯|我们|我)(?:尽|进|净)(?=给|那[个位]|这[个位]|我[的们]|自己|大家|朋友|队友)", r"\1敬", text)
        text = text.replace("貌雨","冒雨").replace("帽雨","冒雨")
    if key in ("wind","gull") or re.search("青岛|打卡|我想去|游览|去看看|海边",text):
        for pattern, name in (
            (r"战桥|站桥|栈乔", "栈桥"), (r"小屿山|小渔山", "小鱼山"),
            (r"54广场|五市广场|五四广厂", "五四广场"),
            (r"奥翻中心|澳帆中心|澳翻中心", "奥帆中心"),
            (r"回兰阁|回澜格", "回澜阁"), (r"老山|劳山|牢山|捞山", "崂山"),
            (r"八大官|八大观", "八大关"),
        ):
            text = re.sub(pattern,name,text)
    return text


def acknowledgement(key, text):
    if re.search("难过|伤心|失落|不开心|烦|哭|累|害怕|想家|遗憾|失望", text):
        tag = "sad.0"
    elif re.search("吗|为何|为什么|什么|怎么|哪里|哪儿|多少|谁|能否|能不能|可不可以", text):
        tag = "question.0"
    elif re.search("开心|快乐|太好|高兴|喜欢|兴奋|好棒|哈哈", text):
        tag = secrets.choice(("happy.0", "happy.1"))
    elif re.search("听不懂|没听清|不知道|不明白|不懂|随便|乱说", text) or not re.search("[一-龥]", text):
        tag = "unclear.0"
    else:
        tag = "other.0"
    return line(key, "ack." + tag)


def local_reply(chat, key, heard, question, stop):
    """Release a cancelled visitor immediately, even during local inference."""
    finished = threading.Event()
    answer = ""

    def request():
        nonlocal answer
        try:
            answer = spoken_line(chat.answer(key, heard, question))
        except Exception:
            pass
        finally:
            finished.set()

    deadline = time.monotonic() + REPLY_TIMEOUT
    threading.Thread(target=request, daemon=True).start()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or (stop and stop.is_set()):
            return ""
        if finished.wait(min(.05, remaining)):
            return answer if time.monotonic() <= deadline else ""


def answer_round(key, index, texts, *, demo=False, chat=None, stop=None, topic=None):
    """The sensor and rehearsal paths share all classification and knowledge rules."""
    if stop and stop.is_set():
        return {"event": "cancelled"}
    selected_topic = topic
    item = topic or SCRIPTS[key]["rounds"][index]
    heard = [in_context(key, value) for t in texts if (value := clean(t))]
    controls = {opt_out(t) for t in heard}
    if controls & {"no_camera", "no_photo"}:
        return {"event": "declined", "noCamera": "no_camera" in controls}
    skipped = [t in STOP or bool(re.fullmatch(r"(请|我想|帮我)?(跳过|不回答)(吧|一下|这个|这题)?", t)) for t in heard]
    # One friend saying "skip" must not discard what the others said.
    heard = [t for t, s in zip(heard, skipped) if not s]
    path, name, verdict = decide(key, index, heard, topic=topic)
    if topic and not topic.get("legacy") and name:
        reply = {"id": name, "text": topic.get("replies", {}).get(name, "")}
    else:
        reply = line(key, name)
    if path == "free":
        text = item.get("demoReply") if demo else None
        if not demo and chat is not None:
            if stop:
                stop.report("thinking")
            text = local_reply(chat, key, heard, item["ask"], stop)
        if stop and stop.is_set():
            return {"event": "cancelled"}
        reply = {"id": None, "text": text} if text else acknowledgement(key, "".join(heard))
    facts, card = knowledge(key, index, name, topic=topic)
    # Keep the classification reply unchanged for routing and collection notes.
    # A visitor can answer naturally without matching a branch, though. In that
    # case the page still needs a short in-character acknowledgement before the
    # knowledge card begins.
    feedback = reply
    if heard and not feedback.get("text"):
        feedback = acknowledgement(key, "".join(heard))
    result = dict(event="answered", round=index, heard=heard, path=path, reply=reply,
                  feedback=feedback if feedback.get("text") else None,
                  verdict=verdict, facts=facts, card=card)
    if topic and not topic.get("legacy"):
        result["cardData"] = dict(topic.get("cardData", {}))
    return result


class Conversation:
    def __init__(self):
        self.recognizer = None
        self.chat = LocalChat()
        self.lock = threading.RLock()
        self.fast_lock = threading.Lock()
        self.capability = "warming"
        self.closed = False

    def listen(self, party):
        return Talk(party, self)

    def prepare(self):
        if not all(path.is_file() for path in (SILERO, ASR/"model.int8.onnx", ASR/"tokens.txt")):
            self.capability = "off"
            return
        try:
            self.ensure_recognizer()
            if self.closed:
                return
            self.chat.start()
            self.chat.watch()  # restart the local model if it ever exits
            self.capability = "local"
        except Exception as exc:
            self.capability = "off"
            print("Local speech setup:", type(exc).__name__, flush=True)

    def ensure_recognizer(self):
        with self.lock:
            if self.closed:
                raise RuntimeError
            if not self.recognizer:
                import sherpa_onnx as sherpa
                self.recognizer = sherpa.OfflineRecognizer.from_sense_voice(
                    model=str(ASR/"model.int8.onnx"), tokens=str(ASR/"tokens.txt"),
                    language="zh",use_itn=True,num_threads=4)
            return self.recognizer

    def transcribe(self, audio):
        rec = self.ensure_recognizer()
        stream = rec.create_stream()
        stream.accept_waveform(RATE, audio)
        with self.fast_lock:
            rec.decode_stream(stream)
        return clean(stream.result.text)

    def close(self):
        with self.lock:
            self.closed = True
            self.recognizer = None
        self.chat.close()


class Talk:
    """Only the current reply is in RAM. Never write WAV, transcript or embeddings."""
    def __init__(self, party, owner):
        import sherpa_onnx as s
        cfg = s.VadModelConfig()
        cfg.silero_vad = s.SileroVadModelConfig(model=str(SILERO),threshold=.50,
                min_silence_duration=.71,min_speech_duration=.24,max_speech_duration=11)
        cfg.sample_rate = RATE
        cfg.num_threads = 1
        self.vad = s.VoiceActivityDetector(cfg,buffer_size_in_seconds=15)
        self.parts = []
        self.count = 0
        self.party = min(3,max(1,party))
        self.owner = owner
        self.ended = False
        self.last = self.started = None
        self.noise = deque(maxlen=40)
        self.buffer = bytearray()
        # Silero may trigger after the first syllable, especially after a long pause.
        # Keep a short lead-in with each in-memory utterance, never across turns.
        self.history = deque(maxlen=16)
        self.lead = None
        self.partial = None
        self.next_caption = 0

    def _caption(self, speaking, caption):
        """SenseVoice is offline. Decode one snapshot at a time off the PCM reader."""
        if not caption or self.count < self.next_caption or (self.partial and self.partial.is_alive()):
            return
        if speaking:
            import numpy as np
            samples = np.asarray(self.vad.current_segment.samples, dtype=np.float32)
            if len(samples) < RATE * .42:
                return
            if self.lead is not None:
                samples = np.concatenate((self.lead, samples))
        elif self.parts and self.last >= self.next_caption - RATE * .55:
            samples = self.parts[-1]
        else:
            return
        self.next_caption = self.count + int(RATE * .55)

        def run():
            try:
                text = self.owner.transcribe(samples)
                if not self.ended:
                    caption(text)
            except Exception:
                # A provisional decode must never interrupt the final recognizer.
                return

        self.partial = threading.Thread(target=run, daemon=True)
        self.partial.start()

    def _drain(self):
        import numpy as np
        while not self.vad.empty():
            segment = self.vad.front
            samples = np.array(segment.samples,dtype=np.float32)
            lead, self.lead = self.lead, None
            self.vad.pop()
            # Suppress very distant chatter and extremely short detections.
            if len(samples)<RATE*.28:
                continue
            length = len(samples)//320*320
            rms = np.sqrt(np.mean(samples[:length].reshape(-1,320)**2,axis=1))
            ambient = np.median(self.noise) if len(self.noise)>8 else .0018
            if float(np.percentile(rms,85)) < max(.004,min(.023,float(ambient)*2.25)):
                continue
            self.parts.append(np.concatenate((lead, samples)) if lead is not None else samples)
            self.last = self.count

    def feed(self, raw, report, caption=None):
        import numpy as np
        if self.ended:
            return True
        self.buffer.extend(raw)
        while len(self.buffer)>=1024 and not self.ended:
            x = np.frombuffer(self.buffer[:1024],dtype="<i2").astype(np.float32)/32768
            del self.buffer[:1024]
            x -= x.mean()
            self.count += 512
            self.vad.accept_waveform(x)
            speaking = self.vad.is_speech_detected()
            if speaking and self.lead is None and self.history:
                # Only prepend audio before the detector's own segment start.
                past = np.concatenate(self.history)
                end = len(past) + self.vad.current_segment.start - (self.count - len(x))
                if end > 0:
                    self.lead = past[:end]
            self.history.append(x)
            if speaking and self.started is None:
                self.started = self.count
            if not speaking and self.started is None:
                self.noise.append(float(np.sqrt(np.mean(x*x))))
            self._drain()
            self._caption(speaking, caption)
            report("speaking" if speaking else "next" if self.parts else "ready")
            gap = 3.1 if len(self.parts)<self.party else 1.30
            enough = self.last is not None and not speaking and self.count-self.last >= RATE*gap
            self.ended = (enough or len(self.parts)>=8 or self.count>=MAX_TURN*RATE
                          or (self.count>=WAIT*RATE and not speaking and not self.parts))
        return self.ended

    def finish(self, stop):
        self.ended = True
        self.vad.flush()
        self._drain()
        if not self.parts or stop.is_set():
            return []
        stop.report("thinking")
        texts = []
        for samples in self.parts[:8]:
            if stop.is_set():
                return []
            text = self.owner.transcribe(samples)
            texts.append(text)
            stop.caption(text)
        if len(texts) > self.party:
            texts = texts[:self.party-1]+["".join(texts[self.party-1:])]
        return [text for text in texts if text]
