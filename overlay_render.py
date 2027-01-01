"""Video overlay auto (Style I): footage Shukri + teks santai + thumbnail tajuk + kad 'klik bio' + muzik + ting.
render(footage, theme, out_dir) -> (mp4, cover_jpg, caption)."""
import os, re, json, math, random, subprocess, wave
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(HERE, "fonts")
ANTON = os.path.join(FD, "anton-latin-400-normal.woff")
ARCH = os.path.join(FD, "archivo-black-latin-400-normal.woff")
POPPINS = os.path.join(HERE, "Poppins-Bold.ttf")
W, H = 1080, 1920
GOLD = (255, 200, 53)
EMO = re.compile("[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f\u200d]")


def F(p, s): return ImageFont.truetype(p, s)


def board(with_vignette=True):
    base = np.zeros((H, W, 3), np.float32); base[:] = (0x1c, 0x14, 0x96)  # BGR? kita guna RGB di bawah
    img = Image.new("RGB", (W, H), (0x96, 0x14, 0x1C))
    d = ImageDraw.Draw(img, "RGBA")
    for i, x in enumerate(range(0, W + 1, 64)):
        d.line([(x, 0), (x, H)], fill=(255, 200, 53, 115 if i % 4 == 0 else 55), width=3 if i % 4 == 0 else 1)
    for i, y in enumerate(range(0, H + 1, 64)):
        d.line([(0, y), (W, y)], fill=(255, 200, 53, 115 if i % 4 == 0 else 55), width=3 if i % 4 == 0 else 1)
    a = np.array(img).astype(np.float32)
    if with_vignette:
        yy, xx = np.mgrid[0:H, 0:W]
        r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        a *= (1 - 0.45 * np.clip(r - 0.4, 0, 1))[..., None]
    a += np.random.default_rng(3).normal(0, 3, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _center(d, y_top_glyph, text, font, fill, stroke=0, shadow=True):
    bb = font.getbbox(text); w = bb[2] - bb[0]
    x = (W - w) // 2 - bb[0]; y = y_top_glyph - bb[1]
    if shadow: d.text((x + 4, y + 6), text, font=font, fill=(0, 0, 0, 110))
    d.text((x, y), text, font=font, fill=fill)
    return bb[2] - bb[0], bb[3] - bb[1]


def pill(img, y_top, text="shukriee.com", h=96, fs=52):
    d = ImageDraw.Draw(img, "RGBA"); f = F(ARCH, fs)
    tw = d.textlength(text, font=f); w = int(tw + 90); x0 = (W - w) // 2
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ImageDraw.Draw(sh).rounded_rectangle([x0, y_top + 8, x0 + w, y_top + h + 8], h // 2, fill=(0, 0, 0, 120))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([x0, y_top, x0 + w, y_top + h], h // 2, fill=(20, 16, 16, 255), outline=(255, 200, 53, 255), width=5)
    bb = f.getbbox(text)
    d.text((x0 + 45 - bb[0], y_top + (h - (bb[3] - bb[1])) // 2 - bb[1]), text, font=f, fill=(255, 255, 255, 255))
    return y_top + h


def thumb(theme, out_png, cover_jpg=None):
    img = board().convert("RGBA"); d = ImageDraw.Draw(img, "RGBA")
    f1, f2 = F(ANTON, 104), F(ANTON, 88)
    t1, t2 = theme["t1"].upper(), theme["t2"].upper()
    assert len(t1) <= 18 and len(t2) <= 18, "tajuk melebihi 18 aksara"
    _center(d, 315, t1, f1, (255, 255, 255, 255))
    hg = f2.getbbox("HG"); lh = hg[3] - hg[1]
    tw = f2.getbbox(t2)[2] - f2.getbbox(t2)[0]
    lw, lhh = tw + 80, lh + 56; y_lab = 315 + 104 + 36 + 20
    lab = Image.new("RGBA", (lw + 40, lhh + 40), (0, 0, 0, 0)); ld = Image.new("RGBA", lab.size, (0, 0, 0, 0))
    grad = np.zeros((lhh, lw, 4), np.uint8)
    for x in range(lw):
        t = x / lw; grad[:, x] = (255, int(222 + (180 - 222) * t), int(80 + (30 - 80) * t), 255)
    gi = Image.fromarray(grad); mask = Image.new("L", (lw, lhh), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, lw - 1, lhh - 1], 22, fill=255)
    ld.paste(gi, (20, 20), mask)
    sh = Image.new("RGBA", lab.size, (0, 0, 0, 0)); sh.paste((0, 0, 0, 130), (20, 28), mask); lab.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7))); lab.alpha_composite(ld)
    td = ImageDraw.Draw(lab); bb = f2.getbbox(t2)
    td.text((20 + (lw - tw) // 2 - bb[0], 20 + (lhh - lh) // 2 - hg[1]), t2, font=f2, fill=(0, 0, 0, 255))
    lab = lab.rotate(2, resample=Image.BICUBIC, expand=True)
    img.alpha_composite(lab, ((W - lab.width) // 2, y_lab - 20))
    pill_top = y_lab + lhh + 18
    pb = pill(img, pill_top)
    # pose
    cut = Image.open(os.path.join(HERE, "data", "poses_cut", f"{theme['pose']}.png")).convert("RGBA")
    al = np.array(cut.split()[3]); ys = np.where(al.max(1) > 128)[0]; xs = np.where(al.max(0) > 128)[0]
    top = int(ys[0]); target_top = pb + 22
    s = max(0.8, min(1.0, (1680 - target_top) / max(1, (H - top)))) if False else 0.82
    cs = cut.resize((int(W * s), int(H * s)), Image.LANCZOS)
    a = np.array(cs.split()[3]); top_s = int(np.where(a.max(1) > 128)[0][0])
    cx = (int(np.where(a.max(0) > 128)[0][0]) + int(np.where(a.max(0) > 128)[0][-1])) // 2
    px, py = W // 2 - cx, target_top - top_s
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); layer.paste(cs, (px, py), cs)
    A = layer.split()[3]
    st = A.filter(ImageFilter.MaxFilter(29)).filter(ImageFilter.GaussianBlur(1.5))
    outl = Image.new("RGBA", (W, H), (255, 255, 255, 0)); outl.putalpha(st); outl = Image.composite(Image.new("RGBA", (W, H), (255, 255, 255, 255)), outl, st)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); shadow.putalpha(st.point(lambda v: int(v * .5)))
    clipm = Image.new("L", (W, H), 0); ImageDraw.Draw(clipm).rectangle([0, 0, W, 1680], fill=255)
    comp = Image.new("RGBA", (W, H), (0, 0, 0, 0)); comp.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)), (0, 10)); comp.alpha_composite(outl); comp.alpha_composite(layer)
    comp.putalpha(ImageChops.multiply(comp.split()[3], clipm))
    img.alpha_composite(comp)
    img.convert("RGB").save(out_png, quality=95)
    if cover_jpg:
        img.convert("RGB").crop((0, 240, W, 1680)).save(cover_jpg, quality=93)
    return out_png


