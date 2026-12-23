# Baca sahaja: hanya cetak kiraan dan purata (tiada tajuk, komen, nama atau token)
import os, sys, json, statistics as S
from datetime import timedelta
sys.path.insert(0, os.getcwd())
import laporan as L
SINCE = L.NOW - timedelta(days=28); CUT = L.NOW - timedelta(hours=24)
def pages(url, n=15, **kw):
    for _ in range(n):
        s, j = L.get(url, **kw)
        if s != 200: print("status", s); return
        d = j.get("data", [])
        yield from d
        url = (j.get("paging") or {}).get("next"); kw = {"headers": kw["headers"]} if "headers" in kw else {}
        if not url or not d: return
        w = L.pdt(d[-1].get("timestamp") or d[-1].get("created_time"))
        if w and w < SINCE: return
def jenis(vid, w, other):
    if not vid: return other
    m = w.astimezone(L.MYT); m = m.hour * 60 + m.minute
    return "video overlay" if abs(m - 459) <= 20 or abs(m - 1329) <= 20 else "video lain"
def lapor(nama, rows):
    print("=====", nama, len(rows), "siaran")
    for key, lab in ((0, "jenis"), (1, "jam teks/gambar")):
        g = {}
        for t, w, v, l in rows:
            if v is None or (key and t.startswith("video")): continue
            g.setdefault(t if not key else "%02d-%02d" % ((h := w.astimezone(L.MYT).hour // 3 * 3), h + 3), []).append((v, l or 0))
        for k, a in sorted(g.items()):
            print(f"HASIL {nama} {lab} | {k} | n={len(a)} | median={S.median(x for x, _ in a):.0f} | purata={S.mean(x for x, _ in a):.0f} | like={S.mean(y for _, y in a):.1f}")
def ok(p, k="timestamp"):
    w = L.pdt(p.get(k)); return w if w and SINCE <= w <= CUT else None
def facebook():
    pid = os.environ["FB_PAGE_ID"]
    import ig_token
    tok = ig_token.get()
    rows = []
    for p in pages(f"{L.FB}/{pid}/posts", params={"fields": "id,created_time,attachments{media_type},reactions.summary(true).limit(0)", "since": int(SINCE.timestamp()), "limit": 50, "access_token": tok}):
        w = ok(p, "created_time")
        if not w: continue
        ms = " ".join(str(a.get("media_type", "")).lower() for a in (p.get("attachments") or {}).get("data", []))
        v = L.metric(L.get(f"{L.FB}/{p['id']}/insights", params={"metric": "post_media_view", "access_token": tok})[1], ("post_media_view",))
        t = jenis("video" in ms, w, "banyak gambar" if "album" in ms else "gambar" if ms else "teks")
        rows.append((t, w, v, p.get("reactions", {}).get("summary", {}).get("total_count")))
    lapor("Facebook", rows)
def instagram():
    import ig_token
    tok = ig_token.get(); uid = os.getenv("IG_USER_ID", "").strip() or "17841404089345637"; rows = []
    for p in pages(f"{L.FB}/{uid}/media", params={"fields": "id,timestamp,media_type,like_count", "limit": 50, "access_token": tok}):
        w = ok(p)
        if not w: continue
        v = L.metric(L.get(f"{L.FB}/{p['id']}/insights", params={"metric": "views", "access_token": tok})[1], ("views",))
        mt = p.get("media_type")
        rows.append((jenis(mt == "VIDEO", w, "carousel" if mt == "CAROUSEL_ALBUM" else "gambar"), w, v, p.get("like_count")))
    lapor("Instagram", rows)
def threads():
    import threads as th
    h = {"Authorization": "Bearer " + th.token(json.load(open("data/state.json")))}; rows = []
    for p in pages(f"{L.TH}/me/threads", params={"fields": "id,timestamp,media_type", "limit": 50, "since": int(SINCE.timestamp())}, headers=h):
        w = ok(p)
        if not w: continue
        j = L.get(f"{L.TH}/{p['id']}/insights", params={"metric": "views,likes"}, headers=h)[1]
        mt = p.get("media_type", "")
        rows.append((jenis(mt == "VIDEO", w, "teks" if mt == "TEXT_POST" else "carousel" if "CAROUSEL" in mt else "gambar" if mt == "IMAGE" else mt.lower()), w, L.metric(j, ("views",)), L.metric(j, ("likes",))))
    lapor("Threads", rows)
def lain():
    import zernio
    s, j = L.get(f"{zernio.BASE}/analytics", params={"limit": 100, "sortBy": "date", "order": "desc"}, headers=zernio._h())
    g = {"tiktok": [], "youtube": []}
    for p in j.get("posts") or j.get("data") or []:
        n = (p.get("platform") or "").lower(); a = p.get("analytics") or {}
        w = ok({"timestamp": p.get("publishedAt") or p.get("scheduledFor") or p.get("createdAt")})
        if n in g and w:
            mt = str(p.get("mediaType") or "video").lower()
            g[n].append((jenis(mt == "video", w, mt), w, a.get("views", a.get("impressions")), a.get("likes")))
    for n, r in g.items(): lapor(n, r)
for f in (facebook, instagram, threads, lain):
    try: f()
    except Exception as e: print("gagal", f.__name__, type(e).__name__)
