"""Laluan B: pek 5 skrip mingguan (3 evergreen, 1 semasa, 1 uji) ditulis oleh AI, dihantar ke Telegram untuk Shukri baca.
Tiada siaran automatik. Skrip berita tidak pernah auto post.
Guna: python skrip_minggu.py [sample|sebenar]"""
import os, sys, re, json, html, datetime, requests
import xml.etree.ElementTree as ET

MODEL = os.getenv("SKRIP_MODEL", "claude-sonnet-5-5")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN"); KEY = os.getenv("ANTHROPIC_API_KEY")
UA = {"User-Agent": "Mozilla/5.0 (compatible; ChannelEmasBot/1.0)"}
KATA = ("emas", "gold", "gaji", "duit", "simpan", "ringgit", "asb", "dividen", "scam", "penipuan", "pelaburan", "kos sara hidup", "bonus",
        "inflasi", "faedah", "opr", "epf", "kwsp", "hutang", "bank negara", "harga barang", "minyak", "zakat", "cukai", "subsidi", "bantuan", "sara hidup")
RSS = [
    ("Google Trends MY", "https://trends.google.com/trending/rss?geo=MY"),
    ("Berita Harian", "https://www.bharian.com.my/rss/latest"),
    ("Harian Metro", "https://www.hmetro.com.my/utama.xml"),
    ("Astro Awani", "https://www.astroawani.com/rss/latest/public"),
    ("Bernama", "https://www.bernama.com/bm/rss/news.php?cat=business"),
    ("Malaysiakini BM", "https://www.malaysiakini.com/rss/ms/news"),
]
REDDIT = ("Reddit Malaysia", "https://www.reddit.com/r/malaysia/top.json?t=week&limit=40")
MYT = datetime.timezone(datetime.timedelta(hours=8))


def ambil_rss(nama, url):
    out = []
    try:
        r = requests.get(url, headers=UA, timeout=20); r.raise_for_status()
        root = ET.fromstring(r.content.strip())
        for it in root.iter("item"):
            t = html.unescape((it.findtext("title") or "").strip()); l = (it.findtext("link") or "").strip()
            if t: out.append({"sumber": nama, "tajuk": t, "pautan": l})
    except Exception as e:
        print("sumber gagal:", nama, type(e).__name__, str(e)[:60])
    return out


def ambil_reddit():
    out = []
    try:
        r = requests.get(REDDIT[1], headers=UA, timeout=20); r.raise_for_status()
        for c in r.json()["data"]["children"]:
            d = c["data"]; out.append({"sumber": REDDIT[0], "tajuk": d["title"], "pautan": "https://reddit.com" + d["permalink"]})
    except Exception as e:
        print("sumber gagal: Reddit", type(e).__name__, str(e)[:60])
    return out


def kumpul():
    semua = []
    for n, u in RSS: semua += ambil_rss(n, u)
    ada = [x for x in semua if any(k in x["tajuk"].lower() for k in KATA)]
    # Google Trends tiada kata kunci wajib: simpan semua (isyarat topik panas), tapi hadkan
    gt = [x for x in semua if x["sumber"] == "Google Trends MY"][:15]
    gabung = {x["tajuk"]: x for x in ada + gt}
    return list(gabung.values())[:60], len(semua)


def laporan_isyarat():
    """Tema kuat dan video sendiri yang melonjak, daripada laporan_state.json."""
    try:
        st = json.load(open("laporan_state.json", encoding="utf-8"))
    except Exception:
        return "", ""
    tb = (st.get("tema_berat") or {}).get("berat", {})
    atas = sorted((st.get("tpool") or {}).values(), key=lambda v: -v[1])[:6]
    vid = "\n".join(f"- {v[3]} ({v[1]} views)" for v in atas)
    return ", ".join(f"{k} {int(w*100)}%" for k, w in tb.items()), vid