def endcard(theme, out_png):
    """Kad penutup standard Shukri: orang-shukri-img-04.png ('Klik BIO Saya + shukriee.com'), cover-fit 1080x1920, tanpa teks tambahan."""
    im = Image.open(os.path.join(HERE, "data", "klikbio_card.png")).convert("RGB")
    s = max(W / im.width, H / im.height); im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    im.crop((x, y, x + W, y + H)).save(out_png, quality=95)


_GOLD, _CREAM, _WHITE, _INK, _RED = (255, 200, 53), (255, 244, 214), (255, 255, 255), (20, 14, 10), (190, 22, 34)
# 10 gaya profesional pilihan Shukri (25 Dis 2026), dipusing ikut turutan.
# (fail font, saiz, HURUF BESAR, gaya kata penting, warna teks, warna kata penting, fail font kata penting)
STYLES = [
    ("montserrat-latin-800-normal.woff", 90, False, "gold", _WHITE, _GOLD, None),
    ("playfair-display-latin-800-normal.woff", 94, False, "italic", _CREAM, _GOLD, "playfair-display-latin-800-italic.woff"),
    ("bebas-neue-latin-400-normal.woff", 132, True, "bar", _WHITE, _INK, None),
    ("oswald-latin-700-normal.woff", 104, True, "redbox", _WHITE, _WHITE, None),
    ("dm-serif-display-latin-400-normal.woff", 98, False, "under", _CREAM, _GOLD, None),
    ("plus-jakarta-sans-latin-800-normal.woff", 84, False, "panel", _WHITE, _GOLD, None),
    ("league-spartan-latin-800-normal.woff", 102, True, "thick", _WHITE, _WHITE, None),
    ("cinzel-latin-800-normal.woff", 82, True, "luxe", _WHITE, _GOLD, None),
    ("barlow-condensed-latin-800-italic.woff", 124, True, "slant", _WHITE, _INK, None),
    ("../Poppins-Bold.ttf", 80, False, "whitebox", _INK, _RED, None),
]


