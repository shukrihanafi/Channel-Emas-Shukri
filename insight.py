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
        a = _avg([v[1] for v in it if w(v) <= timedelta(days=14)])
        b = _avg([v[1] for v in it if timedelta(days=14) < w(v) <= timedelta(days=28)])
        if a and b and a[1] >= 5 and b[1] >= 5 and max(a[0], b[0]) >= 10:
            out["trend"][pl] = (a, b)
        rec = [v for v in it if w(v) <= timedelta(days=10) and v[3] and "tanpa tajuk" not in v[3]]
        if rec:
            out["terbaik"][pl] = max(rec, key=lambda v: v[1])
    tops = list(out["terbaik"].values())
    if tops:
        tanpa = [v for v in tops if lp.adakah_bukan_emas(v[0])]  # hanya yang pasti bukan emas (bukan sekadar tiada perkataan emas)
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
        (n1, v1, c1), (n2, v2, c2) = sorted(ins["jenis"][p], key=lambda r: (r[2] < 5, -r[1]))
        s1, s2 = "" if c1 >= 5 else " *", "" if c2 >= 5 else " *"
        d.text((72, yy), p, font=lp.font(26), fill=lp.WHITE)
        menang = v1 >= 1.25 * v2 and v1 >= 50 and c1 >= 5 and c2 >= 5  # hijau hanya bila menang jelas dan kedua-dua cukup 5 video
        d.text((260, yy), f"{n1.replace('Video ', '').capitalize()}{s1} {lp.fmt(round(v1))} ({c1})", font=lp.font(26), fill=OK if menang else lp.WHITE)
        d.text((600, yy), f"{n2.replace('Video ', '').capitalize()}{s2} {lp.fmt(round(v2))} ({c2})", font=lp.font(26, False), fill=lp.GREY)
        yy += 44
    jelas = [p for p in pls if ins["jenis"][p][0][1] >= 1.25 * ins["jenis"][p][1][1] and ins["jenis"][p][0][1] >= 50 and ins["jenis"][p][0][2] >= 5 and ins["jenis"][p][1][2] >= 5]
    sama = [p for p in pls if p not in jelas]
    if jelas and sama:
        ayat = f"{', '.join(jelas)}: ada pemenang. Lain: sama atau views terlalu kecil."
    elif jelas:
        ayat = "Ada jenis yang jelas lebih laku."
    else:
        ayat = "Hampir sama di semua platform, belum ada pemenang."
    d.text((72, yy + 6), ayat, font=lp.font(24, False), fill=(235, 215, 190))
    d.text((72, yy + 38), "Angka = views video yang biasa (median), (bilangan video).  * = kurang 5 video, belum pasti.", font=lp.font(19, False), fill=lp.GREY)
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
    if ins["bukan"] and ins["bukan"][0] >= 1:
        a, b = ins["bukan"]
        t = 66 + 40 + 40
        yy = kad(y, "4  CATATAN", (255, 170, 60), t)
        d.text((72, yy), f"{a} daripada {b} video terbaik memang bukan tentang emas.", font=lp.font(25), fill=lp.WHITE)
        d.text((72, yy + 38), "Satu contoh tak cukup, tapi patut diuji dengan lebih banyak video.", font=lp.font(21, False), fill=(235, 215, 190))
        y += t + 22
    im = im.crop((0, 0, W, y + 12))
    import io
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _susun(rows):
    """Baris yang cukup 5 siaran dahulu (views tinggi ke rendah), kemudian yang kurang 5 (bertanda *)."""
    return sorted(rows, key=lambda r: (r[2] < 5, -r[1]))