GAYA = """Anda penulis skrip reel untuk Shukri, dealer Public Gold (Malaysia), yang bercakap sendiri di kamera.
PERATURAN TETAP SETIAP SKRIP:
- Bahasa Melayu santai, bercerita, perkataan mudah semua orang faham. Panjang 110 hingga 140 patah perkataan (video 45 hingga 55 saat).
- Mula dengan perkataan "Amboi". Tutup dengan CTA suruh klik bio, link shukriee.com, untuk simpan emas. CTA dalam perenggan sendiri selepas baris kosong.
- Letak tag emosi ElevenLabs dalam kurungan siku, contoh [teruja] [berbisik] [ketawa kecil] [tegas] [perlahan], di tempat yang sesuai.
- Jangan reka fakta, angka atau nama syarikat/skim. Jangan ramal harga emas, jangan nasihat pelaburan. Simpan emas = simpanan, bukan spekulasi.
- Jangan sebut produk lain selain Public Gold dan emas fizikal/GAP.
FORMAT BALASAN: JSON sahaja, senarai 5 objek: {"jenis":"evergreen|semasa|uji","tema":"...","tajuk":"tajuk thumbnail huruf besar maks 6 patah perkataan","skrip":"...","sumber":"pautan berita atau kosong","nota":"satu ayat kenapa topik ini"}.
Susunan: 3 evergreen (ikut tema kuat), 1 semasa (daripada senarai berita/trend; hanya jika betul-betul berkait emas, duit, gaji, simpanan; jika tiada yang sesuai, ganti dengan evergreen dan tulis jenis evergreen), 1 uji (tema baru yang jarang dibuat: anak & keluarga, ASB & dividen, zakat emas dsb).
Skrip semasa: sebut isu secara umum sahaja, tanpa tuduh syarikat/skim tertentu, tanpa angka yang tiada dalam sumber; wajib isi "sumber"."""


def tulis(tema, vid, trend):
    senarai = "\n".join(f"- [{x['sumber']}] {x['tajuk']} | {x['pautan']}" for x in trend) or "(tiada data trend)"
    prompt = (GAYA + f"\n\nTEMA KUAT MINGGU INI (peratus ikut prestasi): {tema or 'tiada data'}\n\nVIDEO SENDIRI PALING MELONJAK:\n{vid or '-'}\n\n"
              f"BERITA DAN TREND MALAYSIA MINGGU INI:\n{senarai}\n\nTulis 5 skrip sekarang.")
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=180,
                      headers={"x-api-key": KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                      json={"model": MODEL, "max_tokens": 6000, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    txt = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
    m = re.search(r"\[.*\]", txt, re.S)
    if not m:
        print("balasan AI bukan JSON:", r.json().get("stop_reason"), repr(txt[:400])); raise ValueError("bukan JSON")
    return json.loads(m.group(0), strict=False)


def tg(text):
    chat = os.getenv("TELEGRAM_CHAT_ID")
    for i in range(0, len(text), 3800):
        requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", timeout=30,
                      data={"chat_id": chat, "text": text[i:i + 3800], "disable_web_page_preview": "true"})


def main(mod):
    if not KEY: sys.exit("ANTHROPIC_API_KEY tiada")
    trend, n = kumpul()
    tema, vid = laporan_isyarat()
    print(f"sumber dibaca: {n} tajuk, lulus tapis: {len(trend)}")
    try:
        sk = tulis(tema, vid, trend)
    except Exception as e:
        tg(f"⚠️ Pek skrip mingguan gagal dijana ({type(e).__name__}). Cuba lagi nanti."); raise
    hari = datetime.datetime.now(MYT).strftime("%d/%m/%Y")
    tg(f"📝 PEK SKRIP MINGGUAN ({hari}){' · CONTOH' if mod == 'sample' else ''}\n"
       f"Tema kuat: {tema or '-'}\nSumber trend dibaca: {n} tajuk\n\nBaca, pilih yang kau suka, rakam atau buat VO. Tiada apa-apa disiar automatik.")
    for i, s in enumerate(sk, 1):
        ic = {"evergreen": "🌿", "semasa": "🔥", "uji": "🧪"}.get(s.get("jenis"), "📄")
        pt = f"\n🔗 Sumber: {s['sumber']}" if s.get("sumber") else ""
        tg(f"{ic} SKRIP {i} · {s.get('jenis','').upper()} · {s.get('tema','')}\nTajuk: {s.get('tajuk','')}\n({s.get('nota','')}){pt}\n\n{s.get('skrip','')}")
    json.dump({"tarikh": hari, "skrip": sk}, open("data/skrip_minggu.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "sample")