def _gradtext(img, xy, w, font):
    mask = Image.new("L", (W, H), 0); ImageDraw.Draw(mask).text(xy, w, font=font, fill=255)
    bb = mask.getbbox()
    if not bb: return
    col = np.zeros((H, W, 4), np.uint8)
    for y in range(bb[1], bb[3]):
        t = (y - bb[1]) / max(1, bb[3] - bb[1]); col[y, :] = (int(255 - 45 * t), int(232 - 92 * t), int(150 - 120 * t), 255)
    img.paste(Image.fromarray(col), (0, 0), mask)


def _wrap(words, width, maxw):
    lines, cur = [[]], 0
    for i, (w, hi) in enumerate(words):
        ww = width(w, hi)
        if lines[-1] and cur + ww > maxw: lines.append([]); cur = 0
        lines[-1].append((w, hi)); cur += ww
    return lines


def text_card(text, out_png, y_center=720, style=0):
    fn, size, up, mode, tc, hc, hfn = STYLES[style % len(STYLES)]
    text = EMO.sub("", text).strip()
    words = []
    for p in re.split(r"(\*[^*]+\*)", text):
        hi = p.startswith("*") and p.endswith("*")
        for w in (p[1:-1] if hi else p).split():
            w = w.upper() if up else w
            if words and re.fullmatch(r"[,.!?;:]+", w): words[-1] = (words[-1][0] + w, words[-1][1])  # tanda baca disambung rapat
            else: words.append((w, hi))
    d0 = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    while True:  # kecilkan jika perkataan terlalu panjang
        f = F(os.path.join(HERE, "fonts", fn), size); hf = F(os.path.join(HERE, "fonts", hfn), size) if hfn else f
        width = lambda w, hi: d0.textlength(w + " ", font=hf if hi else f)
        if size <= 60 or max(width(w, hi) for w, hi in words) <= 880: break
        size -= 4
    maxw = 900; lines = _wrap(words, width, maxw)
    while len(lines) > 4 and size > 68:  # ayat panjang: kecilkan sedikit supaya paling banyak 4 baris
        size -= 4; f = F(os.path.join(HERE, "fonts", fn), size); hf = F(os.path.join(HERE, "fonts", hfn), size) if hfn else f
        lines = _wrap(words, width, maxw)
    while maxw > 420:  # seimbangkan baris (elak satu perkataan tergantung) tanpa menambah bilangan baris
        cuba = _wrap(words, width, maxw - 20)
        if len(cuba) > len(lines): break
        maxw -= 20; lines = cuba
    lh = int(size * (1.22 if up else 1.32)); y = max(200, y_center - len(lines) * lh // 2); y0 = y
    tw_of = lambda l: sum(width(w, hi) for w, hi in l) - d0.textlength(" ", font=hf if l[-1][1] else f)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if mode == "panel":
        mw = max(tw_of(l) for l in lines)
        ImageDraw.Draw(img).rounded_rectangle(((W - mw) / 2 - 46, y - 34, (W + mw) / 2 + 46, y + len(lines) * lh + 34), 34, fill=(16, 12, 10, 205), outline=_GOLD + (255,), width=3)
    if mode == "luxe":
        d = ImageDraw.Draw(img)
        for yy in (y0 - 40, y0 + len(lines) * lh + 34):
            d.line((250, yy, 500, yy), fill=_GOLD, width=4); d.line((580, yy, 830, yy), fill=_GOLD, width=4)
            d.polygon([(540, yy - 13), (553, yy), (540, yy + 13), (527, yy)], fill=_GOLD)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ds = ImageDraw.Draw(sh)
    top = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(top)
    boxed = mode in ("bar", "slant", "redbox")
    for l in lines:
        tw = tw_of(l); x0 = (W - tw) / 2
        cap = f.getbbox("A"); ct, cb = y + cap[1], y + cap[3]
        x, runs = x0, []
        for w, hi in l:  # julat kata penting yang bersambung
            ww = d0.textlength(w, font=hf if hi else f)
            if hi:
                if runs and runs[-1][2]: runs[-1][1] = x + ww
                else: runs.append([x, x + ww, True])
            elif runs: runs[-1][2] = False
            x += width(w, hi)
        for sx, ex, _ in runs:
            if mode == "bar": d.rectangle((sx - 14, ct - 14, ex + 14, cb + 14), fill=_GOLD)
            if mode == "redbox": d.rounded_rectangle((sx - 14, ct - 16, ex + 14, cb + 18), 10, fill=_RED)
            if mode == "slant": d.polygon([(sx - 6, ct - 14), (ex + 30, ct - 14), (ex + 8, cb + 14), (sx - 28, cb + 14)], fill=_GOLD)
            if mode == "under": d.rounded_rectangle((sx, cb + 26, ex, cb + 35), 4, fill=_GOLD)
            if mode == "thick": d.rectangle((sx - 8, cb - 24, ex + 8, cb + 16), fill=_GOLD + (215,))
        if mode == "whitebox": d.rounded_rectangle((x0 - 28, ct - 24, x0 + tw + 28, cb + 34), 16, fill=(255, 255, 255, 245))
        x = x0
        for w, hi in l:
            ft = hf if hi else f; col = hc if hi else tc
            if mode != "whitebox" and mode != "panel" and not (hi and boxed):
                ds.text((x, y + 6), w, font=ft, fill=(0, 0, 0, 255), stroke_width=6, stroke_fill=(0, 0, 0, 255))
            if mode == "luxe" and hi: _gradtext(top, (x, y), w, ft)
            else: d.text((x, y), w, font=ft, fill=col + (255,))
            x += width(w, hi)
        y += lh + (14 if mode == "whitebox" else 0)
    soft = sh.filter(ImageFilter.GaussianBlur(10))  # bayang lembut dua lapis supaya terbaca atas latar cerah
    img.alpha_composite(soft); img.alpha_composite(soft); img.alpha_composite(top)
    img.save(out_png)


def watermark(out_png):
    f = F(os.path.join(HERE, "fonts", "archivo-black-latin-400-normal.woff"), 46); img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    tw = d.textlength("shukriee.com", font=f); x = (W - tw) / 2
    d.text((x + 2, 1392), "shukriee.com", font=f, fill=(0, 0, 0, 140), stroke_width=6, stroke_fill=(0, 0, 0, 140))
    d.text((x, 1390), "shukriee.com", font=f, fill=(255, 255, 255, 210), stroke_width=4, stroke_fill=(0, 0, 0, 200))
    img.save(out_png)


def _ff(): return "ffmpeg"


# semua klip disatukan dengan tanda warna yang sama: klip telefon bertanda warna lain membuat ffmpeg memulakan semula penapis di tengah video lalu tersangkut
SERAGAM = "scale=1080:1920:out_range=tv,format=yuv420p,setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709,setsar=1"


def run(cmd):
    """ffmpeg biasanya siap dalam seminit; kalau tersangkut, hentikan dan cuba sekali lagi (22 Dis 2026: satu ujian tersangkut 26 minit)."""
    for cuba in (1, 2):
        try:
            subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=420); return
        except subprocess.TimeoutExpired:
            print("ffmpeg tersangkut, percubaan", cuba, "output", cmd[-1], flush=True)
            if cuba == 2: raise


