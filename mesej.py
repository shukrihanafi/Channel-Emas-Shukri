"""Mesej bergambar automatik (5:09 petang): satu gambar penuh + aksi Lego Shukri + ayat pendek, caption di bawah.
Ke Telegram, WhatsApp, Facebook, Threads dan Instagram.  Mod: live = ikut jadual; test = ke chat Shukri sahaja.
"""
import io, os, re, sys, json, time, zipfile, datetime, subprocess, requests
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
import carousel as C, kunci

C.SF = "data/mesej_state.json"
KHAS = {"2026-12-23": datetime.time(23, 30)}  # hari yang masanya lain daripada 17:09

# 100 ayat Shukri (data/mesej_ayat.json): [ayat putih, soalan emas]. Selepas 100 siaran, mula semula daripada nombor 1.
# data/mesej_rupa.json: latar dan aksi Lego tetap bagi setiap ayat [sumber, nama, aksi].
AYAT, RUPA = "data/mesej_ayat.json", "data/mesej_rupa.json"

# caption: tidak menyalin ayat dalam gambar; mula "Amboi...", tamat shukriee.com
CAPTION = [
    ("Amboi... yang ini untuk kita fikirkan sama-sama 🤍", "Luangkan masa sekejap ya. Semoga urusan anda dipermudahkan."),
    ("Amboi... anda rasa macam mana? 😊", "Kongsikan pendapat anda. Saya suka mendengarnya."),
    ("Amboi... singgah sekejap ya 🤍", "Sesibuk mana pun, jangan lupa jaga diri dan simpanan anda."),
    ("Amboi... peringatan manis untuk petang ini 😊", "Mula ikut kemampuan anda, tak perlu tergesa-gesa."),
    ("Amboi... kalau bukan sekarang, bila lagi ya? 🌷", "Langkah kecil hari ini sangat bermakna."),
    ("Amboi... ada yang terasa tak? 😊", "Tak apa, kita perbaiki sikit demi sedikit. Saya sedia bantu."),
    ("Amboi... simpan dulu pesanan ini ya 🤍", "Mana tahu berguna nanti. Kongsikan juga dengan orang tersayang."),
]


def pilih(n):
    ayat = json.load(open(AYAT, encoding="utf-8"))
    w1, w2 = ayat[n % len(ayat)]
    buka, isi = CAPTION[n % len(CAPTION)]
    return w1, w2, "\n\n".join([buka, isi, "shukriee.com"]), json.load(open(RUPA))[n % len(ayat)][2]


def lego(aksi):
    z = zipfile.ZipFile(io.BytesIO(kunci.buka(open("data/lego.enc", "rb").read())))
    p = Image.open(io.BytesIO(z.read(f"{aksi}.png"))).convert("RGBA")
    return p.crop(p.getbbox())


def baris(d, teks, saiz, maxw=960):
    """Pecah baris seimbang: lebar paling sempit yang masih beri bilangan baris sama (elak satu perkataan tinggal sendiri)."""
    f = C.F("lilita-one", saiz)

    def pecah(lebar):
        out = [""]
        for w in teks.split():
            cuba = (out[-1] + " " + w).strip()
            if out[-1] and d.textlength(cuba, font=f) > lebar: out.append(w)
            else: out[-1] = cuba
        return out

    out = pecah(maxw)
    for lebar in range(maxw - 20, 200, -20):
        cuba = pecah(lebar)
        if len(cuba) > len(out): break
        out = cuba
    return f, out


