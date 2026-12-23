"""Mesej bergambar automatik (5:09 petang): satu gambar penuh + aksi Lego Shukri + ayat pendek, caption di bawah.
Ke Telegram, WhatsApp, Facebook, Threads dan Instagram.  Mod: live = ikut jadual; test = ke chat Shukri sahaja.
"""
import io, os, sys, json, time, zipfile, datetime, subprocess, requests
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
import carousel as C, kunci

C.SF = "data/mesej_state.json"
KHAS = {"2026-12-23": datetime.time(23, 30)}  # hari yang masanya lain daripada 17:09

# (ayat putih, ayat emas, pembuka caption, isi caption, aksi Lego)
BANK = [
 ("Mula kecil pun tak apa.", "Yang penting mula.", "masih tunggu duit banyak baru nak mula? 😊", "Tak perlu tergesa-gesa. Mula ikut kemampuan anda, sikit pun sudah cantik.", "A07"),
 ("Gaji masuk,", "asingkan simpanan dulu.", "gaji baru masuk, terus ke mana ya? 🤍", "Asingkan sedikit dahulu, barulah belanja. Hati pun lebih tenang.", "B06"),
 ("Sikit-sikit,", "lama-lama jadi banyak.", "duit syiling pun kalau dikumpul, terasa juga 🤍", "Simpanan pun begitu. Yang penting anda konsisten.", "B10"),
 ("Niat sudah ada.", "Bila nak mula?", "niat tu dah lama simpan ya? 😊", "Langkah kecil hari ini lebih bermakna daripada rancangan yang tertangguh.", "A01"),
 ("Simpanan kecemasan", "jangan dilupakan.", "kalau tiba-tiba perlukan duit, dah sedia? 🤍", "Sediakan sikit-sikit dari sekarang. Semoga anda dijauhkan daripada kesusahan.", "B02"),
 ("Belanja boleh,", "simpan jangan lupa.", "dah raikan diri bulan ini? 😊", "Tak salah gembirakan hati. Cuma sisihkan juga bahagian untuk masa depan anda.", "A02"),
 ("Kenal dulu,", "baru melabur duit.", "jangan cepat percaya janji manis ya 🤍", "Semak dahulu dengan siapa anda berurusan. Tanya sampai anda betul-betul faham.", "B04"),
 ("Konsisten lebih cantik", "daripada banyak sekali.", "semangat di awal saja ke? 😊", "Tetapkan jumlah yang selesa, supaya anda boleh teruskan setiap bulan.", "C10"),
 ("Duit dalam poket", "cepat sangat hilang?", "hujung bulan selalu tertanya-tanya? 🤍", "Cuba catat belanja anda seminggu. Mungkin ada yang boleh dijimatkan.", "D08"),
 ("Simpan untuk", "orang tersayang.", "anda berusaha keras untuk siapa? 🤍", "Sisihkan sedikit untuk mereka juga. Semoga keluarga anda sentiasa dilindungi.", "B08"),
 ("Harga naik turun,", "rancangan tetap jalan.", "tengok harga sikit terus risau? 😊", "Simpan ikut kemampuan dan fikir jangka panjang. Tak perlu kelam-kabut.", "A05"),
 ("Jangan tunggu", "esok yang tak sudah.", "esok, lusa, minggu depan... bila ya? 😊", "Mula hari ini walaupun sedikit. Anda pasti berterima kasih pada diri sendiri.", "C08"),
 ("Tanya dulu,", "tak rugi apa-apa.", "ada soalan tapi segan nak tanya? 😊", "Tanyalah saya. Saya cuba terangkan dengan cara yang mudah untuk anda.", "B05"),
 ("Tujuan jelas,", "simpanan lebih semangat.", "anda simpan untuk apa ya? 🤍", "Haji, pendidikan, rumah atau hari tua. Tulis tujuan anda supaya tak mudah putus asa.", "D05"),
 ("Kurang satu kopi,", "tambah satu simpanan.", "sehari berapa cawan tu? 😊", "Tak perlu berhenti terus. Kurangkan sikit, selebihnya boleh disimpan.", "D01"),
 ("Bonus datang,", "jangan habis semua.", "bonus belum masuk, senarai dah panjang? 😊", "Seronok boleh, tetapi ketepikan bahagian simpanan dahulu ya.", "D10"),
 ("Masa tak menunggu,", "mulakan sekarang.", "rasa baru semalam awal tahun kan? 🤍", "Masa berlalu cepat. Biarlah simpanan anda turut bertambah bersamanya.", "C02"),
 ("Belajar dulu,", "simpan dengan yakin.", "masih keliru nak mula dari mana? 😊", "Fahamkan caranya sedikit demi sedikit. Saya sedia bantu.", "A08"),
 ("Emas bukan jalan", "cepat kaya.", "jangan salah faham ya 🤍", "Harga emas boleh naik dan turun. Simpanlah dengan sabar dan ikut kemampuan anda.", "C05"),
 ("Anak membesar,", "simpanan pun patut.", "baju anak cepat sempit, simpanan dia bagaimana? 🤍", "Mula awal walaupun kecil. Semoga anak-anak kita diberi kemudahan.", "B09"),
 ("Sasaran kecil", "lebih mudah dicapai.", "sasaran besar buat anda penat? 😊", "Pecahkan kepada sasaran bulanan. Raikan setiap satu yang berjaya.", "A10"),
 ("Simpan diam-diam,", "tenang lama-lama.", "tak perlu cerita satu dunia 😊", "Cukup anda tahu simpanan anda sedang bertambah sikit demi sikit.", "A07"),
 ("Jaga duit,", "jaga masa depan.", "duit penat dicari, jangan hilang begitu saja 🤍", "Rancang sebelum belanja. Semoga rezeki anda diberkati.", "D09"),
 ("Hari ini satu langkah,", "esok satu lagi.", "tak perlu lari, jalan pun sampai 😊", "Ambil satu langkah kecil hari ini. Itu pun sudah satu kemajuan.", "C09"),
 ("Sebelum beli,", "tanya perlu atau mahu.", "troli dah penuh tu? 😊", "Berhenti sekejap dan fikir semula. Selalunya ada yang boleh ditangguhkan.", "A05"),
 ("Hari tua kita,", "siapa yang sediakan?", "pernah terfikir belum? 🤍", "Mula sediakan sedikit dari sekarang, supaya hati lebih lapang nanti.", "C06"),
 ("Disiplin itu", "hadiah untuk diri.", "susah sikit, tapi berbaloi 😊", "Tetapkan tarikh simpanan setiap bulan dan cuba jangan tangguh.", "A04"),
 ("Tak perlu banding,", "ikut mampu sendiri.", "tengok orang lain dah jauh ke depan? 🤍", "Setiap orang ada rezeki dan masanya. Fokus pada langkah anda.", "B07"),
 ("Rezeki datang,", "sisihkan sebahagian.", "dapat duit lebih hari ini? 😊", "Syukur dan simpan sedikit. Semoga bertambah lagi rezeki anda.", "B08"),
 ("Nak tahu caranya?", "Jom tengok di bio.", "dah lama perhatikan tapi belum mula? 😊", "Singgah di pautan saya bila anda lapang. Saya sedia bantu.", "A09"),
]


