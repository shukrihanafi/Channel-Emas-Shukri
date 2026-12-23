"""Carousel automatik 12:09 MYT: 5 gambar daripada 5 ayat video overlay PAGI dua hari sebelumnya.
Mod:  live = ikut jadual (sebelum MULA_AWAM dihantar ke chat Shukri sahaja).   test = hantar ke chat Shukri sekarang.
"""
import os, re, sys, json, time, random, datetime, subprocess, requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter

MYT = datetime.timezone(datetime.timedelta(hours=8)); SF = "data/carousel_state.json"
MULA_AWAM = "2026-12-28"  # sebelum tarikh ini: ujian kepada Shukri sahaja
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", ""); CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
W, H = 1080, 1350; GOLD = (255, 200, 53); CY = (90, 225, 255); WH = (255, 255, 255)

# caption: tidak menyalin ayat dalam gambar; mula "Amboi...", tamat shukriee.com
CAPTION = [
    ["Amboi... jangan skip, leret sampai habis 👀", "Kadang benda ringkas macam ni yang kita selalu lupa.", "Fikirkan sekejap."],
    ["Amboi... duit sendiri dah check belum? 💭", "Sibuk macam mana pun, simpanan jangan diabaikan.", "Mula sikit pun tak apa."],
    ["Amboi... yang ni kau setuju tak? 🤔", "Tengok satu-satu, baru fikir langkah kau.", "Jangan tunggu lama."],
    ["Amboi... masih nak tangguh lagi? 😅", "Esok lusa belum tentu makin senang.", "Simpan slide ni, baca balik nanti."],
    ["Amboi... ramai scroll je, kau jangan 👀", "Ada benda kena ambil tahu.", "Kongsi dengan orang yang kau sayang."],
    ["Amboi... kalau bukan sekarang, bila lagi? ⏳", "Tak payah tunggu banyak.", "Yang penting mula."],
]


def now(): return datetime.datetime.now(MYT)


def tg(method, files=None, **kw):
    return requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", data={"chat_id": CHAT, **kw}, files=files, timeout=(10, 300))


def lapor(msg):
    print(msg, flush=True)
    try: tg("sendMessage", text="Carousel: " + msg)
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


def gambar(seed, used, out):
    """3 gambar daripada broll-library / Mixkit / Pixabay yang sudah disemak (penapis sama seperti video overlay)."""
    import overlay_lib as LB, overlay_auto as OA
    os.makedirs("w", exist_ok=True)
    lib = [x for x in LB.senarai() if "depan" not in x[0].lower() and not LB.muka_dia(x[0])]
    broll = [x for x in lib if not LB.stok(x[0])]; stok = [x for x in lib if LB.stok(x[0])]
    fotos, aids = [], []
    for i, utama in enumerate((broll, stok, broll)):
        clip = f"{out}/k{i}.mp4"; lain = stok if utama is broll else broll; r = None
        for senarai, excl in ((utama, set(used) | set(aids)), (lain, set(used) | set(aids)), (lib, set(aids))):
            r = LB.ambil(senarai, f"{seed}-{i}", excl, 3.0, clip, OA._norm_clip)
            if r: break
        if not r: raise RuntimeError("gambar lulus tak cukup")
        jpg = f"{out}/g{i}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.2", "-i", clip, "-frames:v", "1", "-q:v", "2", jpg], check=True)
        fotos.append(jpg); aids.append(r[0])
    return fotos, aids


def bina(texts, seed, used, out="out/car", fotos=None):
    os.makedirs(out, exist_ok=True); aids = []
    if fotos is None: fotos, aids = gambar(seed, used, out)
    k = datetime.date.fromisoformat(seed).toordinal(); poses = ["12", "04", "03", "11"]
    slides = [slide_pose(texts[0], poses[k % 4])] + [slide_gambar(t, f) for t, f in zip(texts[1:4], fotos)] + [slide_pose(texts[4], poses[(k + 1) % 4])]
    paths = []
    for i, s in enumerate(slides, 1):
        p = f"{out}/carousel-{i}.jpg"; s.convert("RGB").save(p, quality=92); paths.append(p)
    return paths, aids


