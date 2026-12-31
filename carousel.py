"""Carousel automatik 12:09 MYT: 5 gambar daripada set ayat Shukri (data/carousel_ayat.json), ikut turutan, pusing semula bila habis.
Mod:  live = ikut jadual (sebelum MULA_AWAM dihantar ke chat Shukri sahaja).   test = hantar ke chat Shukri sekarang.
"""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import html, itertools, os, re, sys, json, time, random, datetime, subprocess, requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter

MYT = datetime.timezone(datetime.timedelta(hours=8)); SF = "data/carousel_state.json"; AYAT = "data/carousel_ayat.json"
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
    ralat = "⚠️ " if "tidak disiar" in msg else ""
    if ralat:
        try: save_state(lambda s: s.update(gagal=now().date().isoformat()))
        except Exception as e: print("tanda gagal tak disimpan", type(e).__name__)
    try: tg("sendMessage", text=ralat + "Carousel: " + msg)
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
    today = now().date().isoformat()
    kumpulan.PULIH = not gagal and load_state().get("gagal") == today  # pernah gagal hari ini, sekarang berjaya
    try:
        if gagal or not ok or kumpulan.PULIH:  # berjaya biasa: senyap (diminta Shukri 1 Jan 2027)
            tg("sendMessage", text=teks, parse_mode="HTML")
    except Exception as e: print("lapor gagal", type(e).__name__)
    finally: kumpulan.PULIH = False
    if gagal: save_state(lambda s: s.update(gagal=today))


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


def bahagi(d, ayat, font, k):
    """Pecah ayat kepada k baris yang paling seimbang. Pulang (lebar paling panjang, baris)."""
    ws = ayat.split(); k = min(k, len(ws)); terbaik = None
    for potong in itertools.combinations(range(1, len(ws)), k - 1):
        baris = [" ".join(ws[a:b]) for a, b in zip((0,) + potong, potong + (len(ws),))]
        w = max(d.textlength(x, font=font) for x in baris)
        nilai = (any(" " not in x for x in baris), w)  # elak baris satu perkataan jika boleh
        if terbaik is None or nilai < terbaik[0]: terbaik = (nilai, w, baris)
    return terbaik[1], terbaik[2]


def tajuk_besar(d, ayat, skala=1.0):
    """Tajuk slaid isi: 2 baris (3 atau 4 jika terlalu panjang), saiz paling besar yang muat."""
    for k, min_saiz in ((2, 88), (3, 80), (4, 56)):
        for size in range(int(116 * skala), int(min_saiz * min(skala, 1)) - 1, -4):
            f = F("anton", size); w, baris = bahagi(d, ayat.upper(), f, k)
            if w <= 920: return f, size, baris
    raise RuntimeError("ayat terlalu panjang untuk dimuatkan")


def blok(im, s, skala=1.0):
    """Kotak gelap: (AMBOI...), tajuk besar (baris akhir cyan), ayat kecil, butang CTA; kemudian pil shukriee.com."""
    d = ImageDraw.Draw(im); f, size, baris = tajuk_besar(d, s["kepala"], skala)
    rows = ([(s["pra"].upper(), GOLD)] if s.get("pra") else []) + [(x, CY if i == len(baris) - 1 else GOLD) for i, x in enumerate(baris)]
    g = ImageFont.truetype("fonts/rubik-latin-800-normal.woff", 50); sub = []
    for x in s["sub"]:
        sub += [x] if d.textlength(x, font=g) <= 920 else bahagi(d, x, g, 2)[1]
    cta = s.get("cta"); lh = int(size * 1.25); top = 40; hh = lh * len(rows) + 66 * len(sub) + (116 if cta else 0) + 78
    o = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(o).rounded_rectangle([48, top, W - 48, top + hh], 40, fill=(24, 6, 8, 200)); im.alpha_composite(o); d = ImageDraw.Draw(im)
    y = top + 28
    for teks, warna in rows:
        d.text(((W - d.textlength(teks, font=f)) / 2, y), teks, font=f, fill=warna, stroke_width=4, stroke_fill=(45, 0, 6)); y += lh
    y += 14
    for x in sub:
        d.text((W / 2, y), x, font=g, fill=WH, anchor="ma", stroke_width=2, stroke_fill=(45, 0, 6)); y += 66
    if cta:
        k = F("anton", 56); n = d.textlength(cta, font=k) + 90
        d.rounded_rectangle([(W - n) / 2, y + 18, (W + n) / 2, y + 112], 24, fill=(190, 20, 32), outline=GOLD, width=5); d.text((W / 2, y + 65), cta, font=k, fill=WH, anchor="mm")
    py = top + hh + 18; p = F("archivo-black", 46); t = "shukriee.com"; n = d.textlength(t, font=p) + 80
    d.rounded_rectangle([(W - n) / 2, py, (W + n) / 2, py + 82], 41, fill=(20, 16, 16), outline=GOLD, width=5); d.text((W / 2, py + 42), t, font=p, fill=WH, anchor="mm")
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