def latar(n, out="out/mesej"):
    """Latar tetap ikut nombor ayat: 30 pertama jongkong/dinar dari broll-library, selebihnya klip stok Mixkit."""
    import overlay_lib as LB
    os.makedirs(out, exist_ok=True); os.makedirs("w", exist_ok=True)
    rupa = json.load(open(RUPA)); n %= len(rupa); jpg = f"{out}/latar.jpg"
    for k in (n, (n + 1) % 30, (n + 2) % 30):  # jika satu gagal dimuat turun, guna gambar emas lain
        sumber, nama = rupa[k][:2]
        try:
            if sumber == "mixkit":
                p = "w/latar.mp4"; LB._mixkit(f"mixkit-{nama}.mp4", p)
            else:
                import gdown
                nama_fail, fid = next(x for x in LB.senarai() if x[0].rsplit(".", 1)[0] == nama)
                p = "w/latar" + os.path.splitext(nama_fail)[1].lower()
                if not gdown.download(id=fid, output=p, quiet=True): raise RuntimeError("muat turun gagal")
            masa = [] if p.endswith((".jpg", ".jpeg", ".png")) else ["-ss", "1.2"]
            subprocess.run(["ffmpeg", "-v", "error", "-y", *masa, "-i", p, "-frames:v", "1", "-q:v", "2", jpg], check=True)
            os.remove(p); print("latar ->", sumber, nama); return jpg
        except Exception as e:
            print("latar gagal:", nama, str(e)[:100])
    raise RuntimeError("gambar latar tak dapat dimuat turun")