def kesimpulan(pl, jenis, tema, tr, bukan_n):
    """Ayat kesimpulan setiap platform. Dibina daripada angka yang sama dalam kad; tiada angka atau dakwaan lain."""
    out = []
    if tr:
        (a, _), (b, _) = tr
        pc = round((a - b) / b * 100) if b else 0
        out.append("Views biasa turun banyak, semak video terbaru." if pc <= -30 else
                   "Views biasa turun sedikit." if pc <= -5 else
                   "Views biasa naik." if pc >= 5 else "Views biasa stabil.")
    else:
        out.append("Arah views belum cukup data.")
    cuk = [r for r in tema if r[2] >= 5 and not r[0].startswith("Bukan emas")]
    if cuk:
        out.append(f"Tema {cuk[0][0].replace('&', 'dan').lower()} paling laku.")
    vo = next((r for r in jenis if r[0] == "Voice over"), None)
    ov = next((r for r in jenis if r[0] == "Video overlay"), None)
    if vo and ov:
        kecil = [n for n, r in (("voice over", vo), ("overlay", ov)) if r[2] < 5]
        hi, lo, nh = (vo, ov, "voice over") if vo[1] >= ov[1] else (ov, vo, "overlay")
        if kecil:
            out.append(f"Voice over lawan overlay belum boleh diputuskan, {kecil[0]} baru {(vo if kecil[0] == 'voice over' else ov)[2]} video direkod.")
        elif hi[1] >= 50 and hi[1] >= 1.25 * lo[1]:
            out.append(f"{nh.capitalize()} lebih laku, tetapi baru {min(vo[2], ov[2])} video dibandingkan.")
        elif hi[1] >= 1.25 * lo[1]:
            out.append(f"{nh.capitalize()} nampak lebih tinggi, tetapi views terlalu kecil untuk pasti.")
        else:
            out.append("Voice over dan overlay sama sahaja.")
    gam = [r for r in jenis if r[0].startswith("Gambar") and r[2] >= 5]
    if gam and pl in ("Threads", "Instagram") and gam[0] == jenis[0]:
        out.append(f"{gam[0][0]} paling laku.")
    if bukan_n:
        out.append("Video bukan emas patut diuji lagi.")
    return " ".join(out)