def _wavw(path, x, sr=44100):
    w = wave.open(path, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((np.stack([x, x], 1) * 32767).astype("<i2").tobytes()); w.close()


def sfx(path, kind, sr=44100):
    if kind == "ting":
        t = np.arange(int(sr * 1.6)) / sr
        x = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1760, 1, 3.2), (2637, .55, 4.5), (3520, .3, 6)))
        x *= np.minimum(1, t * 400); _wavw(path, x / np.abs(x).max() * .8)
    else:
        t = np.arange(int(sr * .18)) / sr
        x = np.sin(2 * np.pi * (500 + 900 * t / .18) * t) * np.exp(-t * 22) + .15 * np.random.default_rng(1).normal(0, 1, t.size) * np.exp(-t * 30)
        _wavw(path, x / np.abs(x).max() * .6)


def luma(video, t0, t1):
    cap = cv2.VideoCapture(video); n = int(cap.get(7)); vals = []
    for k in range(8):
        cap.set(1, int(n * (0.1 + 0.8 * k / 7))); ok, fr = cap.read()
        if ok: vals.append(float(cv2.cvtColor(fr[400:1100], cv2.COLOR_BGR2GRAY).mean()) if fr.shape[0] >= 1100 else float(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY).mean()))
    return sum(vals) / max(1, len(vals))


