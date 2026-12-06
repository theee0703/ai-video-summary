"""新風格合成（參考 AI懶人報）：旁白段改成白底簡報頁，原片段字幕改成深色圓角底。

旁白段每一句一張簡報：小標＋大標（重點字標色）、右上講者小畫面、可選的簡單關係圖、
底部旁白字幕與章節進度條。原片段：右上標出處、雙語字幕各一條圓角底。

用法：
  python render_v2.py slides <DAY>          # 用 Gemini 產生每句的簡報內容 → slides.json
  python render_v2.py render <DAY> [名稱]   # 合成影片
"""
import os, sys, re, json, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_daily as R
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1280, 720, 30
FONT = f"{R.D}/fonts/NotoSansCJK-Bold.ttc"
BG = (246, 246, 243)
INK = (28, 28, 30)
GRAY = (130, 130, 135)
RED = (214, 48, 49)
YEL = (255, 214, 64)
BRAND = "AI 晶片日報"


def F(size):
    return ImageFont.truetype(FONT, size, index=3)  # 3 = 繁體中文


# ------------------------------------------------------------ 1 簡報內容
def make_slides(DAY):
    p = f"{DAY}/slides.json"
    if os.path.exists(p):
        return R.jload(p)
    plan = R.jload(f"{DAY}/plan.json")
    items = []
    for bid, title, lines in R.blocks_of(plan):
        for i, l in enumerate(lines, 1):
            items.append({"id": f"{bid}_{i}", "段落": title, "旁白": l["say"]})
    ans = R.G.gen_json(f"""你在替一支繁體中文科技解說影片做簡報頁。旁白每一句配一張白底簡報，讓觀眾一眼抓到重點。
每一句輸出：
- kicker：小標（不超過 12 字，可空字串），交代主詞或情境，例如「微軟 AI 執行長：」
- headline：大標（不超過 18 字），用【】框住 1 個最重要的詞或數字，例如「最頂尖的最賺錢，為什麼要做【便宜的】？」
- style：statement（一般）、quote（引述講者原話，會加引號）、diagram（兩者關係）三選一
- diagram：只有 style=diagram 才填 {{"a": "左邊", "label": "箭頭上的字", "b": "右邊"}}，例如 {{"a": "微軟", "label": "2019 年起投資", "b": "OpenAI"}}
- same：true 表示沿用上一句的簡報（旁白還在講同一個重點時用，避免畫面換太快）
規則：只能用旁白裡有的事實與數字；公司與人名照旁白寫；整段大約 1/3 的句子用 same=true；diagram 每段最多 1 張。
只輸出 JSON：{{"items": [{{"id": "...", "kicker": "...", "headline": "...", "style": "...", "diagram": null, "same": false}}]}}
輸入：
{json.dumps(items, ensure_ascii=False)}""", "簡報內容", temperature=0.4)
    out = {it["id"]: it for it in ans.get("items", [])}
    R.jsave(out, p)
    return out


# ------------------------------------------------------------ 2 畫圖
def rounded(img, r):
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1], r, fill=255)
    out = Image.new("RGBA", img.size); out.paste(img, (0, 0), m)
    return out