# ---------- hantaran ----------
def album_tg(chat, paths, cap):
    media = [{"type": "photo", "media": f"attach://p{i}", **({"caption": cap} if i == 0 else {})} for i in range(len(paths))]
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMediaGroup", data={"chat_id": chat, "media": json.dumps(media)},
                      files={f"p{i}": open(p, "rb") for i, p in enumerate(paths)}, timeout=(10, 300))
    if r.status_code != 200: raise RuntimeError(f"Telegram {r.status_code}: {r.text[:200]}")


def wa(paths, cap, kira):
    import whapi
    for p in paths[1:4]:  # WhatsApp: 3 gambar isi sahaja, tanpa caption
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


def siar(paths, cap, tajuk, kira_wa):
    import fb, instagram, threads
    state = json.load(open("data/state.json"))
    kerja = [("Telegram", lambda: album_tg(os.environ.get("TELEGRAM_CHANNEL", "@kenaliemas"), paths, cap)),
             ("WhatsApp", lambda: wa(paths, cap, kira_wa)),
             ("Facebook", lambda: fb.post_album(cap, paths)),
             ("Instagram", lambda: instagram.post_album(cap, paths)),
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
        subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"])
        st = load_state(); ubah(st); json.dump(st, open(SF, "w"), ensure_ascii=False, indent=2)
        subprocess.run(["git", "add", SF]); subprocess.run(["git", "-c", "user.name=channel-bot", "-c", "user.email=bot@users.noreply.github.com", "commit", "-q", "-m", "carousel: kemas kini keadaan"])
        if subprocess.run(["git", "push", "-q", "origin", "HEAD:main"]).returncode == 0: return True
        time.sleep(5)
    return False


def main(mode):
    t = now(); today = t.date().isoformat(); st = load_state()
    if mode == "live":
        if not (datetime.time(11, 0) <= t.time() <= datetime.time(15, 0)): print("di luar waktu"); return
        if st.get("done") == today: print("sudah disiar hari ini"); return
    subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"])
    ayat = json.load(open("data/overlay_state.json")).get("ayat", {})
    sumber = (t.date() - datetime.timedelta(days=2)).isoformat()
    if mode == "test" and sumber not in ayat and ayat: sumber = max(ayat)
    texts = ayat.get(sumber)
    if not texts or len(texts) < 5:
        if mode == "live": save_state(lambda s: s.update(done=today))
        lapor(f"tiada video pagi pada {sumber[8:]}/{sumber[5:7]}, jadi tiada carousel hari ini."); return
    paths, aids = bina(texts, today, st.get("used", []))
    cap = caption_for(today); tajuk = re.sub(r"\*", "", texts[0])
    if mode == "live":
        t = now(); sasar = t.replace(hour=12, minute=9, second=0, microsecond=0)
        if t < sasar: time.sleep((sasar - t).total_seconds())
        subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"])
        if load_state().get("done") == today: return
        # tanda dahulu supaya tidak sekali-kali berganda
        if not save_state(lambda s: s.update(done=today, used=(s.get("used", []) + aids)[-60:])):
            lapor("tak dapat simpan keadaan, tidak disiar."); return
    if mode == "test" or today < MULA_AWAM:
        tg("sendMessage", text="UJIAN carousel (anda sahaja yang nampak). Nanti di WhatsApp: gambar 2, 3, 4 dahulu, kemudian caption.")
        album_tg(CHAT, paths, cap); return
    n = [0]
    def kira(): n[0] += 1
    ok, gagal = siar(paths, cap, tajuk, kira)
    bulan = today[:7]
    save_state(lambda s: s.setdefault("wa", {}).update({bulan: s.get("wa", {}).get(bulan, 0) + n[0]}))
    lapor("sudah disiar ke " + (", ".join(ok) or "(tiada)") + (". GAGAL: " + "; ".join(gagal) if gagal else "."))


if __name__ == "__main__":
    try: main(sys.argv[1] if len(sys.argv) > 1 else "live")
    except Exception as e:
        lapor(f"ralat, tidak disiar: {str(e)[:200]}"); raise
