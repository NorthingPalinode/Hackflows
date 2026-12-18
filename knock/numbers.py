"""Read the age or height guessed in a short Mandarin utterance."""
import re
import unicodedata

_DIGITS = str.maketrans("零〇○一二两三四五六七八九幺", "00012234567891")
_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}
_NUMBER = re.compile(r"[0-9十百千万]+(?:[.点][0-9]+)?")
_MEASURE = re.compile(r"(?:多|来|余|左右|几|个)?(周岁|岁|年|公尺|米|m)", re.I)


def _value(token):
    whole, _, fraction = token.replace("点", ".").partition(".")
    total = section = 0
    digits = ""
    last_unit = 1
    for ch in whole:
        if ch.isdecimal():
            digits += ch
            continue
        last_unit = _UNITS[ch]
        if ch == "万":
            total += (section + int(digits or 0) or 1) * last_unit
            section = 0
        else:
            section += int(digits or 1) * last_unit
        digits = ""
    # 一千二、一百二 vs 一千零二、一百零二
    tail = int(digits or 0)
    if len(digits) == 1 and last_unit >= 100:
        tail *= last_unit // 10
    result = total + section + tail
    return result + float("0." + fraction) if fraction else result


def extract_number(text: str, question: str = "") -> int | float | None:
    """Prefer matching units and explicit guesses, breaking ties by the last guess."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"(想|猜|试|算|等|看)一\1|一共|一时|一下|一点儿|不一定|一开始", " ", text)
    # 八九百、一两百、一千一二百: a spoken range counts as its lower bound.
    text = re.sub(r"([一二两三四五六七八九])[二两三四五六七八九](?=[十百千万])", r"\1", text)
    text = text.translate(_DIGITS)
    text = re.sub(r"\s+|(?<=[0-9]),(?=[0-9]{3}(?![0-9]))", "", text)
    height = bool(re.search("height|高|米|巨峰", question))
    age = bool(re.search("age|岁|年|厂房", question))
    best = None
    best_score = -1
    for match in _NUMBER.finditer(text):
        token = match[0]
        before, after = text[:match.start()], text[match.end():]
        if len(token) > 16 or before.endswith(("第", "几", "星期", "周")):
            continue
        if re.match(r"(?:次|回|个|人|位|号|层|分钟|秒|天|月|公里|点钟|下|起|样|定|共|直|些|般|半|边|种|道|题|遍|座|名|台|只|路|块|等奖)", after):
            continue
        if token in ("百", "千", "万") or after.startswith("分之"):
            continue
        value = _value(token)
        measure = _MEASURE.match(after)
        score = 1
        if measure:
            unit = measure[1]
            if unit == "年" and 1800 <= value <= 2100:
                continue  # construction year, not duration
            metric = unit not in ("年", "周岁", "岁")
            if (height and not metric) or (age and metric):
                continue
            score += 5
        if re.search(r"(?:猜|估计|大概|应该|可能|答案|海拔|有多高|高|约|差不多|至少|大约)(?:有|是|在)?$", before):
            score += 3
        if re.search(r"(?:不对|说错了|改成|换成|改口)(?:应该|我猜)?(?:是|有)?$", before):
            score += 9
        if re.search(r"(?:今年|我才|我已经|我有|我)(?:才|刚|都)?$", before):
            score -= 2
        if score >= best_score and score >= 0:
            best_score, best = score, value
    return best
