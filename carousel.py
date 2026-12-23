"""Carousel automatik 12:09 MYT: 5 gambar daripada 5 ayat video overlay PAGI dua hari sebelumnya.
Mod:  live = ikut jadual (sebelum MULA_AWAM dihantar ke chat Shukri sahaja).   test = hantar ke chat Shukri sekarang.
"""
import html, os, re, sys, json, time, random, datetime, subprocess, requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter

MYT = datetime.timezone(datetime.timedelta(hours=8)); SF = "data/carousel_state.json"
MULA_AWAM = "2026-12-23"  # siaran awam bermula (arahan Shukri 23/12)
KHAS = {"2026-12-23": datetime.time(19, 9)}  # hari yang masanya lain daripada 12:09
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", ""); CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
W = 1080; H = 1440; GOLD = (255, 200, 53); CY = (90, 225, 255); WH = (255, 255, 255)

# caption: tidak menyalin ayat dalam gambar; mula "Amboi...", tamat shukriee.com
CAPTION = [
    ["Amboi... jom tengok sampai habis ya 😊", "Mana tahu ada yang berguna untuk anda.", "Semoga urusan anda dipermudahkan."],
    ["Amboi... simpanan anda apa khabar? 🤍", "Sesibuk mana pun, jangan lupa jaga diri dan simpanan ya.", "Mula sikit-sikit pun sudah cantik."],
    ["Amboi... yang ini anda setuju tak? 😊", "Luangkan masa sekejap untuk fikirkan.", "Semoga anda sentiasa diberi kemudahan."],
    ["Amboi... masih tunggu masa sesuai? 🤍", "Tak perlu tergesa-gesa, cukup mula dengan selesa.", "Saya doakan yang terbaik untuk anda."],
    ["Amboi... singgah sekejap ya 😊", "Ada perkongsian kecil yang manis untuk anda.", "Kongsikan juga dengan orang tersayang."],
    ["Amboi... kalau bukan sekarang, bila lagi ya? 🌷", "Langkah kecil hari ini sangat bermakna.", "Semoga rezeki anda terus bertambah."],
]


def now(): return datetime.datetime.now(MYT)


def tg(method, files=None, **kw):
    return requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", data={"chat_id": CHAT, **kw}, files=files, timeout=(10, 300))


def lapor(msg):
    print(msg, flush=True)
    try: tg("sendMessage", text="Carousel: " + msg)
    except Exception as e: print("lapor gagal", type(e).__name__)


def lapor_siar(jenis, ok, gagal):
    """Laporan standard bernombor (sama rupa dengan "POSTING MANUAL SUDAH DISIAR")."""
    nama = {"Telegram": "Telegram Channel", "WhatsApp": "WhatsApp Channel", "Facebook": "Facebook Page", "Threads": "Threads", "Instagram": "Instagram", "TikTok": "TikTok"}
    sebab = {g.split(" (", 1)[0]: g.split(" (", 1)[-1].rstrip(")")[:70] for g in gagal}
    senarai = [k for k in nama if k in ok or k in sebab]
    kepala = f"✅ <b>{jenis} SUDAH DISIAR</b>" if ok else f"❌ <b>{jenis} TIDAK BERJAYA DISIAR</b>"
    L = [kepala, "━━━━━━━━━━━━━━"]
    for i, k in enumerate(senarai, 1):
        L.append(f"{i}. ❌ {nama[k]} · gagal: {html.escape(sebab[k])}" if k in sebab else f"{i}. ✅ {nama[k]}")
    L += ["━━━━━━━━━━━━━━", f"📊 {len(ok)} / {len(senarai)} siap" + (f" · {len(sebab)} gagal" if sebab else "")]
    teks = "\n".join(L); print(teks, flush=True)
    try: tg("sendMessage", text=teks, parse_mode="HTML")
    except Exception as e: print("lapor gagal", type(e).__name__)