def lukis(foto, w1, w2, p, H=1440):
    W = 1080
    b = Image.open(foto).convert("RGB"); k = max(W / b.width, H / b.height); b = b.resize((round(b.width * k) + 1, round(b.height * k) + 1), Image.LANCZOS)
    x, y = (b.width - W) // 2, (b.height - H) // 2
    im = ImageEnhance.Brightness(b.crop((x, y, x + W, y + H)).filter(ImageFilter.GaussianBlur(1))).enhance(0.92).convert("RGBA")
    d = ImageDraw.Draw(im)
    # format tetap: "Amboi..." / ayat / soalan?  Saiz seragam 74, dikecilkan hanya jika ayat panjang.
    tinggi = 650 if H >= 1440 else 590  # had blok ayat, selebihnya untuk aksi Lego
    isi = w1.removeprefix("Amboi...").strip()
    for saiz in range(74, 51, -2):
        f, a = baris(d, isi, saiz, 940); _, e = baris(d, w2, saiz, 940)
        lh, jarak = int(saiz * 1.22), int(saiz * 0.42)
        if len(a) <= 4 and len(e) <= 2 and lh * (1 + len(a) + len(e)) + 2 * jarak <= tinggi and all(d.textlength(t, font=f) <= 940 for t in a + e): break
    y = 76 if H >= 1440 else 54
    bawah = y + lh * (1 + len(a) + len(e)) + 2 * jarak + 110  # hujung pil shukriee.com
    g = Image.new("L", (1, H)); g.putdata([int(178 * max(0, min(1, (bawah + 130 - i) / 190))) for i in range(H)])
    t_ = Image.new("RGBA", (W, H), (8, 6, 4, 0)); t_.putalpha(g.resize((W, H))); im.alpha_composite(t_); d = ImageDraw.Draw(im)
    for kump, col in ((["Amboi..."], (255, 255, 255)), (a, (255, 255, 255)), (e, C.GOLD)):
        for t in kump:
            d.text((W / 2 + 3, y + 5), t, font=f, fill=(0, 0, 0), anchor="ma"); d.text((W / 2, y), t, font=f, fill=col, anchor="ma"); y += lh
        y += jarak
    y -= jarak
    py = y + 22; g2 = C.F("archivo-black", 44); n = d.textlength("shukriee.com", font=g2) + 76
    d.rounded_rectangle([(W - n) / 2, py, (W + n) / 2, py + 80], 40, fill=(20, 16, 16), outline=C.GOLD, width=5); d.text((W / 2, py + 41), "shukriee.com", font=g2, fill=(255, 255, 255), anchor="mm")
    k = min(min(H - (py + 80 + 30) - 20, 700) / p.height, (W - 80) / p.width); p = p.resize((int(p.width * k), int(p.height * k)), Image.LANCZOS)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sh.paste((0, 0, 0, 130), ((W - p.width) // 2 + 10, H - 20 - p.height + 14), p.split()[3]); im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    im.alpha_composite(p, ((W - p.width) // 2, H - 20 - p.height))
    return im.convert("RGB")


def sasaran(t):
    j = KHAS.get(t.date().isoformat(), datetime.time(17, 9))
    return t.replace(hour=j.hour, minute=j.minute, second=0, microsecond=0)


def siar(path, path_ig, cap, kira):
    import fb, instagram, threads, whapi
    state = json.load(open("data/state.json"))

    def telegram():
        r = requests.post(f"https://api.telegram.org/bot{C.TOKEN}/sendPhoto", data={"chat_id": os.environ.get("TELEGRAM_CHANNEL", "@kenaliemas"), "caption": cap},
                          files={"photo": open(path, "rb")}, timeout=(10, 300))
        if r.status_code != 200: raise RuntimeError(f"Telegram {r.status_code}: {r.text[:200]}")

    def wa(): whapi.post_channel(cap, path); kira()

    ok, gagal = [], []
    for nama, fn in [("Telegram", telegram), ("WhatsApp", wa), ("Facebook", lambda: fb.post(cap, path)),
                     ("Instagram", lambda: instagram.post(cap, path_ig)), ("Threads", lambda: threads.post(state, cap, path))]:
        try: fn(); ok.append(nama)
        except Exception as e:
            print(nama, "gagal:", str(e)[:200], flush=True); gagal.append(f"{nama} ({str(e)[:120]})")
    return ok, gagal


def pull(): subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"])


def lapor(msg):
    print(msg, flush=True)
    try: C.tg("sendMessage", text="Mesej bergambar: " + msg)
    except Exception as e: print("lapor gagal", type(e).__name__)


def main(mode):
    t = C.now(); today = t.date().isoformat(); sasar = sasaran(t)
    if mode == "live":
        if not (-7200 <= (t - sasar).total_seconds() <= 10200): print("di luar waktu"); return
        if C.load_state().get("done") == today: print("sudah disiar hari ini"); return
    pull()
    if mode == "live" and C.load_state().get("tahan"): print("ditahan: menunggu kelulusan Shukri"); return
    n = C.load_state().get("n", 0)  # siaran ke berapa (0 = ayat nombor 1)
    w1, w2, cap, aksi = pilih(n)
    print("ayat nombor", n % 100 + 1)
    foto = latar(n)
    p = lego(aksi)
    path, path_ig = "out/mesej/mesej.jpg", "out/mesej/mesej-45.jpg"
    lukis(foto, w1, w2, p).save(path, quality=92); lukis(foto, w1, w2, p, 1350).save(path_ig, quality=92)

    def pratonton(nota):
        C.tg("sendMessage", text=nota); r = C.tg("sendPhoto", files={"photo": open(path, "rb")}, caption=cap)
        if r.status_code != 200: raise RuntimeError(f"Telegram {r.status_code}: {r.text[:200]}")

    if mode != "live":
        pratonton("UJIAN mesej bergambar (anda sahaja yang nampak)."); return
    if C.now() < sasar:
        if today in KHAS: pratonton(f"Mesej bergambar sudah siap, akan disiar pukul {sasar:%H:%M}. Ini salinannya.")
        time.sleep(max(0, (sasar - C.now()).total_seconds()))
    pull()
    if C.load_state().get("done") == today or C.load_state().get("tahan"): return
    # tanda dahulu supaya tidak sekali-kali berganda
    if not C.save_state(lambda s: s.update(done=today, n=n + 1)):
        lapor("tak dapat simpan keadaan, tidak disiar."); return
    n = [0]
    ok, gagal = siar(path, path_ig, cap, lambda: n.__setitem__(0, n[0] + 1))
    bulan = today[:7]
    C.save_state(lambda s: s.setdefault("wa", {}).update({bulan: s.get("wa", {}).get(bulan, 0) + n[0]}))
    lapor("sudah disiar ke " + (", ".join(ok) or "(tiada)") + (". GAGAL: " + "; ".join(gagal) if gagal else "."))


if __name__ == "__main__":
    try: main(sys.argv[1] if len(sys.argv) > 1 else "live")
    except Exception as e:
        lapor(f"ralat, tidak disiar: {str(e)[:200]}"); raise
