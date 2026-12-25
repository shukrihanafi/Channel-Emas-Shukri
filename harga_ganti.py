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


# ---------------- Item Gold Bar / Dinar (gambar daripada broll-library sendiri) ----------------
def senarai_item(d):
    out = [(f"bar{w}", "bar", f"Gold Bar {w} gram", f"{w}g", d["bars"][w]["sell"]) for w in ("10", "20", "50", "100") if w in d["bars"]]
    berat = {"1": "4.25g", "5": "21.25g", "10": "42.5g"}
    out += [(f"dinar{w}", "dinar", f"Dinar Emas {w} Dinar", berat[w], d["dinar"][w]["sell"]) for w in berat if w in d["dinar"]]
    kecil = {"0.5 gram": ("Gold Wafer 0.5 gram", "0.5g"), "1 gram": ("Gold Wafer 1 gram", "1g"), "1/4 Dinar": ("Dinar Emas 1/4 Dinar", "1.0625g"), "1/2 Dinar": ("Dinar Emas 1/2 Dinar", "2.125g")}
    out += [(k.replace(" ", ""), "dinar" if "Dinar" in k else "bar", *kecil[k], v) for k, v in d["wafer"].items() if k in kecil]
    return out


def gambar(n, out="out"):
    """Gambar emas yang sudah diluluskan dalam broll-library (tiada muka). None jika tak dapat dibaca."""
    try:
        import gdown, overlay_lib as LB
        foto = sorted(x for x in LB.senarai() if x[0].startswith("emas-goldbar-dinar-img") and x[1])
        nama, fid = foto[n % len(foto)]
        p = os.path.join(out, "item_foto" + os.path.splitext(nama)[1].lower())
        os.makedirs(out, exist_ok=True)
        if not gdown.download(id=fid, output=p, quiet=True):
            return None
        from PIL import Image
        im = Image.open(p).convert("RGB"); im.thumbnail((900, 900)); p2 = os.path.join(out, "item_foto.png"); im.save(p2)
        return p2
    except Exception as e:
        print("Gambar item tak dapat:", str(e)[:150])
        return None


def teks_item(nama, berat, harga, ts):
    return "\n".join(["🌟 PUBLIC GOLD", "", f"Produk : {nama}", "", f"Berat: {berat}", "", "Ketulenan: 999.9", "", f"Harga : RM {harga:,.0f}", "",
                      "Anda berminat nak dapat kan nya?", "", "WhatsApp saya di shukriee.com", "", "* Gambar sekadar hiasan", "", f"Dikemaskini: {ts}"])
