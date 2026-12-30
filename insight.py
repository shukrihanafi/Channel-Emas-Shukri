"""Insight baharu setiap laporan (gambar ke-3): jenis video ikut platform, arah views 7 hari, video terbaik 10 hari, catatan bukan emas.
Semua dikira daripada data (tpool, jenis), tiada ayat tetap. Fungsi menerima modul laporan (lp) untuk guna fon dan logo yang sama."""
import re
from datetime import datetime, timedelta

PLAT = ("TikTok", "YouTube", "Instagram", "Threads")


def _avg(x):
    """Nilai tengah (median): views video yang biasa. Satu video viral tak boleh menarik angka naik."""
    if not x:
        return None
    x = sorted(x)
    m = len(x) // 2
    return ((x[m] if len(x) % 2 else (x[m - 1] + x[m]) / 2), len(x))


def bina(lp, st, jenis):
    now = lp.NOW
    tp = st.get("tpool", {})
    out = {"jenis": {}, "trend": {}, "terbaik": {}, "bukan": None}
    for pl in PLAT:
        g = {}
        for k, v in (st.get("pool") or {}).items():
            if k.startswith(pl + "|") and (v[0].startswith("Video") or v[0] == "Voice over") and "belum direkod" not in v[0]:
                g.setdefault(v[0], []).append(v[1])
        rows = [(n, _avg(vs)[0], len(vs)) for n, vs in g.items() if len(vs) >= 4]
        if len(rows) >= 2:
            out["jenis"][pl] = sorted(rows, key=lambda r: -r[1])[:2]
        it = [v for k, v in tp.items() if k.startswith(pl + "|") and not any(x in (v[4] if len(v) > 4 else "") for x in lp.KECUALI)]
        w = lambda v: now - datetime.fromisoformat(v[2])
        a = _avg([v[1] for v in it if w(v) <= timedelta(days=7)])
        b = _avg([v[1] for v in it if timedelta(days=7) < w(v) <= timedelta(days=14)])
        if a and b and a[1] >= 3 and b[1] >= 3 and max(a[0], b[0]) >= 10:
            out["trend"][pl] = (a, b)
        rec = [v for v in it if w(v) <= timedelta(days=10) and v[3] and "tanpa tajuk" not in v[3]]
        if rec:
            out["terbaik"][pl] = max(rec, key=lambda v: v[1])
    tops = list(out["terbaik"].values())
    if tops:
        tanpa = [v for v in tops if not any(re.search(r"\b" + re.escape(k), v[3].lower()) for k in lp.EMAS_ISYARAT)]
        out["bukan"] = (len(tanpa), len(tops))
    return out


