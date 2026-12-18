"""Voice activity, free Mandarin recognition and one conversational turn on this PC."""
from collections import deque
import re
import threading

from .local_chat import LocalChat, MODELS
from .lines import cast_reply

ASR = MODELS / "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09"
SILERO = MODELS / "silero_vad.onnx"
RATE = 16000
# Window starts when audio packets arrive. A late starter can finish a sentence.
WAIT = 22
MAX_TURN = 37
STOP = {"跳过", "不说了", "下一步", "下一个", "不想说", "先不说", "略过", "不用了", "不想回答", "我不想回答", "我不想说", "我不说了", "跳过这题"}


def opt_out(text):
    """A participant's request to stay off camera overrides every other answer."""
    if re.search(r"(?:不要|不用|不想|不许|禁止|别|不)(?:再|打开|开|用|开启|开着)?(?:镜头|摄像头|摄像机|相机|录像|摄像)|"
                 r"(?:关掉|关闭|关上|关了|停用)(?:这个|一下|你的)?(?:摄像头|镜头|摄像机|相机)|"
                 r"(?:摄像头|镜头|摄像机|相机)(?:给我|请|先)?(?:关了|关闭|关掉|停用)", text):
        return "no_camera"
    if re.search(r"(?:不想|不愿意|不需要|不打算|不要|不希望|不喜欢|不能|不方便|不|别|不用|跳过|取消|拒绝)"
                 r"(?:再|一起|给我|跟你|跟我|和我|和你|让我们|给我们|让我)?(?:拍|照相|合照|合影|入镜|上镜|出镜)|"
                 r"(?:合影|合照|拍照|拍照片)(?:就)?(?:算了|不要|不必|不用|跳过|取消|不拍)", text):
        return "no_photo"
    return ""


def clean(text):
    text = re.sub("<\\|[^>]+\\|>", "", text)
    text = re.sub(r"[^\u3400-\u9fffA-Za-z0-9]", "", text)
    # Keep only the control request even if the same sentence contains private data.
    if intent := opt_out(text):
        return "关闭摄像头" if intent=="no_camera" else "不拍照"
    if len(text) < 2 or re.fullmatch(r"[啊哦嗯呀喂呵哈哎唉额呃]+", text):
        return ""
    # Avoid echoing long numbers, addresses or handles to the room.
    if re.search(r"[0-9零一二三四五六七八九幺]{5}|身份证|手机号|加我微信|银行卡|密码|家庭住址", text):
        return ""
    return text[:70]


def in_context(resident, text):
    """Correct homophones only in the relevant scene or clear travel context."""
    if resident.key=="brewer":
        text = re.sub(r"([想要来]|这杯|一杯|我们|我)(?:尽|进|净)(?=给|那[个位]|这[个位]|我[的们]|自己|大家|朋友|队友)", r"\1敬", text)
        text = text.replace("貌雨","冒雨").replace("帽雨","冒雨")
    if resident.key in ("wind","gull") or re.search("青岛|打卡|我想去|游览|去看看|海边",text):
        for pattern, name in (
            (r"战桥|站桥|栈乔", "栈桥"), (r"小屿山|小渔山", "小鱼山"),
            (r"54广场|五市广场|五四广厂", "五四广场"),
            (r"奥翻中心|澳帆中心|澳翻中心", "奥帆中心"),
            (r"回兰阁|回澜格", "回澜阁"), (r"老山|劳山|牢山|捞山", "崂山"),
            (r"八大官|八大观", "八大关"),
        ):
            text = re.sub(pattern,name,text)
    return text


def branch(resident, utterances):
    """Ticket choice is a prewritten label only, never the visitor's words."""
    msg = "".join(utterances)
    if re.search("不想|不带|不去|不要|不喜欢|不吃|没带|不爱",msg):
        return 2
    keys = {"brewer":("自己|我本人","朋友|同学|伙伴|队友"),
            "gull":("油条|油调","面包|吐司|土司"),
            "taoist":("好运|幸运|顺利","好梦|美梦|睡个好觉"),
            "wind":("大海|海边|海上|海滩","老城|老街|老成|红瓦")}[resident.key]
    matches = [i for i,pat in enumerate(keys) if re.search(pat,msg)]
    return matches[0] if len(matches)==1 else 2


