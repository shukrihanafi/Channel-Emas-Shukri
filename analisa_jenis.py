"""Analisis sekali jalan: jenis siaran mana paling tinggi views / engagement (14 hari)."""
import os, sys, json, statistics as st
from datetime import timedelta
os.environ.setdefault("TELEGRAM_CHAT_ID", "1")
import laporan as L

DAYS = 14
SINCE = L.NOW - timedelta(days=DAYS)
MYT = L.MYT

PIC = [(7, 9, "Kata Semangat"), (8, 9, "Harga GAP"), (8, 39, "Harga Emas Fizikal"), (10, 9, "Item PG"), (13, 9, "Berita Emas"),
       (15, 9, "Testimoni"), (16, 9, "Harga PG Jewel"), (18, 9, "Item PG Jewel"), (20, 9, "Harga GAP"), (21, 9, "Ilmu Emas"), (22, 39, "Item PG")]
VID = [(7, 39, "Video overlay"), (22, 9, "Video overlay"), (11, 15, "Video baru"), (23, 15, "Video baru"),
       (13, 0, "Video ulangan"), (19, 39, "Video ulangan")]


def nearest(slots, w, tol=40):
    m = w.astimezone(MYT)
    t = m.hour * 60 + m.minute
    best = min(slots, key=lambda s: abs(s[0] * 60 + s[1] - t))
    return best[2] if abs(best[0] * 60 + best[1] - t) <= tol else None


def jenis(p):
    if p["vid"]:
        return nearest(VID, p["when"]) or "Video lain"
    return "Gambar: " + (nearest(PIC, p["when"]) or "lain")


def paged(url, params, headers=None, maxp=15):
    out = []
    for _ in range(maxp):
        r = L.requests.get(url, params=params, headers=headers, timeout=40)
        try:
            j = r.json()
        except Exception:
            break
        d = j.get("data", [])
        out += d
        nxt = (j.get("paging") or {}).get("next")
        last = d and L.pdt(d[-1].get("timestamp") or d[-1].get("created_time") or "")
        if not nxt or (last and last < SINCE):
            break
        url, params = nxt, None
    return out


def fb_posts():
    import fb
    pid = os.environ["FB_PAGE_ID"]
    tok = None
    try:
        import ig_token
        tok = ig_token.get()
    except Exception:
        tok = fb.page_token(pid, os.environ["FB_PAGE_TOKEN"])
    data = paged(f"{L.FB}/{pid}/posts", {"fields": "id,message,created_time,attachments{media_type},reactions.summary(true).limit(0)",
                                        "since": int(SINCE.timestamp()), "limit": 100, "access_token": tok})
    res = []
    for p in data:
        v = None
        for m in ("post_media_view", "post_impressions", "post_video_views"):
            s, j = L.get(f"{L.FB}/{p['id']}/insights", params={"metric": m, "access_token": tok})
            v = L.metric(j, (m,))
            if v is not None:
                break
        vid = any("video" in str(a.get("media_type", "")).lower() for a in (p.get("attachments") or {}).get("data", []))
        res.append(dict(plat="Facebook", vid=vid, views=v, likes=(p.get("reactions") or {}).get("summary", {}).get("total_count"), when=L.pdt(p.get("created_time"))))
    return res


def ig_posts():
    import ig_token
    tok = ig_token.get()
    uid = os.getenv("IG_USER_ID", "").strip() or "17841404089345637"
    data = paged(f"{L.FB}/{uid}/media", {"fields": "id,timestamp,media_type,like_count,comments_count", "limit": 100, "access_token": tok})
    res = []
    for p in data:
        w = L.pdt(p.get("timestamp"))
        if not w or w < SINCE:
            continue
        v = None
        for m in ("views", "reach"):
            s, j = L.get(f"{L.FB}/{p['id']}/insights", params={"metric": m, "access_token": tok})
            v = L.metric(j, (m,))
            if v is not None:
                break
        res.append(dict(plat="Instagram", vid=(p.get("media_type") == "VIDEO"), views=v, likes=p.get("like_count"), when=w))
    return res


def th_posts():
    import threads as th
    full = json.load(open("data/state.json")) if os.path.exists("data/state.json") else {}
    h = {"Authorization": f"Bearer {th.token(full)}"}
    data = paged(f"{L.TH}/me/threads", {"fields": "id,timestamp,media_type", "limit": 100, "since": int(SINCE.timestamp())}, headers=h)
    res = []
    for p in data:
        w = L.pdt(p.get("timestamp"))
        if not w or w < SINCE:
            continue
        s, j = L.get(f"{L.TH}/{p['id']}/insights", params={"metric": "views,likes"}, headers=h)
        res.append(dict(plat="Threads", vid=(p.get("media_type") == "VIDEO"), views=L.metric(j, ("views",)), likes=L.metric(j, ("likes",)), when=w, tt=p.get("media_type")))
    return res


def zr_posts():
    L.SINCE = SINCE
    r = L.zernio_all()
    return [x for k in r[1] for x in r[1][k]]


def main():
    allp = []
    for n, f in (("Facebook", fb_posts), ("Instagram", ig_posts), ("Threads", th_posts), ("Zernio", zr_posts)):
        try:
            r = f()
            print(n, len(r), "siaran")
            allp += r
        except Exception as e:
            print(n, "GAGAL", str(e)[:80])
    allp = [p for p in allp if p.get("when") and p["when"] >= SINCE and p.get("views") is not None]
    for p in allp:
        p["jenis"] = jenis(p)
        p["tt"] = p.get("tt")
    print("jumlah ada views:", len(allp))

    def tab(title, key, minn=4):
        g = {}
        for p in allp:
            g.setdefault(key(p), []).append(p)
        rows = []
        for k, v in g.items():
            if len(v) < minn:
                continue
            vs = [x["views"] for x in v]
            lk = sum((x.get("likes") or 0) for x in v)
            rows.append((st.mean(vs), k, len(v), st.median(vs), lk / max(1, sum(vs)) * 100))
        print("\n==", title)
        for m, k, n, md, lr in sorted(rows, reverse=True):
            print(f"{k:32s} n={n:3d} purata={m:7.0f} median={md:7.0f} suka/views={lr:4.1f}%")

    tab("SEMUA PLATFORM, ikut jenis (views purata)", lambda p: p["jenis"])
    tab("Video vs gambar (semua)", lambda p: "VIDEO" if p["vid"] else "GAMBAR/TEKS", 1)
    for pl in ("Facebook", "Instagram", "Threads", "TikTok", "YouTube"):
        tab(pl, lambda p, pl=pl: p["jenis"] if p["plat"] == pl else "_", 2)
    tab("Threads: jenis media", lambda p: f"Threads {p.get('tt')}" if p["plat"] == "Threads" else "_", 2)


main()