def susun_slaid(s, ruang):
    """Blok teks pada latar; kecilkan sedikit hanya jika ruang gambar tinggal kurang daripada `ruang`."""
    for skala in (1.0, 0.85, 0.72, 0.62):
        im = bg(); bawah = blok(im, s, skala)
        if H - bawah >= ruang: break
    return im, bawah


def slide_pose(s, nama):
    im, bawah = susun_slaid(s, 440); pose(im, nama, bawah + 26); return im


def slide_gambar(s, foto, fx=0.5):
    im, bawah = susun_slaid(s, 500); top = bawah + 30; h = H - top
    p = Image.open(foto).convert("RGB"); k = max(W / p.width, h / p.height); p = p.resize((round(p.width * k) + 1, round(p.height * k) + 1), Image.LANCZOS)
    x, y = int((p.width - W) * fx), int((p.height - h) * 0.5); im.paste(p.crop((x, y, x + W, y + h)), (0, top))
    ImageDraw.Draw(im).line([(0, top), (W, top)], fill=GOLD, width=6); return im


def tajuk_kulit(tajuk):
    """Baris putih (boleh lebih satu) + satu label gold. Saiz tulisan tetap; tajuk panjang tambah baris."""
    d = ImageDraw.Draw(Image.new("RGB", (1, 1))); ws = tajuk.upper().split(); putih, emas = F("anton", 104), F("anton", 88)
    for k in (2, 3, 4):
        calon = []
        for potong in itertools.combinations(range(1, len(ws)), k - 1):
            b = [" ".join(ws[i:j]) for i, j in zip((0,) + potong, potong + (len(ws),))]
            atas = max(d.textlength(x, font=putih) for x in b[:-1]); bawah = d.textlength(b[-1], font=emas)
            if atas <= 880 and bawah <= 700: calon.append((max(atas, bawah), b))
        if calon: return min(calon)[1]
    raise RuntimeError("tajuk terlalu panjang")


def kulit(tajuk, nama):
    """Templat thumbnail Shukri: baris putih Anton 104, label gold Anton 88, pil hitam, gambar aksi di bawah."""
    *atasan, b = tajuk; im = bg(); d = ImageDraw.Draw(im); atas = 72 if H >= 1440 else 56
    f = F("anton", 104)
    for i, a in enumerate(atasan):
        x0, y0, x1, y1 = d.textbbox((0, 0), a, font=f)
        xa, ya = (W - (x1 - x0)) / 2 - x0, atas + i * 128 - y0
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
    l = l.rotate(2, expand=True, resample=Image.BICUBIC); ly = atas + (len(atasan) - 1) * 128 + (y1 - y0) + 20 - 12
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


def foto_tetap(senarai, out):
    """Gambar stok yang ditetapkan untuk set tertentu: [id mixkit, saat, kedudukan mendatar]."""
    import overlay_lib as LB
    fotos = []
    for i, (kod, saat, _) in enumerate(senarai):
        clip, jpg = f"{out}/k{i}.mp4", f"{out}/g{i}.jpg"; LB._mixkit(f"mixkit-{kod}.mp4", clip)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(saat), "-i", clip, "-frames:v", "1", "-q:v", "2", jpg], check=True)
        fotos.append(jpg)
    return fotos