class Conversation:
    def __init__(self):
        self.recognizer = None
        self.chat = LocalChat()
        self.lock = threading.RLock()
        self.fast_lock = threading.Lock()
        self.capability = "starting"
        self.closed = False

    def listen(self, party):
        return Talk(party, self)

    def prepare(self):
        if not (SILERO.is_file() and (ASR/"model.int8.onnx").is_file()):
            self.capability = "missing"
            return
        try:
            self.ensure_recognizer()
            self.capability = "recognition"
            if self.closed:
                return
            if not self.closed:
                self.chat.start()
                self.capability = "local"
        except Exception as exc:
            if self.recognizer is None:
                self.capability = "missing"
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

    def reply(self, resident, texts, party, stop):
        # Generated text is returned once. Only approved studio audio is played. Never attach them to Visit.
        replies = [in_context(resident,s) for text in texts if (s:=clean(text))]
        if stop.is_set():
            return {"event":"cancelled"}
        controls = {opt_out(t) for t in replies}
        if "no_camera" in controls or "no_photo" in controls:
            return {"event":"declined","noCamera":"no_camera" in controls}
        if not replies or any(t in STOP or re.fullmatch(r"(请|我想|帮我)?(跳过|不回答)(吧|一下|这个|这题)?",t) for t in replies):
            return {"event":"timeout"}
        question = getattr(stop,"question",None)
        idx = 2 if question else branch(resident,replies)
        outcome = dict(event="answered",index=idx,parts=len(replies))
        stop.report("thinking")
        field = cast_reply(resident,replies)
        if field and (not question or field in ("talk_hi","talk_name","talk_cute","talk_alcohol")):
            return {**outcome,"field":field,"engine":"cast"}
        # Keep the studio performances for short answers which name a stock choice.
        if (idx<2 and len(replies)==1 and len(replies[0])<=7
                and not re.search("为什么|怎么|哪里|什么|会不会|不|没|吗|谁", replies[0])):
            return {**outcome,"field":f"reply{idx}","engine":"cast"}
        try:
            line = self.chat.answer(resident,replies,party,question) if question else self.chat.answer(resident,replies,party)
            if line and not stop.is_set():
                return {**outcome,"line":line,"engine":"local"}
        except Exception as exc:
            print("Dialogue offline fallback:",type(exc).__name__,flush=True)
        if stop.is_set():
            return {"event":"cancelled"}
        if question:
            line={"brewer":"这一声碰杯，留给今天的相遇！","taoist":"贫道听见了，让崂山的云替你记着。",
                  "gull":"收到！我把这句话捎回栈桥去。","wind":"我把你的话，收进这一阵海风里啦。"}[resident.key]
            return {**outcome,"line":line,"engine":"script"}
        return {**outcome,"field":"talk_group" if len(replies)>1 else f"reply{idx}","engine":"script"}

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
        cfg.silero_vad = s.SileroVadModelConfig(model=str(SILERO),threshold=.58,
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

    def _drain(self):
        import numpy as np
        while not self.vad.empty():
            segment = self.vad.front
            samples = np.array(segment.samples,dtype=np.float32)
            self.vad.pop()
            # Suppress very distant chatter and extremely short detections.
            if len(samples)<RATE*.28:
                continue
            length = len(samples)//320*320
            rms = np.sqrt(np.mean(samples[:length].reshape(-1,320)**2,axis=1))
            ambient = np.median(self.noise) if len(self.noise)>8 else .0018
            if float(np.percentile(rms,85)) < max(.004,min(.023,float(ambient)*2.25)):
                continue
            self.parts.append(samples)
            self.last = self.count

    def feed(self, raw, report):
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
            if speaking and self.started is None:
                self.started = self.count
            if not speaking and self.started is None:
                self.noise.append(float(np.sqrt(np.mean(x*x))))
            self._drain()
            report("speaking" if speaking else "next" if self.parts else "ready")
            gap = 3.1 if len(self.parts)<self.party else 1.30
            enough = self.last is not None and not speaking and self.count-self.last >= RATE*gap
            self.ended = (enough or len(self.parts)>=8 or self.count>=MAX_TURN*RATE
                          or (self.count>=WAIT*RATE and not speaking and not self.parts))
        return self.ended

    def finish(self, stop):
        self.vad.flush()
        self._drain()
        if not self.parts or stop.is_set():
            return []
        stop.report("thinking")
        texts = [self.owner.transcribe(x) for x in self.parts[:8] if not stop.is_set()]
        if len(texts) > self.party:
            texts = texts[:self.party-1]+["".join(texts[self.party-1:])]
        return [text for text in texts if text]
