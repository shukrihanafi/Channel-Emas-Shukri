"""Ujian jam siar video ulangan malam (slot rc8). Satu sumber jadual untuk relay.py dan laporan.py.
Mula 23 Dis 2026, 28 hari; jam berpusing setiap hari. Selepas tamat, kembali ke 19:39 sehingga Shukri luluskan jam baru."""
from datetime import date, timedelta

START = date(2026, 12, 23)
DAYS = 28
BASE = (19, 39)
SLOTS = [(10, 39), (15, 39), (17, 39), (19, 39), (21, 39)]


def active(d):
    return START <= d < START + timedelta(days=DAYS)


def slot_for(d):
    return SLOTS[(d - START).days % len(SLOTS)] if active(d) else BASE


def hhmm(s):
    return f"{s[0]:02d}:{s[1]:02d}"


def pretty(s):
    h, m = s
    return f"{(h % 12) or 12}:{m:02d} {'pagi' if h < 12 else ('petang' if h < 19 else 'malam')}"


END = START + timedelta(days=DAYS)  # hari pertama selepas ujian (20 Jan 2027)
STATE_FILE = "ujian_state.json"
MIN_H, MAX_H = 48, 96  # views direkod sekali apabila siaran berumur 48 jam; lebih 96 jam dilangkau (tak adil)


def need_collect(now_utc, st):
    """Ada hari ujian yang siarannya sedang dalam tetingkap 48-96 jam dan belum lengkap direkod?"""
    from datetime import datetime, timezone
    myt = timezone(timedelta(hours=8))
    for i in range(DAYS):
        d = START + timedelta(days=i)
        sl = SLOTS[i % len(SLOTS)]
        t = datetime(d.year, d.month, d.day, sl[0], sl[1], tzinfo=myt)
        age = (now_utc - t).total_seconds() / 3600
        if MIN_H - 1 <= age <= MAX_H and len(st.get("posts", {}).get(d.isoformat(), {})) < 5:
            return True
    return False


def summarise(st):
    """Indeks setiap jam: views tiap platform dibanding purata platform itu sepanjang ujian (adil untuk platform besar/kecil).
    Pulangan: ({slot: (indeks, bil_hari)}, bil_hari_rekod)."""
    posts = st.get("posts", {})
    slots = st.get("slots", {})
    allv = {}
    for d, pv in posts.items():
        for p, v in pv.items():
            allv.setdefault(p, []).append(v)
    mean = {p: sum(v) / len(v) for p, v in allv.items() if v and sum(v) > 0}
    per = {}
    for d, pv in posts.items():
        idx = [v / mean[p] for p, v in pv.items() if p in mean]
        if len(pv) >= 3 and idx and d in slots:
            per.setdefault(slots[d], []).append(sum(idx) / len(idx))
    out = {s: (sum(v) / len(v), len(v)) for s, v in per.items()}
    return out, sum(len(v) for v in per.values())


def verdict(out, total_days, finished):
    """(teks, jam_pemenang_atau_None). Jujur: beza kecil = seri."""
    if not out:
        return None, None
    rank = sorted(out.items(), key=lambda kv: -kv[1][0])
    best, second = rank[0], rank[1] if len(rank) > 1 else None
    nmin = min(n for _, n in out.values())
    gap = (best[1][0] / second[1][0] - 1) if second and second[1][0] else 0
    name = pretty((int(best[0][:2]), int(best[0][3:])))
    if total_days < 8 or nmin < 2:
        return "Masih awal, belum boleh simpulkan.", None
    if nmin >= 4 and gap >= 0.15:
        lvl = "agak jelas"
    elif nmin >= 3 and gap >= 0.10:
        lvl = "ada petunjuk"
    else:
        lvl = None
    if finished:
        if lvl:
            return f"KEPUTUSAN: {name} paling tinggi, {round(gap * 100)}% lebih daripada tempat kedua ({lvl}).", best[0]
        return f"KEPUTUSAN: beza antara jam terlalu kecil. Cadangan kekal {pretty(BASE)}.", None
    if lvl:
        return f"Setakat ini {name} mendahului {round(gap * 100)}% ({lvl}).", best[0]
    return "Setakat ini jam hampir sama, belum pasti.", None