# ---- tulisan elak muka (22 Dis 2026) ----
SAFE_TOP, SAFE_BOT, GAP = 170, 1360, 24  # 1360: atas watermark dan butang app


def face_detector():
    path = os.path.join("w", "yunet.onnx")
    if not os.path.exists(path):
        os.makedirs("w", exist_ok=True)
        subprocess.run(["curl", "-sfL", "-o", path, "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"], check=True)
    return cv2.FaceDetectorYN.create(path, "", (540, 960), 0.7, 0.3, 500)


def face_spans(footage, a, b, det, step=0.4):
    """Julat menegak (y atas, y bawah, koordinat 1080x1920) setiap muka yang muncul antara saat a dan b, termasuk dahi/rambut dan dagu."""
    cap = cv2.VideoCapture(footage); fps = cap.get(5) or 30; dur = cap.get(7) / fps; out = []
    t = a
    while t <= b:
        cap.set(1, int((t % max(dur, 0.1)) * fps)); ok, fr = cap.read(); t += step
        if not ok: continue
        h, w = fr.shape[:2]; s = max(W / w, H / h); nw, nh = round(w * s), round(h * s)
        x0, y0 = (nw - W) // 2, (nh - H) // 2
        fr = cv2.resize(cv2.resize(fr, (nw, nh))[y0:y0 + H, x0:x0 + W], (540, 960))
        det.setInputSize((540, 960)); _, faces = det.detect(fr)
        for f in (faces if faces is not None else []):
            fy, fw, fh = f[1] * 2, f[2] * 2, f[3] * 2
            if fw >= 60: out.append((fy - 0.35 * fh, fy + 1.1 * fh))  # muka kecil jauh di belakang diabaikan
    cap.release()
    return out


def _overlap(top, hh, spans):
    merged = []
    for lo, hi in sorted(spans):
        if merged and lo <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], hi)
        else: merged.append([lo, hi])
    return sum(max(0, min(top + hh, hi) - max(top, lo)) for lo, hi in merged)


def avoid_faces(card_png, spans):
    """Cuba elak seluruh kepala; kalau muka terlalu dekat (memenuhi skrin), sekurang-kurangnya elak mata hingga dagu."""
    ov = _place(card_png, spans)
    if ov:
        core = [(lo + (hi - lo) * 0.31, hi - (hi - lo) * 0.07) for lo, hi in spans]
        ov = _place(card_png, core, True)
    return ov