def pilih(tarikh):
    w1, w2, buka, isi, aksi = BANK[(tarikh.toordinal() - datetime.date(2026, 12, 23).toordinal()) % len(BANK)]
    return w1, w2, "\n\n".join([f"Amboi... {buka}", isi, "shukriee.com"]), aksi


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


def latar(seed, used, out="out/mesej"):
    """Latar lain setiap hari: mana-mana klip pustaka yang lulus penapis dan belum dipakai dalam 40 hari lepas."""
    import overlay_lib as LB, overlay_auto as OA
    os.makedirs(out, exist_ok=True); os.makedirs("w", exist_ok=True)
    lib = [x for x in LB.senarai() if "depan" not in x[0].lower() and not LB.muka_dia(x[0])]
    clip = f"{out}/latar.mp4"; r = None
    for excl in (set(used), set(used[-5:])):  # kalau pustaka habis, ulang yang paling lama dahulu
        r = LB.ambil(lib, seed, excl, 3.0, clip, OA._norm_clip)
        if r: break
    if not r: raise RuntimeError("tiada gambar latar yang lulus")
    jpg = f"{out}/latar.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.2", "-i", clip, "-frames:v", "1", "-q:v", "2", jpg], check=True)
    print("latar ->", r[0]); return jpg, r[0]


def lukis(foto, w1, w2, p, H=1440):
    W = 1080
    b = Image.open(foto).convert("RGB"); k = max(W / b.width, H / b.height); b = b.resize((round(b.width * k) + 1, round(b.height * k) + 1), Image.LANCZOS)
    x, y = (b.width - W) // 2, (b.height - H) // 2
    im = ImageEnhance.Brightness(b.crop((x, y, x + W, y + H)).filter(ImageFilter.GaussianBlur(2))).enhance(0.8).convert("RGBA")
    g = Image.new("L", (1, H)); g.putdata([int(225 * max(0, 1 - i / 820)) for i in range(H)])
    s = Image.new("RGBA", (W, H), (8, 6, 4, 0)); s.putalpha(g.resize((W, H))); im.alpha_composite(s)
    d = ImageDraw.Draw(im)
    for saiz in range(120, 75, -4):
        f, a = baris(d, w1, saiz); _, e = baris(d, w2, saiz)
        if len(a) + len(e) <= 4 and all(d.textlength(t, font=f) <= 960 for t in a + e): break
    y = 80 if H >= 1440 else 56
    for t, col in [(t, (255, 255, 255)) for t in a] + [(t, C.GOLD) for t in e]:
        d.text((W / 2 + 3, y + 5), t, font=f, fill=(0, 0, 0), anchor="ma"); d.text((W / 2, y), t, font=f, fill=col, anchor="ma"); y += int(saiz * 1.2)
    py = y + 22; g2 = C.F("archivo-black", 44); n = d.textlength("shukriee.com", font=g2) + 76
    d.rounded_rectangle([(W - n) / 2, py, (W + n) / 2, py + 80], 40, fill=(20, 16, 16), outline=C.GOLD, width=5); d.text((W / 2, py + 41), "shukriee.com", font=g2, fill=(255, 255, 255), anchor="mm")
    k = min((H - (py + 80 + 36) - 24) / p.height, (W - 80) / p.width); p = p.resize((int(p.width * k), int(p.height * k)), Image.LANCZOS)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sh.paste((0, 0, 0, 130), ((W - p.width) // 2 + 10, H - 24 - p.height + 14), p.split()[3]); im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    im.alpha_composite(p, ((W - p.width) // 2, H - 24 - p.height))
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
    w1, w2, cap, aksi = pilih(t.date())
    foto, aid = latar(today + "-mesej", C.load_state().get("used", []))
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
    if C.load_state().get("done") == today: return
    # tanda dahulu supaya tidak sekali-kali berganda
    if not C.save_state(lambda s: s.update(done=today, used=(s.get("used", []) + [aid])[-40:])):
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
