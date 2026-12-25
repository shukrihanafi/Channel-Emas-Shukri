"""Sumber harga SANDARAN bila laman Public Gold menolak bot (mula Dis 2026): sifugold.com, laman dealer Public Gold
yang memaparkan jadual harga rasmi (GAP, PG Jewel, Gold Bar, Dinar, Non-PG). Laman rasmi tetap dicuba dahulu.
Harga hanya diguna jika bertarikh hari ini dan angkanya selari antara satu sama lain."""
import os, re
from datetime import datetime, timedelta, timezone
import requests
import pgfetch

URL = "https://sifugold.com/en/public-gold-price/"
MYT = timezone(timedelta(hours=8))


def _n(s):
    return float(s.replace(",", ""))


def _antara(text, mula, tamat):
    m = re.search(mula + r"(.*?)(?=" + tamat + r"|$)", text, re.I | re.S)
    return m.group(1) if m else ""


def parse(text, kini=None):
    kini = kini or datetime.now(MYT)
    t = re.search(r"Updated Date\s*:\s*(\d{2}/\d{2}/\d{4})", text)
    sah = {kini.strftime("%d/%m/%Y")}
    if kini.hour < 2:  # lepas tengah malam, laman mungkin belum bertukar tarikh
        sah.add((kini - timedelta(days=1)).strftime("%d/%m/%Y"))
    if not t or t.group(1) not in sah:
        raise ValueError("Harga sandaran bukan harga hari ini")
    g = re.search(r"RM\s*([\d,.]+)\s*=\s*1\.0+\s*gram", text)
    g100 = re.search(r"RM\s*100\s*=\s*([\d.]+)\s*gram", text)
    jewel = {p: {"sell": _n(s), "buy": _n(b)} for p, s, b in re.findall(r"\b(999|916)\s+([\d,]+)\s+([\d,]+)", _antara(text, r"Public Gold Jewel", r"GOLD BAR \(24K\)"))}
    bars = {w: {"sell": _n(s), "buy": _n(b)} for w, s, b in re.findall(r"(?<![\d./])(\d+) gram ([\d,]+) ([\d,]+)", _antara(text, r"GOLD BAR \(24K\)", r"SMALL BAR"))}
    wafer = {w: _n(s) for w, s in re.findall(r"(0\.5 gram|1 gram|1/4 Dinar|1/2 Dinar) ([\d,]+)", _antara(text, r"SMALL BAR", r"GOLD WAFER"))}
    dinar = {w: {"sell": _n(s), "buy": _n(b)} for w, s, b in re.findall(r"(?<![\d./])(\d+) Dinar ([\d,]+) ([\d,]+)", _antara(text, r"GOLD WAFER\W{0,5}DINAR", r"Non-PG"))}
    nonpg = {p: _n(b) for p, b in re.findall(r"\b(999|916)\s+([\d,]+)", _antara(text, r"Non-PG Gold Buyback", r"Hi, I"))}
    if not (g and g100 and {"999", "916"} <= set(jewel) and {"10", "100", "1000"} <= set(bars) and {"1", "5", "10"} <= set(dinar)):
        raise ValueError("Jadual harga sandaran tidak lengkap")
    gap = _n(g.group(1))
    for nama, v in (("jewel", jewel["999"]["sell"]), ("bar 100g", bars["100"]["sell"] / 100), ("bar 1000g", bars["1000"]["sell"] / 1000)):
        if not 0.95 * gap <= v <= 1.05 * gap:
            raise ValueError(f"Harga sandaran tidak selari ({nama})")
    return {"gap_rm_per_gram": gap, "gap_gram_per_rm100": float(g100.group(1)), "jewel": jewel, "nonpg": nonpg,
            "bars": bars, "dinar": dinar, "wafer": wafer, "sumber": "sandaran"}


def ambil():
    r = requests.get(URL, headers=pgfetch.UA, timeout=30)
    r.raise_for_status()
    return parse(pgfetch._to_text(r.text))


# ---------------- Item Gold Bar / Dinar ----------------
# Produk standard yang gambarnya diambil semula daripada siaran lama channel sendiri (item_img/<id>.jpg).
# (kunci harga, id produk, jenis, nama)
ITEM = [
    ('bar:10', '8', 'bar', 'Public Gold Bullion Bar 10g (Au 999.9)'),
    ('dinar:1', '10979', 'dinar', 'Public Gold 1 Dinar 4.25g (Au 999.9) - L'),
    ('bar:20', '17', 'bar', 'Public Gold Bullion Bar 20g (Au 999.9)'),
    ('dinar:5', '10988', 'dinar', 'Public Gold 5 Dinar 21.25g (Au 999.9) - L'),
    ('bar:50', '26', 'bar', 'Public Gold Bullion Bar 50g (Au 999.9)'),
    ('dinar:10', '10997', 'dinar', 'Public Gold 10 Dinar 42.5g (Au 999.9) - L'),
    ('bar:250', '13927', 'bar', 'Public Gold Bullion Bar (Au 999.9) Gold 250g - L'),
    ('wafer:1/2 Dinar', '12014', 'dinar', 'Public Gold 1/2 Dinar 2.125g(Au 999.9) - L'),
    ('wafer:0.5 gram', '13449', 'bar', 'Public Gold Bullion Bar 0.5g (999.9) - Thank You'),
    ('wafer:1/4 Dinar', '13918', 'dinar', 'Public Gold 1/4 Dinar 1.0625g (Au 999.9) - L'),
]


def senarai_item(d):
    """Item yang ada harga hari ini, berselang bar dan dinar, dalam bentuk yang sama dengan pgitems."""
    out = []
    for kunci, pid, jenis, nama in ITEM:
        sumber, k = kunci.split(":", 1)
        v = d[{"bar": "bars", "dinar": "dinar", "wafer": "wafer"}[sumber]].get(k)
        if v is None:
            continue
        out.append({"id": pid, "kind": jenis, "name": nama, "price": v["sell"] if isinstance(v, dict) else v,
                    "img": os.path.join(os.path.dirname(os.path.abspath(__file__)), "item_img", f"{pid}.jpg")})
    return out