def bina(set_ayat, seed, used, out="out/car", g=0):
    """Dua set: 3:4 (templat Shukri) dan 4:5 (Instagram tidak menerima 3:4 melalui bot)."""
    global H
    os.makedirs(out, exist_ok=True); isi = set_ayat["isi"]; aids, fx = [], [0.5] * 3
    if set_ayat.get("foto") and not g:
        fotos = foto_tetap(set_ayat["foto"], out); fx = [x[2] for x in set_ayat["foto"]]
    else:
        fotos, aids = gambar([" ".join([s["kepala"], *s["sub"]]) for s in isi[:3]], f"{seed}-{g}" if g else seed, used, out)
    k = datetime.date.fromisoformat(seed).toordinal(); poses = ["12", "04", "03", "11"]
    p1, p2 = set_ayat.get("pose") or (poses[k % 4], poses[(k + 1) % 4])
    tajuk = tajuk_kulit(set_ayat["tajuk"]); dua = []
    for tinggi, akhiran in ((1440, ""), (1350, "-ig")):
        H = tinggi
        slides = [kulit(tajuk, p1)] + [slide_gambar(s, f, x) for s, f, x in zip(isi[:3], fotos, fx)] + [slide_pose(isi[3], p2)]
        paths = []
        for i, s in enumerate(slides, 1):
            p = f"{out}/carousel-{i}{akhiran}.jpg"; s.convert("RGB").save(p, quality=92); paths.append(p)
        dua.append(paths)
    H = 1440
    return dua[0], dua[1], aids, set_ayat["tajuk"]


# ---------- hantaran ----------
def album_tg(chat, paths, cap):
    from tag import tag
    saluran = str(chat) == os.environ.get("TELEGRAM_CHANNEL", "@kenaliemas")
    cap = tag(cap, "tl" if saluran else "fbs")  # Kenali Emas: /tl; chat lain: /fbs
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


def ikut_arahan(set_ayat, u):
    """Set ayat dengan perubahan yang Shukri minta pada pratonton (untuk hari ini sahaja)."""
    s = json.loads(json.dumps(set_ayat))
    if u.get("tajuk"): s["tajuk"] = u["tajuk"]
    for no, baris in (u.get("ayat") or {}).items():
        i = int(no) - 2
        if 0 <= i < len(s["isi"]) and baris:
            s["isi"][i].update(kepala=baris[0], sub=baris[1:]); s["isi"][i].pop("pra", None); s.pop("foto", None)
    return s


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


def pilih_set(st):
    """Set ayat seterusnya ikut turutan; pusing semula bila habis."""
    semua = json.load(open(AYAT)); return semua[st.get("n", 0) % len(semua)]


def main(mode):
    # "test" atau "test-6" (set nombor 6): hantar ke chat Shukri sahaja. Apa-apa selain ini dan "live" tidak dijalankan.
    if mode != "live" and mode != "test" and not mode.startswith("test-"): raise SystemExit("mod tidak dikenali")
    t = now(); today = t.date().isoformat(); st = load_state()
    if mode == "live":
        if not (-7200 <= (t - sasaran(t)).total_seconds() <= 10200): print("di luar waktu"); return
        if st.get("done") == today: print("sudah disiar hari ini"); return
    subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"])
    st = load_state(); ayat = pilih_set(st)
    if mode.startswith("test-"):
        with open(AYAT, encoding="utf-8") as f: ayat = next(x for x in json.load(f) if x["no"] == int(mode[5:]))
    print("set ayat:", ayat["no"])
    if mode == "live":
        import pratonton
        def buat(u):
            paths, paths_ig, aids, tajuk = bina(ikut_arahan(ayat, u), today, st.get("used", []), g=u.get("g", 0))
            return paths, paths_ig, aids, tajuk, u.get("caption") or caption_for(today)
        hasil, batal = pratonton.tunggu("car", sasaran(t), buat, lambda h: album_tg(CHAT, h[0], h[4]), lapor)
        paths, paths_ig, aids, tajuk, cap = hasil
        subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"])
        if load_state().get("done") == today: return
        if batal:
            save_state(lambda s: s.update(done=today)); lapor("dibatalkan untuk hari ini. Set ini digunakan esok."); return
        # tanda dahulu supaya tidak sekali-kali berganda
        if not save_state(lambda s: s.update(done=today, used=(s.get("used", []) + aids)[-60:], n=s.get("n", 0) + 1)):
            lapor("tak dapat simpan keadaan, tidak disiar."); return
    else:
        paths, paths_ig, aids, tajuk = bina(ayat, today, st.get("used", []))
        cap = caption_for(today)
    if mode != "live" or today < MULA_AWAM:
        tg("sendMessage", text="UJIAN carousel (anda sahaja yang nampak). Di WhatsApp: 5 gambar dahulu, kemudian caption.")
        import pratonton
        album_tg(CHAT, paths, cap); pratonton.panel("car", today, sasaran(t)); return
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