def render_satu(lp, fol, st, ins, topik):
    """Satu gambar sahaja: setiap platform ada jenis siaran, tema, arah 7 hari dan video terbaik 10 hari.
    Semua angka dari satu sumber (median views siaran yang biasa), tiada angka direka."""
    from PIL import Image, ImageDraw
    import io
    W = 1080
    BGc, GOLDc, WHITEc, GREYc = lp.BG, lp.GOLD, lp.WHITE, lp.GREY
    OK, BAD = (90, 210, 130), (255, 120, 110)
    CARD, LINE, SOFT = (74, 14, 18), (120, 40, 40), (235, 215, 190)
    im = Image.new("RGB", (W, 2800), BGc)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 8], fill=GOLDc)
    d.text((48, 30), "SETIAP PLATFORM", font=lp.font(44), fill=GOLDc)
    d.text((1032, 46), lp.tarikh_penuh(), font=lp.font(24, False), fill=GREYc, anchor="ra")
    d.text((48, 90), "Angka = views siaran yang biasa (median) · (bilangan) · * = kurang 5 siaran, belum pasti", font=lp.font(18, False), fill=GREYc)
    y = 130
    pool = st.get("pool") or {}
    order = sorted(PLAT, key=lambda p: -((fol or {}).get(p) or 0))

    def bars(x, y0, rows, w):
        mx = max([r[1] for r in rows] or [1]) or 1
        for k, (nm, v, n) in enumerate(rows):
            ry = y0 + k * 36
            lab = f"{nm}" + (" *" if n < 5 else "") + f"  ({n})"
            val = lp.fmt(round(v))
            bw = min(w, max(int(d.textlength(lab, font=lp.font(17)) + d.textlength(val, font=lp.font(18)) + 56), int(w * v / mx)))
            kuat = n >= 5 and k == 0
            fill = GOLDc if kuat else ((150, 45, 45) if n >= 5 else (95, 70, 72))
            d.rounded_rectangle([x, ry, x + bw, ry + 31], 9, fill=fill)
            tc = (34, 8, 10) if kuat else WHITEc
            d.text((x + 12, ry + 16), lab, font=lp.font(17), fill=tc, anchor="lm")
            d.text((x + bw - 10, ry + 16), val, font=lp.font(18), fill=tc, anchor="rm")

    for pl in order:
        # jenis: semua jenis siaran yang ada sekurang-kurangnya 2 siaran (tiada yang tercicir)
        g = {}
        for k, v in pool.items():
            if k.startswith(pl + "|") and "belum direkod" not in v[0] and not v[0].startswith("Video (jenis"):
                g.setdefault(v[0], []).append(v[1])
        semua = _susun([(n, _avg(vs)[0], len(vs)) for n, vs in g.items() if len(vs) >= 2])
        jenis = semua[:3] + [r for r in semua[3:] if r[0].startswith("Video") or r[0] == "Voice over"][:2]  # jenis video tak boleh tercicir
        jenis = jenis[:5]
        t = topik.get(pl) or {}
        tema = _susun(list(t.get("semua") or []))[:3]
        for nm, (avg_, c) in (t.get("bukan") or {}).items():
            vs = sorted(x[1] for k2, x in (st.get("tpool") or {}).items() if k2.startswith(pl + "|") and x[0] == nm)
            if vs:
                tema.append((nm.replace("Bukan emas: keluarga & bercuti", "Bukan emas: cuti, keluarga").replace("&", "dan"), _avg(vs)[0], len(vs)))
        tema = tema[:4]
        nrow = max(len(jenis), len(tema), 1)
        ch = 62 + 28 + nrow * 36 + 16 + 100 + 82
        d.rounded_rectangle([48, y, 1032, y + ch], 18, fill=CARD, outline=LINE, width=2)
        lp.logo(im, d, pl, 66, y + 12, 32)
        d.text((108, y + 15), pl, font=lp.font(24), fill=WHITEc)
        tr = ins["trend"].get(pl)
        if tr:
            (a, na), (b, nb) = tr
            pc = round((a - b) / b * 100) if b else 0
            warna = OK if pc > 0 else BAD
            d.text((1010, y + 17), f"{'▲' if pc > 0 else '▼'} {abs(pc)}%", font=lp.font(24), fill=warna, anchor="ra")
            d.text((905, y + 17), f"14 hari lepas → ini: {lp.fmt(round(b))} → {lp.fmt(round(a))}", font=lp.font(20, False), fill=SOFT, anchor="ra")
        else:
            d.text((1010, y + 19), "arah 14 hari: belum cukup data", font=lp.font(19, False), fill=GREYc, anchor="ra")
        y0 = y + 62
        d.text((68, y0), "JENIS SIARAN", font=lp.font(14), fill=GREYc)
        d.text((552, y0), "TEMA", font=lp.font(14), fill=GREYc)
        if jenis:
            bars(68, y0 + 24, jenis, 440)
        else:
            d.text((68, y0 + 28), "belum cukup data", font=lp.font(17, False), fill=(205, 175, 150))
        if tema:
            bars(552, y0 + 24, tema, 440)
        else:
            d.text((552, y0 + 28), "belum cukup data", font=lp.font(17, False), fill=(205, 175, 150))
        ly = y0 + 24 + nrow * 36 + 8
        d.line([(68, ly), (1012, ly)], fill=LINE, width=1)
        d.text((68, ly + 10), "VIDEO TERBAIK 10 HARI", font=lp.font(14), fill=GREYc)
        v = (ins["terbaik"] or {}).get(pl)
        if v:
            d.text((68, ly + 32), lp.fit(d, f"“{v[3]}”", lp.font(19, False), 944), font=lp.font(19, False), fill=WHITEc)
            tem = "tiada tema khusus" if v[0] == "Lain" else v[0].replace("&", "dan").lower()
            d.text((68, ly + 62), f"{lp.fmt(v[1])} views · {tem}", font=lp.font(18), fill=GOLDc)
        else:
            d.text((68, ly + 36), "belum ada video", font=lp.font(18, False), fill=(150, 130, 120))
        rujuk = max([r[1] for r in jenis if r[2] >= 5] or [0])
        uji = any(r[0].startswith("Bukan emas") and r[1] >= max(2 * rujuk, 50) for r in tema)  # sama syarat dengan caption
        ks = kesimpulan(pl, jenis, tema, ins["trend"].get(pl), uji)
        ky = ly + 100
        d.rounded_rectangle([68, ky, 1012, ky + 66], 10, fill=(96, 22, 26))
        d.text((82, ky + 7), "KESIMPULAN", font=lp.font(13), fill=GOLDc)
        for j, ln in enumerate(lp._wrap(d, ks, lp.font(18, False), 916, 2)):
            d.text((82, ky + 26 + j * 21), ln, font=lp.font(18, False), fill=WHITEc)
        y += ch + 16
    d.text((48, y), "Facebook tak dimasukkan (views hampir kosong). Siaran umur 2 hari ke atas.", font=lp.font(16, False), fill=GREYc)
    y += 40
    im = im.crop((0, 0, W, y))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()
