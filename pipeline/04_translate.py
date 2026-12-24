import json
import math
import re
import sys
import time

from common import WORK

MODEL = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
import os

BACKEND = os.environ.get("TRANS_BACKEND", "mlx")
API_BASE = os.environ.get("TRANS_API_BASE", "https://api.deepseek.com/v1")
API_KEY = os.environ.get("TRANS_API_KEY", os.environ.get("DEEPSEEK_API_KEY", ""))
API_MODEL = os.environ.get("TRANS_API_MODEL", "deepseek-chat")


def _api_gen(system, user, max_tokens):
    import urllib.request

    body = json.dumps({"model": API_MODEL, "temperature": 0.3, "max_tokens": max_tokens,
                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}).encode()
    req = urllib.request.Request(API_BASE.rstrip("/") + "/chat/completions", data=body,
                                 headers={"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                d = json.loads(r.read().decode())
            return d["choices"][0]["message"]["content"].strip()
        except Exception as e:
            print(f"  [api retry {attempt}] {e!r}", flush=True)
            time.sleep(2 * (attempt + 1))
    raise SystemExit("translate api failed")

SYS = (
    "你是专业的英译中视频字幕译者。把用户给出的英文字幕翻译成自然、口语化的简体中文，适合配音朗读。"
    "准确简洁，不增删信息；人名、产品名、模型名、数字保留英文原文；用中文标点；只输出译文，不要解释。"
    "专有名词保持英文：hyperframes、Remotion、Ani Doodle、Make the Film、QNSVG、Seedance、Sora、Blender、React、"
    "Claude Opus 5.5、Claude Fable 5.2、Claude Code、GPT 6.3 Astra、C++ 3D Styles、Crimson Loom、The Moss Keeper、Midjourney、Kurzgesagt、Tiny X、The Wealthy AI。"
)
SYS_EN = "You are a professional subtitle translator. Translate the given subtitle into natural, concise English for dubbing. Output only the English translation, no quotes, no notes."
SYS_Z2E = "You are a professional subtitle translator. Translate the given Chinese subtitle into natural, concise English. Output only the English translation, no quotes, no notes."
SYS_ANY = (
    "你是专业的视频字幕译者。把用户给出的这句字幕翻译成自然、口语化的简体中文，适合配音朗读。"
    "准确简洁，不增删信息；人名、产品名、模型名、数字保留原文写法；用中文标点；只输出译文，不要解释。"
)

# ASR 明显听错的专有名词，翻译前统一修正
FIX = [
    (r"\bC-Dance\b", "Seedance"),
    (r"\banti-doodle\b", "Ani Doodle"),
    (r"\bKurzgesot\b", "Kurzgesagt"),
    (r"\bpure 3\.js\b", "pure three.js"),
    (r"\bReMotion\b", "Remotion"),
    (r"\bTinyX accounts\b", "tiny X accounts"),
    (r"\bTiny account\b", "tiny account"),
    (r"\bShaita's Lua's Crimson Loom\b", "Crimson Loom"),
    (r"\bwith every sound coded to\b", "with every sound coded too"),
    (r"\bno open waits or public tool\b", "no open weights or public tool"),
    (r"\bpreying on another render\b", "re-rolling another render"),
]
ZH_FIX = [
    ("彼得·戈塞夫", "Peter Gossef"),
    ("克雷格·费德里希", "Craig Federighi"),
    ("利昂内尔·梅西", "Lionel Messi"),
    ("达莫拉", "Reach Mora"),
    ("这家富有的AI频道", "The Wealthy AI 频道"),
    ("这位富有的AI账号", "The Wealthy AI 频道"),
    ("海报公开表示", "发帖人公开表示"),
    ("运动设计师", "动态设计师"),
    ("API令牌", "API 费用"),
    ("API 令牌", "API 费用"),
    ("超帧（hyperframes）", "hyperframes"),
    ("你中招了，这是假的", "你抓到我了，这是假的"),
    ("我亲手手写了", "我亲手写了"),
    ("我中招了，这是假的", "你抓到我了，这是假的"),
    ("克雷格·费德里奇", "Craig Federighi"),
    ("Meanwhile，", "而"),
    ("达成了莫拉，", "Reach Mora，"),
    ("这个富有的AI频道", "The Wealthy AI 频道"),
    ("这家富有的AI频道", "The Wealthy AI 频道"),
    ("现在来现实一下", "现在来说点现实的"),
    ("headline 说的", "标题说的"),
    ("告诉我吧，评论区里。", "评论区告诉我吧。"),
    ("而且这可不是只有 billions 的实验室在做这些计算", "而且这可不只是十亿美元级的实验室才拿得出这种数据"),
    ("“我懂了，是假的。", "“你抓到我了，这是假的。"),
    ("我手工写的这段C++。", "这段C++是我亲手写的。"),
    ("另一个人描绘了一位指挥家", "另一部讲述一位指挥家"),
    ("甚至配乐也是从代码中零基础合成的。", "连配乐也完全是用代码从零合成的。"),
    ("病毒式传播的纯代码动漫短片", "爆火的纯代码动漫短片"),
    ("海报明确写道", "发帖人明确写道"),
    ("还附带了情绪板和12小时的夜班。", "配了一张情绪板，熬了整整12小时。"),
    ("为什么短账号的代码视频", "为什么小号的代码视频"),
    ("会怎么 coding，", "会怎么写代码，"),
    ("这个视频仅获得了52.7万次观看，", "这个视频的观看量飙升到52.7万，"),
    ("说动画从未浪费那1200小时，", "说那1200小时从来不在动画上，"),
    ("播放量和评论数超过2000万，甚至得到了埃隆·马斯克的点赞，", "播放量超过2000万，还收到埃隆·马斯克的回复，"),
    ("而且仍需动用OpenAI自己的创意团队为其音乐库中的汽车镜头进行制作。", "而且那个音乐库里的汽车镜头还是OpenAI自己的创意团队做的。"),
    ("声音则被存储为余弦数学系数，", "声音则以余弦系数形式存储，"),
    ("这个视频配音和字幕都来自一个矢量文件。", "这个带配音和字幕的片段，来自一个矢量文件。"),
    ("QNSVG将图像、动画、文本，", "QNSVG将图像、动画、文字，"),
    ("都整合到一个普通的向量文件中。", "都整合进一个普通的矢量文件里。"),
    ("达成了Mora，", "Reach Mora，"),
    ("其中一条评论说里面说的都不通，", "最高赞评论说内容完全说不通，"),
]
SENT_END = re.compile(r"[.?!][\"')\]]*$")
CLAUSE_END = re.compile(r"[,;:—][\"')\]]*$")
CLAUSE_SPLIT = re.compile(r"(?<=[，；：、])")
MAX_DUR = 7.0
MAX_EN = 72
MAX_ZH = 26


def fix_en(t):
    for pat, rep in FIX:
        t = re.sub(pat, rep, t)
    return re.sub(r"\s+", " ", t).strip()


def gloss_zh(z):
    for a, b in ZH_FIX:
        z = z.replace(a, b)
    return z


def sentence_units(asr_segs):
    """把所有 ASR 段的词拼成一条流，再按句末标点切句，避免跨段断句。"""
    stream = []
    for s in asr_segs:
        stream.extend(s.get("words") or [])
    sents, cur = [], []
    for w in stream:
        cur.append(w)
        if SENT_END.search(w["w"].strip()):
            sents.append(cur)
            cur = []
    if cur:
        if sents and (cur[-1]["e"] - cur[0]["s"]) < 0.9 and len("".join(x["w"] for x in cur)) < 18:
            sents[-1].extend(cur)
        else:
            sents.append(cur)
    out = []
    for g in sents:
        out.append({"start": round(g[0]["s"], 3), "end": round(g[-1]["e"], 3), "en": fix_en("".join(x["w"] for x in g)), "words": g})
    return out


def polish_zh(z):
    z = z.strip().strip('"“”').strip()
    z = re.sub(r"<\|[^|]+\|>.*", "", z, flags=re.S).strip()
    z = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", z)
    z = re.sub(r"\s*,\s*", "，", z)
    z = re.sub(r"\s*\.\s*$", "。", z)
    z = re.sub(r"\s+([，。！？；：、])", r"\1", z)
    z = re.sub(r"([，。！？；：、])\s+", r"\1", z)
    z = re.sub(r"[，、；：]+$", "", z)
    return z.strip()


def zh_end(z):
    if z and z[-1] not in "。！？…”」』）":
        z += "。"
    return z


def gen(model, tok, system, user, max_tokens):
    if BACKEND == "api":
        out = _api_gen(system, user, max_tokens)
        return re.split(r"<\|im_end\|>|</s>", out)[0].strip()
    from mlx_lm import generate

    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    out = generate(model, tok, prompt=prompt, max_tokens=max_tokens, verbose=False)
    return re.split(r"<\|im_end\|>|</s>", out)[0].strip()


def merge_to_k(pieces, k):
    n = len(pieces)
    if k <= 1 or n <= k:
        return pieces
    total = sum(len(p) for p in pieces)
    out, idx, acc = [], 0, 0
    for j in range(k - 1):
        target = total * (j + 1) / k
        cur = ""
        while idx < n - (k - 1 - j) and (acc < target or not cur):
            cur += pieces[idx]
            acc += len(pieces[idx])
            idx += 1
        out.append(cur)
    out.append("".join(pieces[idx:]))
    return out


def captionize(sent, zh):
    en, words, start, end = sent["en"], sent["words"], sent["start"], sent["end"]
    dur = end - start
    zh = zh_end(zh)
    pieces = [p for p in CLAUSE_SPLIT.split(zh) if p.strip()]
    if not pieces:
        pieces = [zh]
    k_want = max(math.ceil(dur / MAX_DUR), math.ceil(len(en) / MAX_EN), math.ceil(len(zh) / MAX_ZH), 1)
    k = min(k_want, len(pieces), max(1, len(words) // 4))
    if k <= 1:
        return [{"start": start, "end": end, "en": en, "zh": zh}]
    zparts = merge_to_k(pieces, k)
    total = sum(len(p) for p in zparts)
    # 按中文累计占比决定英文切点，优先落在子句标点后的词边界
    cuts, acc = [], 0
    for j in range(k - 1):
        acc += len(zparts[j])
        frac = acc / total
        target = start + dur * frac
        best, bestscore = None, 1e9
        for idx, w in enumerate(words[:-1]):
            if idx < 3 or idx > len(words) - 4 or (cuts and idx <= cuts[-1] + 3):
                continue
            mid = (w["e"] + words[idx + 1]["s"]) / 2
            score = abs(mid - target) / dur + (words[idx + 1]["s"] - w["e"]) * 0.6
            if CLAUSE_END.search(w["w"].strip()):
                score -= 0.06
            if score < bestscore:
                best, bestscore = idx, score
        if best is not None and (not cuts or best > cuts[-1]):
            cuts.append(best)
    bounds = [-1] + cuts + [len(words) - 1]
    groups = [words[bounds[i] + 1:bounds[i + 1] + 1] for i in range(len(bounds) - 1)]
    if len(groups) != len(zparts):
        return [{"start": start, "end": end, "en": en, "zh": zh}]
    return [{"start": round(g[0]["s"], 3), "end": round(g[-1]["e"], 3), "en": fix_en("".join(x["w"] for x in g)), "zh": z.strip()} for g, z in zip(groups, zparts)]


def translate_sentence(model, tok, sent, prev_en, lang):
    en = sent["en"]
    if lang == "en":
        user = f"只翻译下面这一句，不要输出任何解释：\n{en}"
        z = polish_zh(gen(model, tok, SYS, user, min(320, int(len(en) * 2.8) + 60)))
        units = captionize(sent, gloss_zh(z))
        if len(units) > 1 and any(not u["zh"].strip() for u in units):
            units = [{"start": sent["start"], "end": sent["end"], "en": en, "zh": zh_end(gloss_zh(z))}]
        return units
    if lang in ("es", "pt"):
        en_full = polish_zh(gen(model, tok, SYS_EN, en, min(320, int(len(en) * 2.2) + 40)))
        z = polish_zh(gen(model, tok, SYS, "翻译这一句：" + en_full, min(320, int(len(en_full) * 2.8) + 60)))
        units = captionize(sent, gloss_zh(z))
        for u in units:
            u["en"] = en_full
            u["src"] = en
        return units
    if lang not in ("en", "es", "pt", "zh"):
        # 德/日/印地等其它语言：直接译中，英文行保留 ASR 原文
        z = polish_zh(gen(model, tok, SYS_ANY, "翻译这一句：\n" + en, min(320, int(len(en) * 2.8) + 60)))
        units = captionize(sent, gloss_zh(z))
        for u in units:
            u["src"] = en
        return units
    # 中文源：保留中文原句作字幕，翻成英文作第二行
    en_full = polish_zh(gen(model, tok, SYS_Z2E, en, min(320, int(len(en) * 2.2) + 40))).strip().strip('"')
    zh_orig = polish_zh(en)
    pieces = [x for x in CLAUSE_SPLIT.split(zh_end(zh_orig)) if x.strip()] or [zh_end(zh_orig)]
    dur = sent["end"] - sent["start"]
    k_want = max(math.ceil(dur / MAX_DUR), math.ceil(len(en_full) / MAX_EN), math.ceil(len(zh_orig) / MAX_ZH), 1)
    k = min(k_want, len(pieces))
    if k <= 1:
        return [{"start": sent["start"], "end": sent["end"], "en": en_full, "zh": zh_end(zh_orig), "src": en}]
    zparts = merge_to_k(pieces, k)
    ewords = en_full.split()
    out, acc = [], 0
    for j, zp in enumerate(zparts):
        a = round(sent["start"] + dur * acc / len(zh_orig), 3)
        acc += len(zp)
        b = round(sent["start"] + dur * acc / len(zh_orig), 3) if j < len(zparts) - 1 else sent["end"]
        i0 = round(len(ewords) * (acc - len(zp)) / len(zh_orig))
        i1 = round(len(ewords) * acc / len(zh_orig)) if j < len(zparts) - 1 else len(ewords)
        out.append({"start": a, "end": b, "zh": zp, "en": " ".join(ewords[i0:i1]), "src": en})
    return out


def main(job):
    d = WORK / job["id"]
    asr = json.loads((d / "asr.json").read_text(encoding="utf-8"))
    lang = asr["language"]
    sents = sentence_units(asr["segments"])
    print(f"[split] {len(asr['segments'])} asr segs -> {len(sents)} sentences")
    t0 = time.time()
    if BACKEND == "api":
        model = tok = None
        print(f"[backend] api {API_BASE} model={API_MODEL}", flush=True)
    else:
        from mlx_lm import load

        model, tok = load(MODEL)
    units, prev_en = [], ""
    for s in sents:
        units.extend(translate_sentence(model, tok, s, prev_en, lang))
        prev_en = s["en"]
    units.sort(key=lambda u: u["start"])
    for a, b in zip(units, units[1:]):
        if a["end"] > b["start"] - 0.02:
            a["end"] = round(max(a["start"] + 0.25, b["start"] - 0.02), 3)
    for i, u in enumerate(units):
        u["i"] = i
    for u in units:
        print(f"{u['i']:3d} {u['start']:6.1f}-{u['end']:6.1f} {u['zh']}  ||  {u['en']}")
    data = {"language": lang, "model": API_MODEL if BACKEND == "api" else MODEL, "segments": units}
    (d / "zh.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ok] {len(units)} caption units ({lang}) in {time.time()-t0:.1f}s; max dur {max(u['end']-u['start'] for u in units):.1f}s")


if __name__ == "__main__":
    from common import load_jobs

    idx = int(sys.argv[1])
    job = next(j for j in load_jobs() if j["idx"] == idx)
    main(job)