def _place(card_png, spans, keep_if_dirty=False):
    """Alih (dan kecilkan jika perlu) tulisan pada kad supaya tidak menutup muka. Pulang pertindihan (piksel tinggi), 0 = bersih."""
    img = Image.open(card_png).convert("RGBA"); box = img.getbbox()
    if not spans or not box: return 0
    blk = img.crop(box); best = None
    for sc in (1.0, 0.85, 0.72, 0.62):
        ww, hh = int(blk.width * sc), int(blk.height * sc); home = box[1]
        cand = [home, SAFE_TOP, SAFE_BOT - hh] + [c for lo, hi in spans for c in (lo - GAP - hh, hi + GAP)]
        cand = [int(min(max(c, SAFE_TOP), SAFE_BOT - hh)) for c in cand]
        top = min(cand, key=lambda c: (_overlap(c - GAP, hh + 2 * GAP, spans) > 0, _overlap(c, hh, spans), abs(c - home)))
        ov = _overlap(top, hh, spans)
        if best is None or ov < best[0]: best = (ov, sc, top, ww, hh)
        if ov == 0: break
    ov, sc, top, ww, hh = best
    if (ov and not keep_if_dirty) or (sc == 1.0 and top == box[1]): return int(ov)
    new = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    new.paste(blk.resize((ww, hh), Image.LANCZOS) if sc != 1.0 else blk, (box[0] + (blk.width - ww) // 2, top))
    new.save(card_png)
    return int(ov)


def has_text(video, dur):
    """True jika visual ada tulisan besar (poster/caption asal) yang akan bertindih dengan tulisan kita."""
    cap = cv2.VideoCapture(video); fps = cap.get(5) or 30; hit = False
    for q in (0.1, 0.5, 0.9):
        cap.set(1, int(dur * q * fps)); ok, fr = cap.read()
        if not ok: continue
        cv2.imwrite(video + ".ocr.png", cv2.cvtColor(fr[:int(fr.shape[0] * 0.75)], cv2.COLOR_BGR2GRAY))
        tsv = subprocess.run(["tesseract", video + ".ocr.png", "-", "--psm", "11", "tsv"], capture_output=True, text=True).stdout
        words = [c for c in (l.split("\t") for l in tsv.splitlines()[1:]) if len(c) == 12 and float(c[10]) >= 75 and int(c[9]) >= 40 and len(re.sub(r"[^A-Za-z0-9]", "", c[11])) >= 3]
        if len(words) >= 2: hit = True; break
    cap.release()
    if os.path.exists(video + ".ocr.png"): os.remove(video + ".ocr.png")
    return hit


def render(footage, theme, outdir, seed=0, bgm=None, style=0, bounds=None, pagi=False):
    os.makedirs(outdir, exist_ok=True); tmp = os.path.join(outdir, "t"); os.makedirs(tmp, exist_ok=True)
    cap = cv2.VideoCapture(footage); fps = cap.get(5) or 30; src_dur = cap.get(7) / fps; cap.release()
    END = 2.5; T = (bounds[-1][1] + 0.1 + END) if bounds else max(18.0, min(src_dur, 40.0))
    thumb(theme, f"{tmp}/thumb.png", f"{outdir}/cover.jpg"); endcard(theme, f"{tmp}/end.png")  # endcard = kad Klik BIO Saya milik Shukri
    lines = [theme["hook"]] + theme["pts"]
    t_start, t_stop = 0.4, T - END - 0.3
    seg = (t_stop - t_start) / len(lines)
    cards = []
    for i, ln in enumerate(lines):
        p = f"{tmp}/c{i}.png"; text_card(ln, p, 340, style)
        cards.append((p, bounds[i][0], bounds[i][1]) if bounds else (p, t_start + i * seg, t_start + (i + 1) * seg - 0.15))
    try:
        det = face_detector()
        for i, (p, a, b) in enumerate(cards):
            sp = face_spans(footage, a, b, det); ov = avoid_faces(p, sp)
            print("tulisan", i, "muka dikesan" if sp else "tiada muka", "tertutup" if ov else "bersih", ov, flush=True)
    except Exception as e: print("elak muka gagal (tulisan kekal di atas):", str(e)[:150])
    lm = luma(footage, 0, T); dark = "eq=brightness=-0.13:saturation=1.05," if lm > 150 else ""
    inp = ["-stream_loop", "-1", "-t", f"{T}", "-i", footage, "-loop", "1", "-framerate", "30", "-t", "0.1", "-i", f"{tmp}/thumb.png",
           "-loop", "1", "-framerate", "30", "-t", f"{END + .2}", "-i", f"{tmp}/end.png"]
    for p, a, b in cards: inp += ["-loop", "1", "-framerate", "30", "-t", f"{b - a + .1}", "-i", p]
    fc = [f"[0:v]fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,{dark}setsar=1,format=yuv420p[base]"]
    last = "base"
    for i, (p, a, b) in enumerate(cards):
        k = 3 + i
        fc.append(f"[{k}:v]format=rgba,fade=t=in:st=0:d=0.22:alpha=1,fade=t=out:st={b - a - .2:.2f}:d=0.2:alpha=1,setpts=PTS+{a:.2f}/TB[c{i}]")
        fc.append(f"[{last}][c{i}]overlay=0:0:eof_action=pass:enable='between(t,{a:.2f},{b + .05:.2f})'[o{i}]"); last = f"o{i}"
    fc.append(f"[2:v]scale=1188:2112,zoompan=z='1+0.03*on/{int(END * 30)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30,format=rgba,fade=t=in:st=0:d=0.3:alpha=1,setpts=PTS+{T - END:.2f}/TB[ec]")
    watermark(f"{tmp}/wm.png"); inp += ["-loop", "1", "-framerate", "30", "-t", f"{T}", "-i", f"{tmp}/wm.png"]
    fc.append(f"[{len(cards) + 3}:v]format=rgba[wm]"); fc.append(f"[{last}][wm]overlay=0:0:eof_action=pass:enable='lt(t,{T - END:.2f})'[wmv]"); last = "wmv"
    fc.append(f"[{last}][ec]overlay=0:0:eof_action=pass:enable='gte(t,{T - END:.2f})',format=yuv420p[main]")
    fc.append(f"[1:v]fps=30,scale=1080:1920,setsar=1,format=yuv420p[th]")
    fc.append(f"[th][main]concat=n=2:v=1:a=0[v]")
    # audio
    import bgmusic
    mood = "segar" if pagi else ("ceria", "tegas")[(style + seed) % 2]  # Shukri: rancak; pagi lain daripada malam
    bg = f"{tmp}/bgm.wav"; bgmusic.make_music(mood, T + 1.5, bg, seed, bpm={"ceria": 126, "tegas": 120, "segar": 100}[mood], punch=True)
    sfx(f"{tmp}/ting.wav", "ting"); sfx(f"{tmp}/pop.wav", "pop")
    ain = ["-i", bg, "-i", f"{tmp}/ting.wav", "-i", f"{tmp}/pop.wav"]
    nb = 4 + len(cards)
    af = [f"[{nb}:a]loudnorm=I=-18:TP=-2:LRA=7,afade=t=in:d=0.15,afade=t=out:st={T - 0.8:.2f}:d=0.8,atrim=0:{T}[m]"]
    mix = ["[m]"]
    d = int((T - END) * 1000); af.append(f"[{nb+1}:a]adelay={d}|{d},volume=0.9[ti]"); mix.append("[ti]")
    for i, (p, a, b) in enumerate(cards):
        d = int(a * 1000); af.append(f"[{nb+2}:a]adelay={d}|{d},volume=0.7[p{i}]"); 
        # asplit tidak perlu: input dipakai berulang melalui -i berulang di bawah
        mix.append(f"[p{i}]")
    # input pop diulang per kad
    ain2 = ain[:4] + ["-i", f"{tmp}/pop.wav"] * 0
    af = [af[0], af[1]]
    popsplit = f"[{nb+2}:a]asplit={len(cards)}" + "".join(f"[s{i}]" for i in range(len(cards)))
    af.append(popsplit)
    for i, (p, a, b) in enumerate(cards):
        d = int(a * 1000); af.append(f"[s{i}]adelay={d}|{d},volume=0.6[p{i}]")
    af.append("".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first,adelay=100|100,alimiter=limit=0.9[a]")
    out = f"{outdir}/video.mp4"
    run([_ff(), "-v", "error", "-y"] + inp + ain + ["-filter_complex", ";".join(fc + af), "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-maxrate", "3.4M", "-bufsize", "7M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-t", f"{T + 0.1:.2f}", out])
    cap = "\n\n".join(theme["cap"]) + "\n\nshukriee.com"
    open(f"{outdir}/caption.txt", "w", encoding="utf-8").write(cap)
    return out, f"{outdir}/cover.jpg", cap, dict(T=T, mood=mood, luma=lm)