def render(lp, ins):
    from PIL import Image, ImageDraw
    W = 1080
    im = Image.new("RGB", (W, 1500), lp.BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 8], fill=lp.GOLD)
    BLU, PUR, OK, BAD, CARD, EDGE = (84, 184, 242), (196, 148, 245), (88, 208, 128), (255, 120, 110), (74, 14, 18), (120, 40, 40)
    y = 34
    d.text((48, y), "INSIGHT BARU", font=lp.font(46), fill=lp.GOLD)
    d.text((W - 48, y + 22), lp.tarikh_penuh(), font=lp.font(24, False), fill=lp.GREY, anchor="rm")
    y += 84

    def kad(y0, tajuk, warna, tinggi):
        d.rounded_rectangle([48, y0, 48 + 984, y0 + tinggi], 20, fill=CARD, outline=EDGE, width=2)
        d.text((72, y0 + 18), tajuk, font=lp.font(28), fill=warna)
        return y0 + 66

    # 1. jenis video ikut platform
    pls = [p for p in PLAT if p in ins["jenis"]]
    t = 66 + max(1, len(pls)) * 44 + 74
    yy = kad(y, "1  JENIS VIDEO: MANA LEBIH LAKU?", BLU, t)
    for p in pls:
        (n1, v1, c1), (n2, v2, c2) = ins["jenis"][p]
        d.text((72, yy), p, font=lp.font(26), fill=lp.WHITE)
        menang = v1 >= 1.25 * v2 and v1 >= 50  # hijau hanya bila menang jelas
        d.text((260, yy), f"{n1.replace('Video ', '').capitalize()} {lp.fmt(round(v1))} ({c1})", font=lp.font(26), fill=OK if menang else lp.WHITE)
        d.text((600, yy), f"{n2.replace('Video ', '').capitalize()} {lp.fmt(round(v2))} ({c2})", font=lp.font(26, False), fill=lp.GREY)
        yy += 44
    jelas = [p for p in pls if ins["jenis"][p][0][1] >= 1.25 * ins["jenis"][p][1][1] and ins["jenis"][p][0][1] >= 50]
    sama = [p for p in pls if p not in jelas]
    if jelas and sama:
        ayat = f"{', '.join(jelas)}: ada pemenang. Lain: sama atau views terlalu kecil."
    elif jelas:
        ayat = "Ada jenis yang jelas lebih laku."
    else:
        ayat = "Hampir sama di semua platform, belum ada pemenang."
    d.text((72, yy + 6), ayat, font=lp.font(24, False), fill=(235, 215, 190))
    d.text((72, yy + 38), "Angka = views video yang biasa (median), (bilangan video). Sedikit video = belum pasti.", font=lp.font(19, False), fill=lp.GREY)
    y += t + 22

    # 2. arah views 7 hari
    pls = [p for p in PLAT if p in ins["trend"]]
    t = 66 + len(pls) * 44 + 70
    yy = kad(y, "2  ARAH VIEWS: 7 HARI INI VS 7 HARI LEPAS", PUR, t)
    for p in pls:
        (a, na), (b, nb) = ins["trend"][p]
        pc = round((a - b) / b * 100) if b else 0
        d.text((72, yy), p, font=lp.font(26), fill=lp.WHITE)
        d.text((260, yy), f"{lp.fmt(round(b))}  →  {lp.fmt(round(a))}", font=lp.font(26), fill=lp.WHITE)
        d.text((600, yy), f"{'▲' if pc > 0 else '▼'} {abs(pc)}%", font=lp.font(26), fill=OK if pc > 0 else BAD)
        yy += 44
    d.text((72, yy + 6), "Video baharu belum cukup masa kumpul view, jadi turun sedikit itu biasa.", font=lp.font(21, False), fill=(235, 215, 190))
    d.text((72, yy + 36), "Views video yang biasa (median). Pantau yang turun jauh.", font=lp.font(19, False), fill=lp.GREY)
    y += t + 22

    # 3. video terbaik 10 hari
    pls = [p for p in PLAT if p in ins["terbaik"]]
    t = 66 + len(pls) * 78 + 12
    yy = kad(y, "3  VIDEO TERBAIK 10 HARI", lp.GOLD, t)
    for p in pls:
        v = ins["terbaik"][p]
        d.text((72, yy), p, font=lp.font(24), fill=lp.WHITE)
        d.text((960, yy), lp.fmt(v[1]), font=lp.font(30), fill=OK, anchor="ra")
        d.text((260, yy + 2), lp.fit(d, v[3], lp.font(23, False), 540), font=lp.font(23, False), fill=(235, 215, 190))
        d.text((72, yy + 34), ("Tiada tema khusus" if v[0] == "Lain" else v[0].replace("&", "dan")), font=lp.font(18, False), fill=lp.GREY)
        yy += 78
    y += t + 22

    # 4. catatan
    if ins["bukan"]:
        a, b = ins["bukan"]
        t = 66 + 40 + 40
        yy = kad(y, "4  CATATAN", (255, 170, 60), t)
        d.text((72, yy), f"{a} daripada {b} video terbaik tak sebut emas atau duit.", font=lp.font(25), fill=lp.WHITE)
        d.text((72, yy + 38), "Satu contoh tak cukup, tapi patut diuji dengan lebih banyak video.", font=lp.font(21, False), fill=(235, 215, 190))
        y += t + 22
    im = im.crop((0, 0, W, y + 12))
    import io
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()