def caption_for(seed):
    return "\n\n".join(random.Random(seed).choice(CAPTION) + ["shukriee.com"])


# ---------- lukisan ----------
def F(n, s): return ImageFont.truetype(f"fonts/{n}-latin-400-normal.woff", s)


def bg():
    im = Image.new("RGBA", (W, H), (150, 20, 28, 255)); o = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(o)
    for i, x in enumerate(range(28, W, 64)): d.line([(x, 0), (x, H)], fill=(255, 200, 53, 55 if i % 4 else 110), width=2 if i % 4 else 3)
    for i, y in enumerate(range(16, H, 64)): d.line([(0, y), (W, y)], fill=(255, 200, 53, 55 if i % 4 else 110), width=2 if i % 4 else 3)
    im.alpha_composite(o)
    v = Image.new("L", (W, H), 150); ImageDraw.Draw(v).ellipse([-260, -200, W + 260, H + 200], fill=0)
    im.paste((20, 0, 0, 255), (0, 0), v.filter(ImageFilter.GaussianBlur(160))); return im


def perkataan(ayat):
    """[(PERKATAAN, warna)]. Bahagian *...* berwarna cyan; jika tiada, dua perkataan terakhir."""
    t = re.sub(r"(,\s*)?shukriee\.com", "", ayat, flags=re.I)
    t = re.sub(r"[^\w\s*.,!?'’\"%&:;()/+\-…]", "", t).strip()
    out, on = [], False
    for w in t.split():
        a = w.startswith("*"); b = "*" in w[1:]
        on = on or a
        c = w.replace("*", "").upper()
        if c: out.append([c, CY if on else GOLD])
        if b: on = False
    if out and not any(c == CY for _, c in out):
        for x in out[-2:]: x[1] = CY
    return out


def susun(d, ws, maxh, maxw=920):
    for size in range(112, 59, -4):
        f = F("anton", size); sp = d.textlength(" ", font=f); lines = [[]]; used = 0
        for w, c in ws:
            n = d.textlength(w, font=f)
            if n > maxw: break
            if lines[-1] and used + sp + n > maxw: lines.append([]); used = 0
            used += (sp if lines[-1] else 0) + n; lines[-1].append((w, c, n))
        else:
            lh = int(size * 1.28)
            if lh * len(lines) <= maxh: return f, sp, lines, lh
    raise RuntimeError("ayat terlalu panjang untuk dimuatkan")


def blok(im, ayat, top, maxh=480):
    """Kotak gelap berisi ayat + pil shukriee.com. Pulang kedudukan bawah pil."""
    d = ImageDraw.Draw(im); f, sp, lines, lh = susun(d, perkataan(ayat), maxh); hh = lh * len(lines) + 72
    o = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(o).rounded_rectangle([48, top, W - 48, top + hh], 40, fill=(24, 6, 8, 200)); im.alpha_composite(o); d = ImageDraw.Draw(im)
    y = top + 30
    for ln in lines:
        x = (W - sum(n for _, _, n in ln) - sp * (len(ln) - 1)) / 2
        for w, c, n in ln:
            d.text((x, y), w, font=f, fill=c, stroke_width=4, stroke_fill=(45, 0, 6)); x += n + sp
        y += lh
    py = top + hh + 20; g = F("archivo-black", 46); t = "shukriee.com"; n = d.textlength(t, font=g) + 80
    d.rounded_rectangle([(W - n) / 2, py, (W + n) / 2, py + 82], 41, fill=(20, 16, 16), outline=GOLD, width=5); d.text((W / 2, py + 42), t, font=g, fill=WH, anchor="mm")
    return py + 82