def paste_shadow(base, im, xy, r=18):
    sh = Image.new("RGBA", (im.size[0] + 40, im.size[1] + 40), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([20, 24, im.size[0] + 20, im.size[1] + 24], r, fill=(0, 0, 0, 60))
    sh = sh.filter(ImageFilter.GaussianBlur(10))
    base.alpha_composite(sh, (xy[0] - 20, xy[1] - 20))
    base.alpha_composite(rounded(im.convert("RGB"), r), xy)


def wrap_tokens(text, font, maxw, d):
    """把含【】的標題拆成多行：回傳 [[(字, 是否重點), ...], ...]"""
    toks, hl = [], False
    for ch in text:
        if ch == "【": hl = True; continue
        if ch == "】": hl = False; continue
        toks.append((ch, hl))
    # 英文單字不拆
    words, buf = [], []
    for ch, h in toks:  # 重點字整組不拆行、英文單字不拆
        if h or (ch.isascii() and ch not in " "):
            if buf and buf[-1][1] != h:
                words.append(buf); buf = []
            buf.append((ch, h))
        else:
            if buf: words.append(buf); buf = []
            words.append([(ch, h)])
    if buf: words.append(buf)
    lines, cur, w = [], [], 0
    for wd in words:
        ww = d.textlength("".join(c for c, _ in wd), font=font)
        if cur and w + ww > maxw:
            lines.append(cur); cur, w = [], 0
            if wd[0][0] == " ": continue
        cur += wd; w += ww
    if cur: lines.append(cur)
    return lines


def draw_headline(img, d, x, y, text, size, maxw, quote=False):
    f = F(size)
    if quote:
        d.text((x, y - size * 0.2), "“", font=F(int(size * 1.4)), fill=(200, 200, 200))
        y += int(size * 0.9)
    for line in wrap_tokens(text, f, maxw, d):
        cx = x
        # 依連續的重點字分組畫底色
        groups, cur = [], []
        for c, h in line:
            if cur and cur[-1][1] != h:
                groups.append(cur); cur = []
            cur.append((c, h))
        if cur: groups.append(cur)
        for g in groups:
            s = "".join(c for c, _ in g); tw = d.textlength(s, font=f)
            if g[0][1]:
                bx = d.textbbox((cx, y), s, font=f)
                d.rounded_rectangle([bx[0] - 8, bx[1] - 8, bx[2] + 8, bx[3] + 10], 8, fill=RED)
                d.text((cx, y), s, font=f, fill="white")
            else:
                d.text((cx, y), s, font=f, fill=INK)
            cx += tw
        y += int(size * 1.4)
    return y


def draw_diagram(d, dg, top):
    f = F(34); fl = F(22)
    a, b, lab = dg.get("a", ""), dg.get("b", ""), dg.get("label", "")
    wa, wb = d.textlength(a, font=f) + 60, d.textlength(b, font=f) + 60
    gap = max(220, d.textlength(lab, font=fl) + 60)
    total = wa + gap + wb; x0 = (W - total) / 2; h = 74
    for x, w_, t in ((x0, wa, a), (x0 + wa + gap, wb, b)):
        d.rounded_rectangle([x + 3, top + 5, x + w_ + 3, top + h + 5], 14, fill=(225, 225, 222))
        d.rounded_rectangle([x, top, x + w_, top + h], 14, fill="white", outline=(210, 210, 208), width=2)
        d.text((x + w_ / 2, top + h / 2), t, font=f, fill=INK, anchor="mm")
    ax0, ax1, ay = x0 + wa + 20, x0 + wa + gap - 20, top + h / 2
    d.line([ax0, ay, ax1, ay], fill=INK, width=4)
    d.polygon([(ax1, ay), (ax1 - 16, ay - 10), (ax1 - 16, ay + 10)], fill=INK)
    d.text(((ax0 + ax1) / 2, ay - 14), lab, font=fl, fill=GRAY, anchor="mb")


def draw_progress(d, chapters, cur):
    if not chapters:
        return
    n = len(chapters); x0, x1, y = 80, W - 80, H - 38
    seg = (x1 - x0) / n; f = F(14)
    for i, name in enumerate(chapters):
        a = x0 + i * seg + 4; b = x0 + (i + 1) * seg - 4
        done, now = i + 1 < cur, i + 1 == cur
        col = RED if now else ((150, 150, 150) if done else (215, 215, 212))
        d.rectangle([a, y, b, y + 3], fill=col)
        label = ("✓ " if done else "") + name
        while d.textlength(label, font=f) > seg - 10 and len(label) > 2:
            label = label[:-2] + "…"
        d.text((a, y + 8), label, font=f, fill=RED if now else ((120, 120, 120) if done else (185, 185, 182)))


def draw_sub(d, text):
    f = F(28)
    lines = R_wrap(d, text, f, W - 260)
    y = H - 82 - (len(lines) - 1) * 40
    for t in lines:
        tw = d.textlength(t, font=f)
        d.rounded_rectangle([W / 2 - tw / 2 - 16, y - 8, W / 2 + tw / 2 + 16, y + 38], 8, fill=(40, 40, 42))
        d.text((W / 2, y + 15), t, font=f, fill="white", anchor="mm")
        y += 46


def R_wrap(d, text, f, maxw):
    out, cur = [], ""
    for ch in text:
        if d.textlength(cur + ch, font=f) > maxw and cur:
            out.append(cur); cur = ch
        else:
            cur += ch
    if cur: out.append(cur)
    return out[-2:]


def slide(path, sl, sub, chapters, cur, section, pip):
    img = Image.new("RGBA", (W, H), BG + (255,)); d = ImageDraw.Draw(img)
    # 右上品牌
    d.rounded_rectangle([W - 210, 30, W - 182, 58], 6, fill=RED)
    d.text((W - 196, 44), "晶", font=F(18), fill="white", anchor="mm")
    d.text((W - 174, 44), BRAND, font=F(18), fill=INK, anchor="lm")
    if section:
        d.rectangle([80, 44, 86, 74], fill=RED)
        d.text((98, 42), section, font=F(26), fill=INK)
    style = sl.get("style", "statement")
    if style == "diagram" and sl.get("diagram"):
        draw_diagram(d, sl["diagram"], 150)
        y = 300
        if sl.get("kicker"):
            d.text((W / 2, y), sl["kicker"], font=F(26), fill=GRAY, anchor="ma"); y += 50
        hd = sl.get("headline", "")
        f = F(46)
        tw = d.textlength(hd.replace("【", "").replace("】", ""), font=f)
        draw_headline(img, d, max(80, (W - tw) / 2), y, hd, 46, W - 160)
    else:
        has_pip = pip is not None
        maxw = 640 if has_pip else W - 200
        if has_pip:
            pw, ph = 420, 236
            paste_shadow(img, pip.resize((pw, ph)), (W - 80 - pw, 130))
        y = 230
        if sl.get("kicker"):
            d.text((80, y - 50), sl["kicker"], font=F(30), fill=GRAY)
        draw_headline(img, d, 80, y, sl.get("headline", ""), 58, maxw, quote=(style == "quote"))
    draw_sub(d, sub)
    draw_progress(d, chapters, cur)
    img.convert("RGB").save(path, quality=92)


# ------------------------------------------------------------ 3 合成
def grab(src, t, out):
    R.run([R.FF, "-y", "-loglevel", "error", "-ss", f"{max(0, t):.2f}", "-i", src, "-frames:v", "1", "-vf", f"scale={W}:{H}", out])
    return Image.open(out).convert("RGB")


ASS_HEAD = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ZH,Noto Sans CJK TC,40,&H00FFFFFF,&H00FFFFFF,&H30282828,&H30282828,1,0,0,0,100,100,0,0,3,9,0,2,80,80,78,1
Style: EN,Noto Sans CJK TC,24,&H00FFFFFF,&H00FFFFFF,&H50282828,&H50282828,0,0,0,0,100,100,0,0,3,7,0,2,80,80,30,1
Style: SRC,Noto Sans CJK TC,15,&H00FFFFFF,&H00FFFFFF,&H70000000,&H70000000,0,0,0,0,100,100,0,0,3,5,0,9,0,24,18,1
Style: HL,Noto Sans CJK TC,22,&H00FFFFFF,&H00FFFFFF,&H003130D6,&H003130D6,1,0,0,0,100,100,0,0,3,7,0,7,24,0,18,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def render(DAY, name=None):
    pick, plan, clips = R.jload(f"{DAY}/pick.json"), R.jload(f"{DAY}/plan.json"), R.jload(f"{DAY}/clips.json")
    slides = make_slides(DAY)
    SRC = f"{DAY}/src.mp4"; TMP = f"{DAY}/render_v2" + os.environ.get("V2TAG", ""); os.makedirs(TMP, exist_ok=True)
    show = plan.get("show") or pick["channel"]
    byid = {c["id"]: c for c in clips}
    chapters = [c["title"][:10] for c in plan["chapters"]]
    blocks = {b[0]: b for b in R.blocks_of(plan)}
    order = [("O", "H1", "hl"), ("N", "B00", 0)] + [("O", f"H{i}", "hl") for i in range(2, len(plan["highlights"]) + 1)]
    order += [("N", "B01", 0)]
    for ci, ch in enumerate(plan["chapters"], 1):
        order.append(("N", f"B{ci + 1:02d}", ci))
        order += [("O", f"C{ci:02d}_{k}", ci) for k in range(1, len(ch["clips"]) + 1)]
    order.append(("N", "B99", len(chapters) + 1))
    files, prev_end = [], None
    src_label = f"畫面：{show}｜{pick['title']}"
    if len(src_label) > 70: src_label = src_label[:69] + "…"
    for kind, sid, extra in order:
        out = f"{TMP}/{sid}.mp4"; tmp = out[:-4] + ".tmp.mp4"
        if kind == "O":
            c = byid.get(sid)
            if not c: continue
            dur = c["en"] - c["st"]
            A = ASS_HEAD + R.ev(0, dur, "SRC", R.ass_esc(src_label))
            if extra == "hl":
                A += R.ev(0, dur, "HL", f"精彩片段 {sid[1:]}／{len(plan['highlights'])}")
            for x in c["chunks"]:
                s, e = x["s"] - c["st"], x["e"] - c["st"] + 0.15
                if x.get("zh"): A += R.ev(s, e, "ZH", "{\\an2\\pos(%d,%d)}" % (W // 2, H - 74) + R.ass_esc(x["zh"]))
                A += R.ev(s, e, "EN", "{\\an2\\pos(%d,%d)}" % (W // 2, H - 28) + R.ass_esc(x["en"]))
            assp = f"{TMP}/{sid}.ass"; open(assp, "w", encoding="utf-8").write(A)
            if not os.path.exists(out):
                R.run([R.FF, "-y", "-loglevel", "error", "-ss", f"{c['st']:.2f}", "-t", f"{dur:.2f}", "-i", SRC,
                       "-vf", f"scale={W}:{H},setsar=1,ass={assp}:fontsdir={R.FONTDIR}",
                       "-af", "afade=t=in:d=0.08,afade=t=out:st=%.2f:d=0.15" % max(0, dur - 0.15)] + R.ENC + [tmp])
                os.replace(tmp, out)
            prev_end = c["en"]
        else:
            if sid not in blocks: continue
            _, title, lines = blocks[sid]
            wav = f"{DAY}/tts/{sid}.wav"; vd = R.G.wav_dur(wav); dur = vd + 0.95
            # 講者小畫面：本段第一個原片段（或上一段結尾）
            first = byid.get(f"C{extra:02d}_1") if isinstance(extra, int) and extra > 0 else None
            t = (first["st"] + 2) if first else ((prev_end - 1) if prev_end else byid["H1"]["st"] + 2)
            pip = grab(SRC, t, f"{TMP}/{sid}_pip.jpg") if sid != "B99" else None
            section = f"{extra}．{title}" if isinstance(extra, int) and 0 < extra <= len(chapters) else {"B99": "總結"}.get(sid, "")
            cur = extra if isinstance(extra, int) else 0
            times = R.line_times(lines, vd)
            lst, last_sl = [], {"headline": plan.get("title_zh", ""), "style": "statement"}
            for i, ((s, e), l) in enumerate(zip(times, lines), 1):
                sl = slides.get(f"{sid}_{i}") or {}
                if sl.get("same") and i > 1:
                    sl = last_sl
                elif not sl.get("headline"):
                    sl = {"headline": l["show"], "style": "statement"}
                last_sl = sl
                png = f"{TMP}/{sid}_{i:02d}.jpg"
                slide(png, sl, l["show"], chapters, cur, section, pip)
                d0 = (s if i == 1 else 0)
                lst.append((png, (e - s) + d0 + (0.5 if i == len(lines) else 0)))
            cl = f"{TMP}/{sid}.txt"
            open(cl, "w").write("".join(f"file '{p}'\nduration {d:.3f}\n" for p, d in lst) + f"file '{lst[-1][0]}'\n")
            if not os.path.exists(out):
                R.run([R.FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", cl, "-i", wav,
                       "-filter_complex", f"[0:v]fps={FPS},format=yuv420p[v];[1:a]aresample=48000,adelay=450|450,apad,atrim=0:{dur:.2f}[a]",
                       "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}"] + R.ENC + [tmp])
                os.replace(tmp, out)
        files.append(out); R.log("  合成", sid)
    lst = f"{TMP}/list.txt"; open(lst, "w").write("".join(f"file '{f}'\n" for f in files))
    name = name or re.sub(r"[\\/:*?\"<>|]", "", plan.get("title_zh", pick["id"]))[:60]
    final = f"{R.ROOT}/out/daily/{name}.mp4"
    R.run([R.FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", final + ".tmp.mp4"])
    os.replace(final + ".tmp.mp4", final)
    R.log("完成：", final)
    return final


if __name__ == "__main__":
    cmd, DAY = sys.argv[1], os.path.abspath(sys.argv[2])
    if cmd == "slides":
        make_slides(DAY)
    else:
        render(DAY, sys.argv[3] if len(sys.argv) > 3 else None)
