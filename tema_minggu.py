"""Tema minggu ini untuk overlay auto: laporan kira berat setiap tema (kebanyakan evergreen, sedikit uji),
overlay_daily pilih topik daripada 100 ayat ikut berat itu. Tiada Claude dan tiada kos."""
import json, random, re, statistics, datetime

ASAS = {"Simpan emas (umum)": 0.32, "Gaji & duit": 0.30, "Harga emas": 0.14, "Anak & keluarga": 0.16, "Scam & skim pelaburan": 0.08}
JARAK_GAJI = 5  # video gaji paling kerap sekali dalam 6 video overlay (kira-kira 3 hari, Shukri 1/1)
HARI = 60  # prestasi 60 hari terakhir


def kemas(st, now=None):
    """Kira berat tema daripada tpool TikTok dan YouTube. Simpan dalam st['tema_berat']."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    g = {}
    for k, v in (st.get("tpool") or {}).items():
        if k.split("|", 1)[0] not in ("TikTok", "YouTube"):
            continue
        try:
            if (now - datetime.datetime.fromisoformat(v[2])).days > HARI:
                continue
        except Exception:
            continue
        g.setdefault(v[0], []).append(v[1])
    semua = [x for xs in g.values() for x in xs]
    dasar = statistics.median(semua) if semua else 0
    berat = {}
    for t, a in ASAS.items():
        xs = g.get(t, [])
        f = 1.0
        if dasar and len(xs) >= 5:  # prestasi hanya melaraskan sedikit (0.7 hingga 1.3), bukan menentukan
            f = min(1.3, max(0.7, (statistics.median(xs) / dasar) ** 0.5))
        berat[t] = round(a * f, 4)
    jum = sum(berat.values())
    st["tema_berat"] = {"tarikh": now.isoformat(), "berat": {t: round(w / jum, 3) for t, w in berat.items()}}
    return st["tema_berat"]


def musim_gaji(seed):
    """Topik gaji/bonus hanya 25 hingga 7 hari bulan. seed bermula YYYY-MM-DD."""
    try: h = datetime.date.fromisoformat(seed[:10]).day
    except ValueError: return True
    return h >= 25 or h <= 7


GAJI = re.compile(r"(?i)gaji|payday|bonus")


def pilih(lines, st_overlay, st_laporan, seed, kat_fail="data/tema_overlay.json", lalu_maks=40):
    """Pulang indeks ayat tema, atau None jika tiada berat (pakai turutan lama)."""
    tb = (st_laporan or {}).get("tema_berat") or {}
    berat = tb.get("berat")
    if not berat:
        return None
    kat = json.load(open(kat_fail, encoding="utf-8"))
    lalu = set((st_overlay.get("tema_lalu") or [])[-lalu_maks:])
    rnd = random.Random(seed)
    if not musim_gaji(seed):  # tengah bulan: buang ayat pasal gaji/bonus
        buang = {i for i, x in enumerate(lines) if GAJI.search(json.dumps(x, ensure_ascii=False))}
    else:
        buang = set()
    baru = (st_overlay.get("tema_lalu") or [])[-JARAK_GAJI:]
    if any(kat.get(k) == "Gaji & duit" for k in baru):
        berat = {t: w for t, w in berat.items() if t != "Gaji & duit"}
    calon = {}
    for i, x in enumerate(lines):
        c = kat.get(x["id"])
        if c in berat and i not in buang and x["id"] not in lalu:
            calon.setdefault(c, []).append(i)
    if not calon:  # semua sudah dipakai baru-baru ini: lepaskan sejarah
        for i, x in enumerate(lines):
            c = kat.get(x["id"])
            if c in berat and i not in buang:
                calon.setdefault(c, []).append(i)
    if not calon:
        return None
    cats = list(calon)
    c = rnd.choices(cats, weights=[berat[k] for k in cats])[0]
    return rnd.choice(calon[c])