def pose(im, nama, atas):
    p = Image.open(f"data/poses_cut/{nama}.png").convert("RGBA"); p = p.crop(p.getbbox())
    h = H - atas; w = int(p.width * h / p.height)
    if w > W: w, h = W, int(p.height * W / p.width)
    p = p.resize((w, h), Image.LANCZOS); pad = 30
    m = Image.new("L", (w + 2 * pad, h + 2 * pad), 0); m.paste(p.split()[3], (pad, pad))
    s = Image.new("RGBA", m.size, (255, 255, 255, 0)); s.putalpha(m.point(lambda v: 255 if v > 90 else 0).filter(ImageFilter.MaxFilter(21)).filter(ImageFilter.GaussianBlur(1)))
    s.alpha_composite(p, (pad, pad)); s = s.crop((0, 0, s.width, s.height - pad))
    im.alpha_composite(s.crop((max(0, (s.width - W) // 2), 0, min(s.width, (s.width + W) // 2), s.height)), (max(0, (W - s.width) // 2), H - s.height))


def slide_pose(ayat, nama):
    im = bg(); bawah = blok(im, ayat, 44); pose(im, nama, bawah + 34); return im


def slide_gambar(ayat, foto):
    im = bg(); bawah = blok(im, ayat, 44); top = bawah + 34; h = H - top
    p = Image.open(foto).convert("RGB"); k = max(W / p.width, h / p.height); p = p.resize((round(p.width * k) + 1, round(p.height * k) + 1), Image.LANCZOS)
    x, y = (p.width - W) // 2, int((p.height - h) * 0.5); im.paste(p.crop((x, y, x + W, y + h)), (0, top))
    ImageDraw.Draw(im).line([(0, top), (W, top)], fill=GOLD, width=6); return im


def pecah(ayat):
    """Ayat pertama -> 2 baris tajuk (maks 18 aksara, saiz tulisan tetap). Tak muat = None."""
    ws = ayat.split(); d = ImageDraw.Draw(Image.new("RGB", (1, 1))); pilihan = []
    for i in range(1, len(ws)):
        a, b = " ".join(ws[:i]), " ".join(ws[i:])
        if len(a) <= 18 and len(b) <= 18 and d.textlength(a, font=F("anton", 104)) <= 880 and d.textlength(b, font=F("anton", 88)) <= 700:
            pilihan.append((abs(len(a) - len(b)), a, b))
    return min(pilihan)[1:] if pilihan else None


def tajuk_kulit(hook, tema=None):
    if tema: return [t.upper() for t in tema]
    t = re.sub(r"[^\w\s.,!?'-]", "", hook.replace("*", "")); t = re.sub(r"^\s*amboi[.,!\s]*", "", t, flags=re.I).upper()
    for s in re.findall(r"[^.!?]+[?!]?", t):
        r = pecah(s.strip())
        if r: return list(r)
    return ["JOM TENGOK", "SAMPAI HABIS"]


def kulit(tajuk, nama):
    """Templat thumbnail Shukri: baris putih Anton 104, label gold Anton 88, pil hitam, gambar aksi di bawah."""
    a, b = tajuk; im = bg(); d = ImageDraw.Draw(im); atas = 72 if H >= 1440 else 56
    f = F("anton", 104); x0, y0, x1, y1 = d.textbbox((0, 0), a, font=f)
    xa, ya = (W - (x1 - x0)) / 2 - x0, atas - y0
    d.text((xa + 3, ya + 5), a, font=f, fill=(40, 0, 0)); d.text((xa, ya), a, font=f, fill=WH)
    g = F("anton", 88); hx0, hy0, hx1, hy1 = d.textbbox((0, 0), "HG", font=g); lw, lh = int(d.textlength(b, font=g)) + 66, (hy1 - hy0) + 44
    l = Image.new("RGBA", (lw + 24, lh + 24), (0, 0, 0, 0))
    grad = Image.new("RGBA", (lw, lh)); gd = ImageDraw.Draw(grad)
    for x in range(lw):
        k = x / max(1, lw - 1); gd.line([(x, 0), (x, lh)], fill=(255, int(222 - 42 * k), int(80 - 50 * k), 255))
    m = Image.new("L", (lw, lh), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, lw - 1, lh - 1], 22, fill=255)
    bayang = Image.new("RGBA", l.size, (0, 0, 0, 0)); bayang.paste((0, 0, 0, 110), (12, 20), m); l.alpha_composite(bayang.filter(ImageFilter.GaussianBlur(5)))
    l.paste(grad, (12, 12), m)
    ImageDraw.Draw(l).text(((l.width - d.textlength(b, font=g)) / 2, 12 + (lh - (hy1 - hy0)) / 2 - hy0), b, font=g, fill=(20, 12, 0))
    l = l.rotate(2, expand=True, resample=Image.BICUBIC); ly = atas + (y1 - y0) + 20 - 12
    im.alpha_composite(l, ((W - l.width) // 2, ly))
    py = ly + l.height - 6 + 6; d = ImageDraw.Draw(im); p = F("archivo-black", 52); t = "shukriee.com"; n = d.textlength(t, font=p) + 90
    d.rounded_rectangle([(W - n) / 2, py, (W + n) / 2, py + 96], 48, fill=(20, 16, 16), outline=GOLD, width=5); d.text((W / 2, py + 49), t, font=p, fill=WH, anchor="mm")
    pose(im, nama, py + 96 + 18); return im


# gambar stok yang sudah disemak, ikut maksud ayat (kata kunci -> klip)
TEMA = [(r"digital|online|bank|telefon|phone|app|akaun|auto", ("4915", "18264", "1781")),
        (r"politik|polisi|kerajaan|negara|kontrak|rancang|tulis", ("241", "1781")),
        (r"gaji|belanja|duit|wang|ringgit|rm\d|kos|harga|habis|boros", ("18299", "18297", "18296", "18302", "18304")),
        (r"simpan|kumpul|sikit|konsisten|tabung", ("18263", "2862")),
        (r"emas|gold|dinar", ("2862", "2861"))]


def padan(ayat):
    """(klip stok yang kena dengan ayat, utamakan broll emas dahulu?)"""
    t = ayat.replace("*", "").lower()
    if re.search(r"\b(emas|gold|dinar)", t) and not re.search(r"digital|bank|politik", t): return TEMA[4][1], True
    for pola, ids in TEMA:
        if re.search(r"\b(" + pola + ")", t): return ids, False
    return (), True


def gambar(texts, seed, used, out):
    """Satu gambar bagi setiap ayat isi (2, 3, 4): ikut maksud ayat; penapis sama seperti video overlay."""
    import overlay_lib as LB, overlay_auto as OA
    os.makedirs("w", exist_ok=True)
    lib = [x for x in LB.senarai() if "depan" not in x[0].lower() and not LB.muka_dia(x[0])]
    broll = [x for x in lib if not LB.stok(x[0])]
    fotos, aids = [], []
    for i, ayat in enumerate(texts):
        ids, emas = padan(ayat); clip = f"{out}/k{i}.mp4"; r = None
        kena = [x for x in lib if x[0].startswith(tuple(f"mixkit-{n}." for n in ids))]
        lama = set(used) | set(aids)
        # padanan ayat dahulu (ulang gambar lama lebih baik daripada gambar tak kena), kemudian broll emas, kemudian apa-apa yang lulus
        giliran = ([(broll, lama)] if emas else []) + [(kena, lama), (kena, set(aids)), (broll, lama), (lib, set(aids))]
        for senarai, excl in giliran:
            if senarai: r = LB.ambil(senarai, f"{seed}-{i}", excl, 3.0, clip, OA._norm_clip)
            if r: break
        if not r: raise RuntimeError("gambar lulus tak cukup")
        jpg = f"{out}/g{i}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.2", "-i", clip, "-frames:v", "1", "-q:v", "2", jpg], check=True)
        print("slide", i + 2, "->", r[0]); fotos.append(jpg); aids.append(r[0])
    return fotos, aids


def bina(texts, seed, used, out="out/car", fotos=None, tema=None):
    """Dua set: 3:4 (templat Shukri) dan 4:5 (Instagram tidak menerima 3:4 melalui bot)."""
    global H
    os.makedirs(out, exist_ok=True); aids = []
    if fotos is None: fotos, aids = gambar(texts[1:4], seed, used, out)
    k = datetime.date.fromisoformat(seed).toordinal(); poses = ["12", "04", "03", "11"]; tajuk = tajuk_kulit(texts[0], tema)
    set_ = []
    for tinggi, akhiran in ((1440, ""), (1350, "-ig")):
        H = tinggi
        slides = [kulit(tajuk, poses[k % 4])] + [slide_gambar(t, f) for t, f in zip(texts[1:4], fotos)] + [slide_pose(texts[4], poses[(k + 1) % 4])]
        paths = []
        for i, s in enumerate(slides, 1):
            p = f"{out}/carousel-{i}{akhiran}.jpg"; s.convert("RGB").save(p, quality=92); paths.append(p)
        set_.append(paths)
    H = 1440
    return set_[0], set_[1], aids, " ".join(tajuk)


# ---------- hantaran ----------
def album_tg(chat, paths, cap):
    media = [{"type": "photo", "media": f"attach://p{i}", **({"caption": cap} if i == 0 else {})} for i in range(len(paths))]
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMediaGroup", data={"chat_id": chat, "media": json.dumps(media)},
                      files={f"p{i}": open(p, "rb") for i, p in enumerate(paths)}, timeout=(10, 300))
    if r.status_code != 200: raise RuntimeError(f"Telegram {r.status_code}: {r.text[:200]}")


def wa(paths, cap, kira):
    import whapi
    for p in paths:  # WhatsApp: semua 5 gambar, tanpa caption
        whapi.post_channel("", p); kira(); time.sleep(4)
    whapi.post_channel(cap); kira()  # caption sebagai mesej berasingan selepas gambar


def tiktok(paths, cap, tajuk):
    import zernio
    acc = zernio.accounts().get("tiktok")
    if not acc: raise RuntimeError("akaun TikTok tiada dalam Zernio")
    media = [{"type": "image", "url": zernio.upload(p)} for p in paths]
    zernio._post({"content": tajuk[:90], "mediaItems": media, "platforms": [{"platform": "tiktok", "accountId": acc}], "publishNow": True,
                  "tiktokSettings": {"media_type": "photo", "photo_cover_index": 0, "description": cap, "privacy_level": "PUBLIC_TO_EVERYONE",
                                     "allow_comment": True, "auto_add_music": True, "content_preview_confirmed": True, "express_consent_given": True}})


def siar(paths, paths_ig, cap, tajuk, kira_wa):
    import fb, instagram, threads
    state = json.load(open("data/state.json"))
    kerja = [("Telegram", lambda: album_tg(os.environ.get("TELEGRAM_CHANNEL", "@kenaliemas"), paths, cap)),
             ("WhatsApp", lambda: wa(paths, cap, kira_wa)),
             ("Facebook", lambda: fb.post_album(cap, paths)),
             ("Instagram", lambda: instagram.post_album(cap, paths_ig)),
             ("Threads", lambda: threads.post_album(state, cap, paths)),
             ("TikTok", lambda: tiktok(paths, cap, tajuk))]
    ok, gagal = [], []
    for nama, fn in kerja:
        try: fn(); ok.append(nama)
        except Exception as e:
            print(nama, "gagal:", str(e)[:200], flush=True); gagal.append(f"{nama} ({str(e)[:120]})")
    return ok, gagal


# ---------- keadaan ----------
def load_state():
    return json.load(open(SF)) if os.path.exists(SF) else {}


def save_state(ubah):
    """Tarik terkini, ubah, commit, push."""
    for _ in range(6):
        subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"])
        st = load_state(); ubah(st); json.dump(st, open(SF, "w"), ensure_ascii=False, indent=2)
        subprocess.run(["git", "add", SF]); subprocess.run(["git", "-c", "user.name=channel-bot", "-c", "user.email=bot@users.noreply.github.com", "commit", "-q", "-m", "carousel: kemas kini keadaan"])
        if subprocess.run(["git", "push", "-q", "origin", "HEAD:main"]).returncode == 0: return True
        time.sleep(5)
    return False


def sasaran(t):
    j = KHAS.get(t.date().isoformat(), datetime.time(12, 9))
    return t.replace(hour=j.hour, minute=j.minute, second=0, microsecond=0)


def pilih_sumber(t, st, ov):
    """(tarikh sumber, 5 ayat, tajuk kulit). Ayat video pagi 2 hari lepas; jika tiada atau sudah dipakai,
    guna tema daripada pustaka overlay (hanya yang tiada "kau"/"aku")."""
    ayat = ov.get("ayat", {}); today = t.date().isoformat()
    s = (t.date() - datetime.timedelta(days=2)).isoformat()
    if today in KHAS and ayat: s = max(ayat)
    if len(ayat.get(s) or []) >= 5 and s not in st.get("sumber", []):
        return s, ayat[s][:5], ov.get("tajuk", {}).get(s)
    lib = [x for x in json.load(open("overlay_lines.json"))[50:]
           if not re.search(r"(kau\b|\baku\b)", " ".join([x["t1"], x["t2"], x["hook"], *x["pts"], x["close"]]), re.I)]
    x = lib[t.date().toordinal() % len(lib)]
    return "tema:" + x["id"], [x["hook"], *x["pts"][:3], x["close"]], [x["t1"], x["t2"]]


def main(mode):
    t = now(); today = t.date().isoformat(); st = load_state()
    if mode == "live":
        if not (-7200 <= (t - sasaran(t)).total_seconds() <= 10200): print("di luar waktu"); return
        if st.get("done") == today: print("sudah disiar hari ini"); return
    subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"])
    sumber, texts, tema = pilih_sumber(t, load_state(), json.load(open("data/overlay_state.json")))
    print("sumber ayat:", sumber)
    paths, paths_ig, aids, tajuk = bina(texts, today, st.get("used", []), tema=tema)
    cap = caption_for(today)
    if mode == "live":
        t = now(); sasar = sasaran(t)
        if t < sasar:
            lapor(f"5 gambar sudah siap, akan disiar pukul {sasar:%H:%M}.")
            if today in KHAS: album_tg(CHAT, paths, cap)  # hari pertama: salinan untuk Shukri lihat dahulu
            time.sleep((sasar - now()).total_seconds())
        subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"])
        if load_state().get("done") == today: return
        # tanda dahulu supaya tidak sekali-kali berganda
        if not save_state(lambda s: s.update(done=today, used=(s.get("used", []) + aids)[-60:], sumber=(s.get("sumber", []) + [sumber])[-60:])):
            lapor("tak dapat simpan keadaan, tidak disiar."); return
    if mode == "test" or today < MULA_AWAM:
        tg("sendMessage", text="UJIAN carousel (anda sahaja yang nampak). Di WhatsApp: 5 gambar dahulu, kemudian caption.")
        album_tg(CHAT, paths, cap); return
    n = [0]
    def kira(): n[0] += 1
    ok, gagal = siar(paths, paths_ig, cap, tajuk, kira)
    bulan = today[:7]
    save_state(lambda s: s.setdefault("wa", {}).update({bulan: s.get("wa", {}).get(bulan, 0) + n[0]}))
    lapor_siar("CAROUSEL", ok, gagal)


if __name__ == "__main__":
    try: main(sys.argv[1] if len(sys.argv) > 1 else "live")
    except Exception as e:
        lapor(f"ralat, tidak disiar: {str(e)[:200]}"); raise
