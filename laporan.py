"""Laporan analitik mingguan (Rabu & Ahad 8:17 malam MYT): satu gambar infografik + caption berpaut, dipin dan dikemas kini di tempat yang sama.
Baca sahaja daripada API (tiada AI, tiada kos kredit). `python laporan.py sample` = hantar contoh (tidak dipin, tidak simpan keadaan)."""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import io, json, os, re, sys, html
from datetime import datetime, timedelta, timezone
import requests

MYT = timezone(timedelta(hours=8))
NOW = datetime.now(timezone.utc)
SINCE = NOW - timedelta(days=7)
WIDE = None  # tempoh kutipan lebih panjang untuk analisa style/tema (Instagram, Threads, TikTok, YouTube)
STYLE_MULAI = datetime(2026, 11, 1, tzinfo=MYT)  # style ikut slot jadual tetap hanya sah selepas automasi bermula


def _since():
    return WIDE or SINCE
FB = "https://graph.facebook.com/v21.0"
TH = "https://graph.threads.net/v1.0"
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "laporan_state.json")
DEBUG = os.getenv("LAPORAN_DEBUG") == "1"
NOTES = []
PLAT = ["Facebook", "Instagram", "Threads", "TikTok", "YouTube", "Telegram"]


def dbg(*a):
    if DEBUG:
        print("[debug]", *a)


def tg(method, **kw):
    return requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}", timeout=60, **kw)


def pdt(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00").replace("+0000", "+00:00"))
    except Exception:
        return None


def title_of(t):
    t = re.sub(r"(?i)^\s*(amboi\.*\s*|ramai terlepas video ni\.*\s*)", "", (t or "").strip().split("\n")[0])
    return t.strip(" ,.-:;") or "(tanpa tajuk)"


def find_num(o, keys):
    if isinstance(o, dict):
        for k in keys:
            if isinstance(o.get(k), (int, float)):
                return o[k]
        for v in o.values():
            r = find_num(v, keys)
            if r is not None:
                return r
    elif isinstance(o, list):
        for v in o:
            r = find_num(v, keys)
            if r is not None:
                return r
    return None


def metric(j, names):
    """Nilai metrik daripada jawapan insight Meta {data:[{name,values:[{value}]}]}."""
    for d in (j or {}).get("data", []):
        if d.get("name") in names:
            v = d.get("values") or []
            if v and isinstance(v[0].get("value"), (int, float)):
                return v[0]["value"]
            if d.get("total_value", {}).get("value") is not None:
                return d["total_value"]["value"]
    return None


def get(url, **kw):
    r = requests.get(url, timeout=40, **kw)
    try:
        j = r.json()
    except Exception:
        j = {}
    return r.status_code, j


def pages(url, params, headers=None, maxp=10, since=None):
    """Baca semua halaman siaran sehingga lepas tempoh SINCE (dahulu hanya 50 terkini)."""
    out = []
    for _ in range(maxp):
        r = requests.get(url, params=params, headers=headers, timeout=40)
        try:
            j = r.json()
        except Exception:
            break
        d = j.get("data", [])
        out += d
        nxt = (j.get("paging") or {}).get("next")
        last = pdt((d[-1].get("timestamp") or d[-1].get("created_time") or "")) if d else None
        if not nxt or not d or (last and last < (since or SINCE)):
            break
        url, params = nxt, None
    return out


# ---------- pengumpul data: (pengikut, [siaran]) ; siaran = dict(plat, title, url, views, likes, when) ----------
def facebook():
    import fb
    pid = os.environ["FB_PAGE_ID"]
    tok = None
    if os.environ.get("IG_INSIGHTS_TOKEN"):
        try:
            import ig_token
            tok = ig_token.get()  # token Page kekal yang ada kebenaran baca statistik
        except Exception:
            tok = None
    if not tok:
        tok = fb.page_token(pid, os.environ["FB_PAGE_TOKEN"])
    s, j = get(f"{FB}/{pid}", params={"fields": "followers_count,fan_count", "access_token": tok})
    fol = j.get("followers_count") or j.get("fan_count")
    fbd = pages(f"{FB}/{pid}/posts", {"fields": "id,message,created_time,permalink_url,attachments{media_type},reactions.summary(true).limit(0),comments.summary(true).limit(0)",
                                      "since": int(SINCE.timestamp()), "limit": 100, "access_token": tok})
    posts, miss = [], 0
    for p in fbd:
        v = None
        for m in ("post_media_view", "post_impressions", "post_impressions_unique", "post_video_views", "post_total_media_view_unique"):
            s2, j2 = get(f"{FB}/{p['id']}/insights", params={"metric": m, "access_token": tok})
            v = metric(j2, (m,))

            if v is not None:
                break
        if v is None:
            miss += 1
        vid = any("video" in str(a.get("media_type", "")).lower() for a in (p.get("attachments") or {}).get("data", []))
        att = (p.get("attachments") or {}).get("data", [])
        posts.append(dict(plat="Facebook", vid=vid, kind=("video" if vid else ("gambar" if att else "teks")), title=title_of(p.get("message")), url=p.get("permalink_url"), views=v,
                          likes=(p.get("reactions") or {}).get("summary", {}).get("total_count"), when=pdt(p.get("created_time"))))
    if miss:
        NOTES.append(f"Facebook: views {miss} siaran tak tersedia")
    return fol, posts


def instagram():
    import ig_token
    tok = ig_token.get() if os.getenv("IG_INSIGHTS_TOKEN") else None
    if not tok:
        import instagram as ig
        tok = ig._tok()
    uid = os.getenv("IG_USER_ID", "").strip() or "17841404089345637"
    s, j = get(f"{FB}/{uid}", params={"fields": "followers_count", "access_token": tok})
    fol = j.get("followers_count")
    igd = pages(f"{FB}/{uid}/media", {"fields": "id,caption,permalink,timestamp,media_type,like_count,comments_count", "limit": 100, "access_token": tok}, maxp=40, since=_since())
    posts, miss = [], 0
    for p in igd:
        w = pdt(p.get("timestamp"))
        if not w or w < _since():
            continue
        v = None
        for m in ("views", "reach"):
            s2, j2 = get(f"{FB}/{p['id']}/insights", params={"metric": m, "access_token": tok})
            v = metric(j2, (m,))
            if v is not None:
                break
        if v is None:
            miss += 1
        posts.append(dict(plat="Instagram", vid=(p.get("media_type") == "VIDEO"), kind=("video" if p.get("media_type") == "VIDEO" else "gambar"), title=title_of(p.get("caption")), url=p.get("permalink"), views=v, likes=p.get("like_count"), when=w))
    if miss:
        NOTES.append(f"Instagram: views {miss} siaran tak tersedia")
    return fol, posts


def threads():
    import threads as th
    full = json.load(open("data/state.json")) if os.path.exists("data/state.json") else {}
    tok = th.token(full)
    h = {"Authorization": f"Bearer {tok}"}
    s, j = get(f"{TH}/me/threads_insights", params={"metric": "followers_count"}, headers=h)
    fol = metric(j, ("followers_count",))
    if fol is None:
        fol = find_num(j, ("total_value", "value", "followers_count"))
    thd = pages(f"{TH}/me/threads", {"fields": "id,text,permalink,timestamp,media_type", "limit": 100, "since": int(_since().timestamp())}, headers=h, maxp=40, since=_since())
    posts = []
    for p in thd:
        w = pdt(p.get("timestamp"))
        if not w or w < _since():
            continue
        s2, j2 = get(f"{TH}/{p['id']}/insights", params={"metric": "views,likes"}, headers=h)
        mt = p.get("media_type")
        posts.append(dict(plat="Threads", vid=(mt == "VIDEO"), kind=("video" if mt == "VIDEO" else ("teks" if mt == "TEXT_POST" else "gambar")), title=title_of(p.get("text")), url=p.get("permalink"), views=metric(j2, ("views",)), likes=metric(j2, ("likes",)), when=w))
    return fol, posts


def zernio_all():
    import zernio
    acc = zernio.accounts()
    items = []
    for pg in range(1, 8):
        s, j = get(f"{zernio.BASE}/analytics", params={"limit": 100, "page": pg, "sortBy": "date", "order": "desc"}, headers=zernio._h())
        got = j.get("posts") or j.get("data") or []
        items += got
        if len(got) < 100 or pg >= ((j.get("pagination") or {}).get("pages") or 1):
            break
    if DEBUG and items:
        dbg("kunci siaran Zernio:", sorted(items[0].keys()))
        dbg("contoh:", json.dumps(items[0], default=str)[:900])
    posts = {"TikTok": [], "YouTube": []}
    for p in items:
        name = {"tiktok": "TikTok", "youtube": "YouTube"}.get((p.get("platform") or "").lower())
        if not name:
            continue
        w = pdt(p.get("publishedAt") or p.get("publishDate") or p.get("publishedDate") or p.get("createdAt") or p.get("scheduledFor"))
        if not w or w < _since():
            continue
        a = p.get("analytics") or {}
        posts[name].append(dict(plat=name, vid=True, kind="video", title=title_of(p.get("content") or p.get("title")),
                                url=p.get("platformPostUrl") or p.get("postUrl") or p.get("url") or p.get("permalink"),
                                views=a.get("views", a.get("impressions")), likes=a.get("likes"), when=w))
    fol = {}
    for name, key in (("TikTok", "tiktok"), ("YouTube", "youtube")):
        if key in acc:
            s, j = get(f"{zernio.BASE}/accounts/follower-stats", params={"accountIds": acc[key]}, headers=zernio._h())
            if DEBUG:
                dbg("pengikut", name, json.dumps(j, default=str)[:500])
            fol[name] = find_num(j, ("currentFollowers", "followerCount", "followersCount", "followers", "current"))
    return fol, posts


def telegram_members():
    ch = os.getenv("TELEGRAM_CHANNEL", "").strip() or "@kenaliemas"
    j = tg("getChatMemberCount", data={"chat_id": ch}).json()
    return j.get("result")


def collect():
    fol, posts = {}, []

    def run(name, fn):
        try:
            return fn()
        except Exception as e:
            NOTES.append(f"{name}: gagal ({str(e)[:60]})")
            return None
    for name, fn in (("Facebook", facebook), ("Instagram", instagram), ("Threads", threads)):
        r = run(name, fn)
        if r:
            fol[name] = r[0]
            posts += r[1]
    r = run("Zernio", zernio_all)
    if r:
        fol.update(r[0])
        for k in r[1]:
            posts += r[1][k]
    t = run("Telegram", telegram_members)
    if t:
        fol["Telegram"] = t
    return fol, posts


# ---------- imej ----------
BG, GOLD, RED, WHITE, GREY = (34, 8, 10), (245, 197, 66), (200, 40, 40), (255, 255, 255), (190, 170, 160)


def font(sz, bold=True):
    from PIL import ImageFont
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def logo(im, d, name, x, y, sz=44):
    """Logo ringkas (dilukis dengan kod) setiap platform dalam warna jenamanya."""
    from PIL import Image, ImageDraw
    r = sz // 5
    if name == "Facebook":
        d.ellipse([x, y, x + sz, y + sz], fill=(24, 119, 242))
        f = font(int(sz * 0.95))
        d.text((x + sz * 0.56 - d.textlength("f", font=f) / 2, y - sz * 0.02), "f", font=f, fill=WHITE)
    elif name == "Instagram":
        g = Image.new("RGB", (sz, sz))
        gd = ImageDraw.Draw(g)
        for i in range(sz):
            t = i / sz
            gd.line([(0, i), (sz, i)], fill=(int(131 + 120 * t), int(58 + 60 * t), int(180 - 140 * t)))
        m = Image.new("L", (sz, sz), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, sz - 1, sz - 1], r * 2, fill=255)
        im.paste(g, (x, y), m)
        c, w = sz / 2, max(3, sz // 14)
        d.rounded_rectangle([x + sz * .2, y + sz * .2, x + sz * .8, y + sz * .8], sz * .2, outline=WHITE, width=w)
        d.ellipse([x + c - sz * .13, y + c - sz * .13, x + c + sz * .13, y + c + sz * .13], outline=WHITE, width=w)
        d.ellipse([x + sz * .64, y + sz * .24, x + sz * .72, y + sz * .32], fill=WHITE)
    elif name == "Threads":
        d.ellipse([x, y, x + sz, y + sz], fill=(0, 0, 0), outline=(200, 200, 200), width=2)
        f = font(int(sz * 0.7))
        d.text((x + sz / 2 - d.textlength("@", font=f) / 2, y + sz * 0.1), "@", font=f, fill=WHITE)
    elif name == "TikTok":
        d.rounded_rectangle([x, y, x + sz, y + sz], r * 2, fill=(0, 0, 0), outline=(90, 90, 90), width=1)
        f = font(int(sz * 0.8))
        tx = x + sz / 2 - d.textlength("♪", font=f) / 2
        d.text((tx - 2, y + sz * .06 - 2), "♪", font=f, fill=(37, 244, 238))
        d.text((tx + 2, y + sz * .06 + 2), "♪", font=f, fill=(254, 44, 85))
        d.text((tx, y + sz * .06), "♪", font=f, fill=WHITE)
    elif name == "YouTube":
        d.rounded_rectangle([x, y + sz * .14, x + sz, y + sz * .86], sz * .22, fill=(255, 0, 0))
        d.polygon([(x + sz * .4, y + sz * .32), (x + sz * .4, y + sz * .68), (x + sz * .7, y + sz * .5)], fill=WHITE)
    elif name == "Telegram":
        d.ellipse([x, y, x + sz, y + sz], fill=(39, 167, 231))
        d.polygon([(x + sz * .2, y + sz * .49), (x + sz * .8, y + sz * .24), (x + sz * .68, y + sz * .78), (x + sz * .48, y + sz * .6), (x + sz * .38, y + sz * .72), (x + sz * .38, y + sz * .56)], fill=WHITE)
        d.line([(x + sz * .38, y + sz * .56), (x + sz * .8, y + sz * .24)], fill=(39, 167, 231), width=1)


def fit(d, text, f, w):
    if d.textlength(text, font=f) <= w:
        return text
    while text and d.textlength(text + "…", font=f) > w:
        text = text[:-1]
    return text + "…"


def fmt(n):
    return "—" if n is None else f"{int(n):,}"


def delta(cur, prev):
    if cur is None or prev in (None, 0):
        return None
    return (cur - prev), (cur - prev) / prev * 100


GRN, REDC, GRYC = (90, 220, 120), (255, 110, 110), (160, 150, 150)


def vdelta(cur, prev):
    """Views: % jika views lepas >=100; jika kecil tunjuk jumlah views (elak 4550%). 0 = kelabu."""
    if cur is None or prev is None:
        return None
    diff = cur - prev
    if diff == 0:
        return "▬ 0", GRYC
    small = prev < 100
    txt = f"{diff:+,}".replace("+", "+") if small else f"{abs(diff) / prev * 100:.0f}%"
    if small:
        return ("▲ " if diff > 0 else "▼ ") + (f"+{diff:,}" if diff > 0 else f"{diff:,}".replace("-", "")), GRN if diff > 0 else REDC
    if round(abs(diff) / prev * 100) == 0:
        return "▬ 0%", GRYC
    return ("▲ " if diff > 0 else "▼ ") + txt, GRN if diff > 0 else REDC


LINEC = {"TikTok": (37, 244, 238), "Telegram": (42, 171, 238), "Instagram": (255, 105, 180), "Facebook": (80, 140, 255),
         "Threads": (230, 230, 230), "YouTube": (255, 70, 70)}


def weekly(hist, fol):
    """hist: [{'date': iso, 'f': {plat: n}}]. Satu titik setiap laporan (Rabu, Ahad), 6 terkini; laporan semasa disertakan."""
    pts = list(hist) + [{"date": NOW.isoformat(), "f": {k: v for k, v in fol.items() if v is not None}}]
    day = {}
    for h in pts:
        dt = datetime.fromisoformat(h["date"]).astimezone(MYT)
        day[dt.date()] = (dt, h["f"])
    return [day[k] for k in sorted(day)][-6:]


def follower_graph(im, d, fol, hist, y0=128, y1=764):
    from PIL import Image, ImageDraw
    W = im.size[0]
    pts = weekly(hist, fol)
    d.text((48, y0), "FOLLOWER", font=font(30), fill=WHITE)
    d.text((48 + d.textlength("FOLLOWER", font=font(30)) + 16, y0 + 7), "naik turun 4 minggu terkini", font=font(22, False), fill=GREY)
    cx0, cx1, cy0, cy1 = 100, 735, y0 + 46, y1 - 30
    base = pts[0][1]
    ser = {p: [((f.get(p) or 0) / base[p] - 1) * 100 if base.get(p) else 0 for _, f in pts] for p in LINEC if base.get(p)}
    vmin = min(min(v) for v in ser.values()); vmax = max(max(v) for v in ser.values())
    span = max(vmax - vmin, 0.5)
    T = lambda v: (abs(v) ** 0.6) * (1 if v >= 0 else -1)  # skala dimampatkan supaya perubahan kecil (TikTok) tetap nampak
    lo, hi = T(min(vmin, 0)) - 0.12, max(T(vmax) + 0.25, T(1.0) + 0.1)
    Y = lambda v: cy1 - (T(v) - lo) / (hi - lo) * (cy1 - cy0)
    X = lambda i: cx0 + 30 + i * ((cx1 - cx0 - 60) / max(len(pts) - 1, 1)) if len(pts) > 1 else cx0 + 30
    cand = [0, 0.5, 1, 2, 3, 5, 8, 12, 20, 30, 50]
    tv = [c for c in cand if c <= vmax + 0.01 and (len([x for x in cand if x <= vmax + 0.01]) <= 5 or c in (0, 1, 2, 5, 12, 30))] or [0]
    if vmin < 0: tv = [-1] + tv
    S = 3
    g = Image.new("RGBA", (W * S, (y1 + 4) * S), (0, 0, 0, 0)); gd = ImageDraw.Draw(g)
    ticks = [v for v in tv if cy0 - 6 <= Y(v) <= cy1 + 2]
    for v in ticks:
        gd.line([cx0 * S, Y(v) * S, cx1 * S, Y(v) * S], fill=(190, 170, 160, 255) if v == 0 else (110, 50, 50, 255), width=(4 if v == 0 else 2) * S)
    for p, vs in ser.items():
        xy = [(X(i) * S, Y(val) * S) for i, val in enumerate(vs)]
        gd.line(xy, fill=LINEC[p], width=int(3.5 * S), joint="curve")
        for x, yv in xy:
            r = 3.5 * S
            gd.ellipse([x - r, yv - r, x + r, yv + r], fill=LINEC[p])
    g = g.resize((W, y1 + 4), Image.LANCZOS)
    im.paste(g, (0, 0), g)
    d = ImageDraw.Draw(im)
    for v in ticks:
        d.text((48, Y(v) - 11), (f"{v:g}%"), font=font(17, False), fill=GREY)
    for i, (dt, _) in enumerate(pts):
        d.text((X(i) - 20, cy1 + 10), f"{dt:%d/%m}", font=font(18, False), fill=GREY)
    # nombor kenaikan seminggu terus atas titik (elak bertindih)
    lf = font(19)
    for i in range(1, len(pts)):
        items = []
        for p in ser:
            ch = (pts[i][1].get(p) or 0) - (pts[i - 1][1].get(p) or 0)
            items.append([Y(ser[p][i]), ch, p])
        items.sort(key=lambda t: t[0])
        pos = []
        for it in items:
            pos.append(max(it[0] - 24, (pos[-1] + 21) if pos else cy0 - 8))
        lim = cy1 - 14
        for k in range(len(pos) - 1, -1, -1):
            pos[k] = min(pos[k], lim - (len(pos) - 1 - k) * 21)
        for it, ly in zip(items, pos):
            ch = it[1]
            txt = f"+{ch:,}" if ch > 0 else (f"{ch:,}".replace("-", "−") if ch < 0 else "0")
            d.text((X(i), ly + 10), txt, font=lf, fill=LINEC[it[2]] if ch != 0 else GRYC, anchor="mm", stroke_width=4, stroke_fill=BG)
    # lajur kanan: follower paling ramai di atas
    last = pts[-1][1]
    order = sorted(ser, key=lambda p: -(last.get(p) or 0))
    gap = min(64, (cy1 - cy0 - 20) / max(len(order) - 1, 1))
    y = cy0 + 10
    for p in order:
        d.line([762, y + 1, 790, y + 1], fill=LINEC[p], width=5)
        logo(im, d, p, 796, int(y - 16), 32)
        d.text((836, y - 20), f"{last.get(p) or 0:,}", font=font(22), fill=WHITE)
        tot = (last.get(p) or 0) - base[p]
        if len(pts) < 2:
            d.text((836, y + 3), f"data pertama {pts[0][0]:%d/%m}", font=font(15, False), fill=GREY)
        else:
            d.text((836, y + 3), ("▲ +" if tot > 0 else ("▼ " if tot < 0 else "▬ ")) + f"{abs(tot):,} sejak {pts[0][0]:%d/%m}", font=font(15, False), fill=GRN if tot > 0 else (REDC if tot < 0 else GRYC))
        y += gap
    if len(pts) < 2:
        d.text(((cx0 + cx1) // 2, (cy0 + cy1) // 2 - 40), "Data pertama. Garis mula bergerak", font=font(22, False), fill=GREY, anchor="mm")
        d.text(((cx0 + cx1) // 2, (cy0 + cy1) // 2 - 12), "selepas laporan seterusnya.", font=font(22, False), fill=GREY, anchor="mm")


def follower_minis(im, d, fol, hist, y0=128, y1=764):
    """6 kad kecil, satu platform satu graf (skala sendiri), ikut follower paling ramai. Nombor kenaikan minggu terus atas titik."""
    from PIL import Image, ImageDraw
    pts = weekly(hist, fol)
    d.text((48, y0), "FOLLOWER", font=font(30), fill=WHITE)
    d.text((48 + d.textlength("FOLLOWER", font=font(30)) + 16, y0 + 7), "setiap titik = satu laporan · nombor atas titik = tambah/kurang sejak laporan lepas", font=font(19, False), fill=GREY)
    last = pts[-1][1]
    order = sorted([p for p in LINEC if (last.get(p) is not None)], key=lambda p: -(last.get(p) or 0))
    cw, gx = 311, 22
    top = y0 + 46
    ch = (y1 - top - 16) // 2
    S = 3
    for i, p in enumerate(order):
        x, y = 48 + (i % 3) * (cw + gx), top + (i // 3) * (ch + 16)
        d.rounded_rectangle([x, y, x + cw, y + ch], 20, fill=(70, 16, 18), outline=(120, 40, 40), width=2)
        logo(im, d, p, x + 16, y + 14, 36)
        d.text((x + 62, y + 20), LBL.get(p, p), font=font(21, False), fill=GREY)
        d.text((x + 16, y + 58), fmt(last.get(p)), font=font(40), fill=WHITE)
        vals = [(f.get(p) if f.get(p) is not None else None) for _, f in pts]
        first = next((v for v in vals if v is not None), None)
        tot = (last.get(p) or 0) - (first or 0)
        if len(pts) > 1:
            txt = ("▲ +" if tot > 0 else ("▼ " if tot < 0 else "▬ ")) + f"{abs(tot):,}"
            d.text((x + cw - 16 - d.textlength(txt, font=font(19)), y + 70), txt, font=font(19), fill=GRN if tot > 0 else (REDC if tot < 0 else GRYC))
        # carta kecil
        px0, px1, py0, py1 = x + 30, x + cw - 30, y + 118, y + ch - 50
        nums = [v for v in vals if v is not None]
        lo, hi = min(nums), max(nums)
        if hi == lo:
            lo, hi = lo - 1, hi + 1
        pad = (hi - lo) * 0.28
        Yv = lambda v: py1 - (v - lo) / (hi - lo + pad) * (py1 - py0)
        Xv = lambda k: (px0 + k * (px1 - px0) / (len(pts) - 1)) if len(pts) > 1 else (px0 + px1) / 2
        g = Image.new("RGBA", (cw * S, ch * S), (0, 0, 0, 0)); gd = ImageDraw.Draw(g)
        xy = [((Xv(k) - x) * S, (Yv(v) - y) * S) for k, v in enumerate(vals) if v is not None]
        if len(xy) > 1:
            gd.line(xy, fill=LINEC[p], width=int(4 * S), joint="curve")
        for qx, qy in xy:
            r = 5 * S
            gd.ellipse([qx - r, qy - r, qx + r, qy + r], fill=LINEC[p])
        g = g.resize((cw, ch), Image.LANCZOS)
        im.paste(g, (x, y), g)
        for k, v in enumerate(vals):
            if v is None:
                continue
            d.text((Xv(k), py1 + 20), str(pts[k][0].day), font=font(19, True), fill=(235, 225, 215), anchor="mm")
            d.text((Xv(k), py1 + 38), ["Jan","Feb","Mac","Apr","Mei","Jun","Jul","Ogo","Sep","Okt","Nov","Dis"][pts[k][0].month - 1], font=font(13, False), fill=GREY, anchor="mm")
            if k > 0 and vals[k - 1] is not None:
                c = v - vals[k - 1]
                t, col = (f"+{c:,}", GRN) if c > 0 else ((f"−{abs(c):,}", REDC) if c < 0 else ("0", GRYC))
                d.text((Xv(k), Yv(v) - 18), t, font=font(18), fill=col, anchor="mm", stroke_width=3, stroke_fill=(70, 16, 18))
        if len(pts) < 2:
            d.text((x + cw // 2, py0 + 20), "data pertama", font=font(17, False), fill=GREY, anchor="mm")



def jenis_agg(posts, min_age_h=48):
    """Purata views setiap siaran ikut jenis, dalam platform yang sama; siaran umur >= 2 hari sahaja."""
    out = {}
    for p in posts:
        if p["plat"] == "Facebook" or p.get("views") is None or not p.get("when"):
            continue
        if (NOW - p["when"]) < timedelta(hours=min_age_h):
            continue
        k = p.get("kind") or ("video" if p.get("vid") else "gambar")
        out.setdefault(p["plat"], {}).setdefault(k, []).append(p["views"])
    return {pl: {k: (sum(v) / len(v), len(v)) for k, v in d.items()} for pl, d in out.items()}


def jenis_section(im, d, y, top, fol=None):
    """top = {platform: [(nama style, purata views, bilangan siaran), ...]} sudah disusun, 3 teratas."""
    d.text((48, y), "STYLE POSTING PALING TINGGI", font=font(28), fill=WHITE)
    y += 42
    d.text((48, y), "3 teratas bagi setiap platform · emas = paling banyak views · angka = purata views setiap siaran", font=font(17, False), fill=GREY)
    y += 34
    cw, ch, gx, gy = 486, 178, 24, 16
    order = sorted(("Instagram", "Threads", "TikTok", "YouTube"), key=lambda p: -((fol or {}).get(p) or 0))  # paling ramai follower di atas
    for i, pl in enumerate(order):
        x = 48 + (i % 2) * (cw + gx)
        yy = y + (i // 2) * (ch + gy)
        d.rounded_rectangle([x, yy, x + cw, yy + ch], 18, fill=(74, 14, 18), outline=(120, 40, 40), width=2)
        logo(im, d, pl, x + 16, yy + 12, 30)
        d.text((x + 56, yy + 14), LBL.get(pl, pl), font=font(21, False), fill=WHITE)
        rows = top.get(pl) or []
        if not rows:
            d.text((x + 20, yy + 80), "belum cukup data", font=font(18, False), fill=(150, 130, 120))
            continue
        mx = rows[0][1] or 1
        for k, (nm, v, n) in enumerate(rows[:3]):
            ry = yy + 56 + k * 38
            win = k == 0
            lab = nm + (" *" if n < 5 else "")
            bw = max(int(d.textlength(lab, font=font(16)) + d.textlength(fmt(round(v)), font=font(18)) + 60), int((cw - 40) * v / mx))
            d.rounded_rectangle([x + 16, ry, x + 16 + bw, ry + 30], 9, fill=GOLD if win else (150, 45, 45))
            tc = (34, 8, 10) if win else WHITE
            d.text((x + 28, ry + 15), nm + (" *" if n < 5 else ""), font=font(16), fill=tc, anchor="lm")
            d.text((x + 16 + bw - 10, ry + 15), fmt(round(v)), font=font(18), fill=tc, anchor="rm")
    y += 2 * ch + gy + 10
    d.text((48, y), "* kurang 5 siaran, belum pasti.  Siaran umur 2 hari ke atas.  Facebook tak dimasukkan (views hampir kosong).", font=font(15, False), fill=GREY)
    return y + 28


# ---------- style posting paling tinggi ----------
PIC_SLOT = [(7, 9, "Kata Semangat"), (8, 9, "Harga GAP"), (8, 39, "Harga Emas Fizikal"), (10, 9, "Item PG"), (13, 9, "Berita Emas"),
            (15, 9, "Testimoni"), (16, 9, "Harga PG Jewel"), (18, 9, "Item PG Jewel"), (20, 9, "Post Info"), (21, 9, "Ilmu Emas"), (22, 39, "Item PG")]
VID_SLOT = [(7, 39, "Video overlay"), (22, 9, "Video overlay"), (11, 15, "Video baru"), (23, 15, "Video baru"),
            (13, 0, "Video ulangan"), (19, 39, "Video ulangan")]
JENIS_NAMA = {"video muka": "Video muka", "bercakap": "Video muka", "video lama": "Video muka", "voice over": "Voice over", "overlay": "Video overlay", "carousel video": "Video carousel",
              "3d": "Video 3D", "kartun": "Video kartun", "lain": "Video lain"}
JENIS_LOG = "data/jenis_log.json"


def _nearest(slots, w, tol=40):
    m = w.astimezone(MYT)
    t = m.hour * 60 + m.minute
    best = min(slots, key=lambda x: abs(x[0] * 60 + x[1] - t))
    return best[2] if abs(best[0] * 60 + best[1] - t) <= tol else None


def jenis_log_map():
    try:
        rows = json.load(open(JENIS_LOG, encoding="utf-8"))
    except Exception:
        return {}
    m = {re.sub(r"\W+", "", r["caption"].lower())[:28]: (r.get("jenis") or "").strip().lower() for r in rows if r.get("caption")}
    try:  # jenis yang ditekan pada butang di MEDIA APPROVAL (disimpan pada rekod video)
        for v in json.load(open("data/state.json", encoding="utf-8")).get("relay", {}).get("vids", {}).values():
            c = v.get("capf") or v.get("cap") or ""
            if v.get("jenis") and c:
                m.setdefault(re.sub(r"\W+", "", c.lower())[:28], v["jenis"].strip().lower())
    except Exception:
        pass
    return m


def style_of(p, lm):
    """Nama style siaran; None jika tak dapat dikenal pasti."""
    kind = p.get("kind") or ("video" if p.get("vid") else "gambar")
    if kind == "teks":
        return "Teks sahaja"
    if kind == "video":
        key = re.sub(r"\W+", "", (p.get("title") or "").lower())[:28]
        j = lm.get(key)
        if j in JENIS_NAMA:
            return JENIS_NAMA[j]
        n = _nearest(VID_SLOT, p["when"])
        if n == "Video overlay":
            return n
        if p["plat"] in ("TikTok", "YouTube"):
            return None  # gaya video baru/ulangan bukan gaya; tunggu catatan jenis
        return "Video (jenis belum direkod)"  # baru/ulangan hanya jam siaran, bukan gaya video
    n = _nearest(PIC_SLOT, p["when"])
    return f"Gambar {n}" if n else None


def pool_kemas(st, posts):
    """Simpan views siaran berumur 2 hari ke atas, kumpul sehingga 28 hari supaya sampel bertambah."""
    pool = st.setdefault("pool", {})
    lm = jenis_log_map()
    for p in posts:
        if p["plat"] not in ("TikTok", "Instagram", "Threads", "YouTube") or p.get("views") is None or not p.get("when"):
            continue
        if (NOW - p["when"]) < timedelta(hours=48):
            continue
        nm = style_of(p, lm) if p["when"] >= STYLE_MULAI else None
        if nm:
            pool[f'{p["plat"]}|{p["when"].isoformat()}'] = [nm, p["views"], p["when"].isoformat()]
    # video lama di luar tetingkap kutipan: guna tpool (tajuk + views tersimpan) supaya jenis yang baru direkod turut dikira
    for k, v in (st.get("tpool") or {}).items():
        plat = k.split("|", 1)[0]
        if plat not in ("TikTok", "YouTube") or k in pool:
            continue
        try:
            w = datetime.fromisoformat(v[2])
        except Exception:
            continue
        if (NOW - w) < timedelta(hours=48) or w < STYLE_MULAI:
            continue
        nm = style_of({"plat": plat, "kind": "video", "title": v[3], "when": w}, lm)
        if nm:
            pool[k] = [nm, v[1], v[2]]
    return pool


def _med(v):
    """Views video yang biasa (median): satu video viral tak menarik angka naik."""
    v = sorted(v)
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


def jenis_top(pool):
    g = {}
    for k, (nm, v, w) in pool.items():
        g.setdefault(k.split("|")[0], {}).setdefault(nm, []).append(v)
    out = {p: [] for p in ('TikTok', 'Instagram', 'Threads', 'YouTube')}
    for pl, d in g.items():
        rows = [(nm, _med(v), len(v)) for nm, v in d.items() if len(v) >= 2 and not nm.startswith("Video (jenis")]
        rows.sort(key=lambda r: -r[1])
        out[pl] = rows[:3]
    return out


# ---------- topik hook video ----------
TOPIK = [("Scam & skim pelaburan", ("scam", "penipuan", "skim", "janji", "pulangan", "diserah", "ditahan", "bekukan")),
         ("Berita & isu semasa", ("bank", "atm", "kecoh", "panik", "terganggu", "berita")),
         ("ASB & dividen", ("asb", "dividen")),
         ("Gaji & duit", ("gaji", "duit", "simpanan masih", "belanja", "rm100", "deposit")),
         ("Anak & keluarga", ("anak", "ibu", "sekolah", "universiti", "keluarga")),
         ("Raya & musim", ("raya",)),
         ("Gadai", ("gadai", "tebus")),
         ("Harga emas", ("harga emas", "murah", "mahal")),
         ("Simpan emas (umum)", ("simpan emas", "akaun gap", "gap", "dealer", "dinar", "emas"))]


# Video bukan emas: tiada satu pun perkataan emas/duit dalam tajuk. Dilabel automatik, dan dijejak berasingan
# (tidak masuk cadangan tema emas). Tambah kategori baharu di sini bila ada video bukan emas jenis lain.
EMAS_ISYARAT = ("emas", "gap", "dinar", "simpan", "duit", "wang", "gaji", "rm", "ringgit", "bank", "asb", "dividen", "harga", "scam",
                "skim", "labur", "pelaburan", "untung", "rugi", "dealer", "public gold", "gadai", "tebus", "kaya", "saham", "kewangan",
                "shukriee", "publicgold", "gold", "pg", "pg1m", "jewel", "keperluan", "bijak", "masa depan")
BUKAN_EMAS = [("Bukan emas: keluarga & bercuti", ("cuti", "percutian", "melancong", "travel", "holiday", "trip", "family", "keluarga",
                                                   "genting", "salji", "hotel", "pantai", "jalan-jalan", "europe", "tersayang", "hari kedua",
                                                   "hari pertama", "hari ketiga")),
              ("Bukan emas: makanan", ("makan", "makanan", "resepi", "sedap", "kopi", "restoran")),
              ("Bukan emas: motivasi & agama", ("doa", "solat", "syukur", "motivasi", "sabar", "rezeki", "jumaat", "ustaz"))]


def adakah_bukan_emas(nm):
    return (nm or "").startswith("Bukan emas")


def topik_of(title):
    t = (title or "").lower()
    # bukan emas: tiada satu pun isyarat emas/duit DAN ada kata kunci jelas. Selainnya ikut tema emas, atau kekal "Lain".
    if t.strip() and not any(re.search(r"\b" + re.escape(k), t) for k in EMAS_ISYARAT):
        for nm, ks in BUKAN_EMAS:
            if any(re.search(r"\b" + re.escape(k), t) for k in ks):
                return nm
    for nm, ks in TOPIK:
        if any(re.search(r"\b" + re.escape(k), t) for k in ks):
            return nm
    return None


def topik_kemas(st, posts):
    tp = st.setdefault("tpool", {})
    for p in posts:
        if p["plat"] not in ("TikTok", "Instagram", "Threads", "YouTube") or p.get("kind") != "video":
            continue
        if p.get("views") is None or not p.get("when") or (NOW - p["when"]) < timedelta(hours=48):
            continue
        tp[f'{p["plat"]}|{p["when"].isoformat()}'] = [topik_of(p.get("title")) or "Lain", p["views"], p["when"].isoformat(), (p.get("title") or "")[:90], p.get("url") or ""]
    return tp


# Video viral musim (bukan tema): dikecualikan daripada purata tema supaya gambar dan cadangan sama. Tambah ID video di sini.
KECUALI = ("7695439494861884679",)  # TikTok gunung emas hantaran kahwin (viral selebriti)


def topik_top(tp):
    """Bagi setiap platform: 2 tema terbaik, video terbaik, serta semua tema dan contoh video bagi setiap tema."""
    out = {}
    for pl in ("TikTok", "Instagram", "Threads", "YouTube"):
        items = [v for k, v in tp.items() if k.startswith(pl + "|")]
        g, ex_hi, ex_lo, vids = {}, {}, {}, {}
        bukan = {}
        for it in items:
            nm, views, w, title = it[0], it[1], it[2], it[3]
            url = it[4] if len(it) > 4 else ""
            if any(x in url for x in KECUALI):
                continue
            if nm == "Lain" or not title or "tanpa tajuk" in title:
                continue
            if adakah_bukan_emas(nm):
                bukan.setdefault(nm, []).append(views)
                continue
            g.setdefault(nm, []).append(views)
            vids.setdefault(nm, []).append((title, views, url))
            if nm not in ex_hi or views > ex_hi[nm][1]:
                ex_hi[nm] = (title, views, url)
            if nm not in ex_lo or views < ex_lo[nm][1]:
                ex_lo[nm] = (title, views, url)
        allr = sorted(((nm, _med(v), len(v)) for nm, v in g.items() if len(v) >= 2), key=lambda r: -r[1])
        items = [it for it in items if not any(x in (it[4] if len(it) > 4 else "") for x in KECUALI)]
        tit = [it for it in items if it[3] and "tanpa tajuk" not in it[3]]
        best = max(tit, key=lambda v: v[1]) if tit else None
        avg = (sum(it[1] for it in items) / len(items)) if items else 0
        med, ex = {}, {}
        for nm, vl in vids.items():
            vs = sorted(x[1] for x in vl)
            m = vs[len(vs) // 2] if len(vs) % 2 else (vs[len(vs) // 2 - 1] + vs[len(vs) // 2]) / 2
            med[nm] = m
            ok_ = [x for x in vl if x[1] <= max(10 * m, 1)]
            ex[nm] = max(ok_, key=lambda x: x[1]) if ok_ else max(vl, key=lambda x: x[1])
        out[pl] = {"med": med, "ex": ex, "temas": allr[:2], "semua": allr, "best": (best[3], best[1], best[0]) if best else None, "n": len(items),
                   "hi": ex_hi, "lo": ex_lo, "avg": avg,
                   "bukan": {k: (sum(v) / len(v), len(v)) for k, v in bukan.items()}}
    return out


def _wrap(d, text, f, width, maxl=2):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    if len(lines) > maxl:
        lines = lines[:maxl]
        lines[-1] = lines[-1].rstrip(" ,.?") + "…"
    return lines


def topik_section(im, d, y, top, fol=None):
    d.text((48, y), "TEMA & VIDEO TERBAIK", font=font(28), fill=WHITE)
    y += 42
    d.text((48, y), "Setiap platform: tema video paling laku (purata views) dan video paling tinggi", font=font(17, False), fill=GREY)
    y += 34
    cw, ch, gx, gy = 486, 262, 24, 16
    order = sorted(("Instagram", "Threads", "TikTok", "YouTube"), key=lambda p: -((fol or {}).get(p) or 0))
    for i, pl in enumerate(order):
        x = 48 + (i % 2) * (cw + gx)
        yy = y + (i // 2) * (ch + gy)
        d.rounded_rectangle([x, yy, x + cw, yy + ch], 18, fill=(74, 14, 18), outline=(120, 40, 40), width=2)
        logo(im, d, pl, x + 16, yy + 12, 30)
        d.text((x + 56, yy + 14), LBL.get(pl, pl), font=font(21, False), fill=WHITE)
        t = top.get(pl) or {}
        d.text((x + 18, yy + 54), "TEMA TERBAIK", font=font(14), fill=GREY)
        temas = t.get("temas") or []
        if not temas:
            d.text((x + 18, yy + 78), "belum cukup data", font=font(17, False), fill=(150, 130, 120))
        mx = temas[0][1] if temas else 1
        for k, (nm, v, n) in enumerate(temas):
            ry = yy + 74 + k * 36
            lab = nm + (" *" if n < 5 else "")
            val = fmt(round(v))
            bw = max(int(d.textlength(lab, font=font(16)) + d.textlength(val, font=font(17)) + 56), int((cw - 36) * v / (mx or 1)))
            d.rounded_rectangle([x + 16, ry, x + 16 + bw, ry + 30], 9, fill=GOLD if k == 0 else (150, 45, 45))
            tc = (34, 8, 10) if k == 0 else WHITE
            d.text((x + 28, ry + 15), lab, font=font(16), fill=tc, anchor="lm")
            d.text((x + 16 + bw - 10, ry + 15), val, font=font(17), fill=tc, anchor="rm")
        d.text((x + 18, yy + 156), "VIDEO TERBAIK", font=font(14), fill=GREY)
        b = t.get("best")
        if b:
            for j, ln in enumerate(_wrap(d, f"“{b[0]}”", font(16, False), cw - 36)):
                d.text((x + 18, yy + 178 + j * 22), ln, font=font(16, False), fill=WHITE)
            d.text((x + 18, yy + 228), f"{fmt(round(b[1]))} views · tema {b[2].lower()}", font=font(15), fill=GOLD)
    y += 2 * ch + gy + 8
    d.text((48, y), "* kurang 5 video, belum pasti.  Video umur 2 hari ke atas.  Facebook tak dimasukkan.", font=font(15, False), fill=GREY)
    return y + 28


def jenis_tarikh():
    """Anggaran bila data style video cukup: ~14 hari selepas rekod jenis pertama."""
    try:
        rows = json.load(open(JENIS_LOG, encoding="utf-8"))
        w = min(pdt(r["waktu"]) for r in rows if r.get("waktu"))
    except Exception:
        w = datetime(2026, 12, 24, tzinfo=MYT)
    e = w.astimezone(MYT) + timedelta(days=14)
    bln = ["Jan", "Feb", "Mac", "Apr", "Mei", "Jun", "Jul", "Ogos", "Sep", "Okt", "Nov", "Dis"][e.month - 1]
    return f"{e.day} {bln} {e.year}"


def gabung_section(im, d, y, jenis, topik, fol=None):
    """Satu kad bagi setiap platform: style posting + tema video + video terbaik."""
    d.text((48, y), "SETIAP PLATFORM: APA YANG PALING LAKU", font=font(28), fill=WHITE)
    y += 42
    d.text((48, y), "Angka = purata views setiap siaran · emas = paling tinggi · * = kurang 5 siaran, belum pasti", font=font(17, False), fill=GREY)
    y += 34
    order = sorted(("Instagram", "Threads", "TikTok", "YouTube"), key=lambda p: -((fol or {}).get(p) or 0))
    cw, ch, col = 984, 306, 456
    est = jenis_tarikh()

    def bars(x, y0, rows, w):
        mx = (max(r[1] for r in rows[:3]) if rows else 1) or 1
        for k, (nm, v, n) in enumerate(rows):
            ry = y0 + k * 34
            lab = nm + (" *" if n < 5 else "")
            val = fmt(round(v))
            bw = max(int(d.textlength(lab, font=font(16)) + d.textlength(val, font=font(17)) + 54), int(w * v / mx))
            d.rounded_rectangle([x, ry, x + bw, ry + 29], 9, fill=GOLD if k == 0 else (150, 45, 45))
            tc = (34, 8, 10) if k == 0 else WHITE
            d.text((x + 12, ry + 15), lab, font=font(16), fill=tc, anchor="lm")
            d.text((x + bw - 10, ry + 15), val, font=font(17), fill=tc, anchor="rm")

    for pl in order:
        nr = len(jenis.get(pl) or [])
        dy = 0
        ch2 = ch - dy
        d.rounded_rectangle([48, y, 48 + cw, y + ch2], 18, fill=(74, 14, 18), outline=(120, 40, 40), width=2)
        logo(im, d, pl, 66, y + 12, 32)
        d.text((108, y + 15), LBL.get(pl, pl), font=font(23), fill=WHITE)
        x1, x2 = 68, 68 + col + 28
        y0 = y + 62
        d.text((x1, y0), "STYLE POSTING", font=font(14), fill=GREY)
        d.text((x2, y0), "TEMA VIDEO", font=font(14), fill=GREY)
        rows = (jenis.get(pl) or [])
        if rows:
            bars(x1, y0 + 24, rows[:3], col - 10)
        vid_no = pl in ("TikTok", "YouTube") or not any("Video" in r[0] for r in rows)
        if not rows or vid_no:
            yy = y0 + 24 + (len(rows[:3]) * 34 if rows else 0)
            if rows:
                d.text((x1, yy + 6), f"Style video: belum cukup data · dijangka sekitar {est}", font=font(15, False), fill=(205, 175, 150))
            else:
                d.text((x1, yy + 4), "belum cukup data", font=font(16, False), fill=(205, 175, 150))
                d.text((x1, yy + 26), f"dijangka cukup sekitar {est}", font=font(15, False), fill=(150, 130, 120))
        t = (topik.get(pl) or {})
        temas = t.get("temas") or []
        if temas:
            bars(x2, y0 + 24, temas[:2], col - 10)
        else:
            d.text((x2, y0 + 28), "belum cukup data", font=font(16, False), fill=(205, 175, 150))
        d.line([(68, y + 214 - dy), (48 + cw - 20, y + 214 - dy)], fill=(120, 40, 40), width=1)
        d.text((x1, y + 224 - dy), "VIDEO TERBAIK", font=font(14), fill=GREY)
        b = t.get("best")
        if b:
            for j, ln in enumerate(_wrap(d, f"“{b[0]}”", font(17, False), cw - 60, 1)):
                d.text((x1, y + 246 - dy + j * 24), ln, font=font(17, False), fill=WHITE)
            d.text((x1, y + 272 - dy), f"{fmt(round(b[1]))} views · tema {b[2].lower()}", font=font(16), fill=GOLD)
        else:
            d.text((x1, y + 248 - dy), "belum ada video", font=font(16, False), fill=(150, 130, 120))
        y += ch2 + 16
    d.text((48, y), "Facebook tak dimasukkan (views hampir kosong). Siaran umur 2 hari ke atas.", font=font(15, False), fill=GREY)
    return y + 28


def render(fol, totals, ranked, hours, prev, best_hour_txt, hist=None, jenis=None, topik=None):
    from PIL import Image, ImageDraw
    W, H = 1080, 1440
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 8], fill=GOLD)
    d.text((48, 30), "LAPORAN MINGGUAN", font=font(48), fill=GOLD)
    a, b = (NOW - timedelta(days=7)).astimezone(MYT), NOW.astimezone(MYT)
    d.text((48, 88), f"{a:%d/%m} – {b:%d/%m/%Y}", font=font(26, False), fill=GREY)
    pill = "shukriee.com"
    pf = font(26)
    pw = d.textlength(pill, font=pf) + 36
    d.rounded_rectangle([W - 48 - pw, 40, W - 48, 86], 23, fill=(0, 0, 0), outline=GOLD, width=3)
    d.text((W - 48 - pw + 18, 48), pill, font=pf, fill=GOLD)

    if hist is not None:
        follower_minis(im, d, fol, hist)
    else:
        # pengikut: paling ramai dahulu
        d.text((48, 134), "PENGIKUT", font=font(30), fill=WHITE)
        cw, ch, gx, y0 = 311, 128, 22, 178
        order = sorted(PLAT, key=lambda k: -(fol.get(k) or 0))
        for i, p in enumerate(order):
            x, y = 48 + (i % 3) * (cw + gx), y0 + (i // 3) * (ch + 18)
            d.rounded_rectangle([x, y, x + cw, y + ch], 20, fill=(70, 16, 18), outline=(120, 40, 40), width=2)
            logo(im, d, p, x + 18, y + 14, 38)
            d.text((x + 66, y + 18), LBL.get(p, p), font=font(24, False), fill=GREY)
            d.text((x + 18, y + 56), fmt(fol.get(p)), font=font(44), fill=WHITE)
            dl = delta(fol.get(p), (prev.get("followers") or {}).get(p))
            if dl:
                if dl[0] == 0:
                    d.text((x + 190, y + 68), "▬ 0", font=font(22), fill=GRYC)
                else:
                    up = dl[0] > 0
                    d.text((x + 190, y + 68), ("▲ +" if up else "▼ ") + f"{abs(dl[0]):,}", font=font(22), fill=GRN if up else REDC)


    # jadual gabungan: views 7 hari + jam siar terbaik, satu baris setiap platform
    y = 786
    d.text((48, y), "VIEWS & JAM SIAR", font=font(28), fill=WHITE)
    d.text((48 + d.textlength("VIEWS & JAM SIAR", font=font(28)) + 14, y + 6), "views semua siaran 7 hari · jam terbaik video sahaja", font=font(19, False), fill=GREY)
    y += 44
    mx = max([v for v in totals.values() if v] or [1])
    for p, v in sorted(totals.items(), key=lambda kv: -(kv[1] or 0)):
        logo(im, d, p, 48, y, 30)
        d.text((86, y + 2), LBL.get(p, p), font=font(21, False), fill=WHITE)
        bw = int(150 * (v or 0) / mx)
        d.rounded_rectangle([262, y + 3, 262 + max(bw, 6), y + 27], 7, fill=GOLD if v == mx else RED)
        d.text((262 + max(bw, 6) + 8, y + 1), fmt(v), font=font(21), fill=WHITE)
        vd = vdelta(v, (prev.get("views") or {}).get(p))
        if vd:
            d.text((502, y + 3), vd[0], font=font(19), fill=vd[1])
        res, n = hours.get(p, (None, 0))
        if res:
            d.text((616, y), res[0], font=font(23), fill=GOLD)
            d.text((616 + d.textlength(res[0], font=font(23)) + 10, y + 4), f"purata {fmt(round(res[1]))} · {n} video", font=font(17, False), fill=GREY)
        else:
            d.text((616, y + 4), f"belum cukup data ({n} video)", font=font(17, False), fill=(150, 130, 120))
        y += 42
    fn = font(16, False)
    d.text((48, y + 6), "Views: ▲▼ lawan laporan lepas, dalam % (jika angka lepas bawah 100, ditunjuk jumlah views supaya tak melampau).", font=fn, fill=GREY)
    y += 50
    d.text((48, y), "3 VIDEO TERBAIK MINGGU INI", font=font(28), fill=WHITE)
    y += 48
    for i, p in enumerate((ranked or [])[:3], 1):
        d.rounded_rectangle([48, y, 1032, y + 72], 14, fill=(74, 14, 18), outline=(120, 40, 40), width=2)
        d.text((72, y + 36), str(i), font=font(30), fill=GOLD if i == 1 else WHITE, anchor="lm")
        logo(im, d, p["plat"], 112, y + 20, 32)
        t = _cut(p["title"], 46)
        d.text((162, y + 36), t, font=font(20, False), fill=WHITE, anchor="lm")
        d.text((1010, y + 36), f"{fmt(p['views'])} views", font=font(22), fill=GOLD if i == 1 else WHITE, anchor="rm")
        y += 84
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def gabung_besar(im, d, y, jenis, topik, fol=None):
    """Tulisan besar untuk telefon: setiap platform ada 3 style teratas (biru), 3 tema teratas (hijau) dan video terbaik."""
    order = sorted(("Instagram", "Threads", "TikTok", "YouTube"), key=lambda p: -((fol or {}).get(p) or 0))
    cw, ch, gap = 984, 324, 10
    colw = 456
    est = jenis_tarikh()
    tn = lambda t: t.replace(" & ", " dan ")
    BLU, BLU2, GRN, GRN2 = (84, 184, 242), (40, 98, 148), (196, 148, 245), (104, 66, 156)
    DARK = (10, 22, 30)

    OK, WAIT, NONE = (88, 208, 128), (255, 170, 60), (170, 145, 125)

    def pill(x, y0, txt, col):
        w = int(d.textlength(txt, font=font(18)) + 20)
        d.rounded_rectangle([x, y0, x + w, y0 + 26], 13, fill=col)
        d.text((x + 10, y0 + 13), txt, font=font(18), fill=DARK, anchor="lm")
        return w

    def status(x, y0, rows, kosong):
        if not rows:
            pill(x + 0, y0, "BELUM ADA", NONE)
            return
        n = rows[0][2]
        if n >= 5:
            pill(x, y0, "DATA CUKUP", OK)
        else:
            pill(x, y0, "DATA AWAL", WAIT)

    def bars(x, y0, rows, c1, c2):
        mx = (max(r[1] for r in rows[:3]) if rows else 1) or 1
        for k, (nm, v, n) in enumerate(rows[:3]):
            lab = nm + (" *" if n < 5 else "")
            val = fmt(round(v))
            ry = y0 + k * 41
            d.rounded_rectangle([x, ry, x + colw, ry + 36], 10, fill=(60, 18, 22))
            bw = max(int(colw * v / mx), int(d.textlength(lab, font=font(22)) + d.textlength(val, font=font(22)) + 74))
            bw = min(bw, colw)
            gr = n < 5
            d.rounded_rectangle([x, ry, x + bw, ry + 36], 10, fill=(112, 104, 110) if gr else (c1 if k == 0 else c2))
            tc = (232, 226, 226) if gr else (DARK if k == 0 else WHITE)
            d.text((x + 12, ry + 18), lab, font=font(22), fill=tc, anchor="lm")
            d.text((x + bw - 10, ry + 18), val, font=font(22), fill=tc, anchor="rm")

    for pl in order:
        d.rounded_rectangle([48, y, 48 + cw, y + ch], 20, fill=(74, 14, 18), outline=(120, 40, 40), width=2)
        logo(im, d, pl, 70, y + 12, 40)
        d.text((124, y + 14), LBL.get(pl, pl), font=font(32), fill=WHITE)
        x1, x2 = 70, 70 + colw + 22
        srt = lambda r: sorted(r, key=lambda z: (z[2] < 5, -z[1]))
        rows = srt(jenis.get(pl) or [])
        t = topik.get(pl) or {}
        temas = srt(t.get("semua") or t.get("temas") or [])[:3]
        d.text((x1, y + 66), "STYLE", font=font(20), fill=BLU)
        d.text((x2, y + 66), "TEMA", font=font(20), fill=GRN)
        status(x1 + 82, y + 63, rows, est)
        status(x2 + 82, y + 63, temas, est)
        if rows:
            bars(x1, y + 98, rows, BLU, BLU2)
        else:
            d.text((x1, y + 106), "belum cukup data", font=font(23, False), fill=(205, 175, 150))
            d.text((x1, y + 138), f"cukup sekitar {est}", font=font(21, False), fill=(255, 190, 110))
        if temas:
            bars(x2, y + 98, [(tn(a), b, c) for a, b, c in temas], GRN, GRN2)
        else:
            d.text((x2, y + 106), "belum cukup data", font=font(23, False), fill=(205, 175, 150))
        d.line([(70, y + 230), (48 + cw - 22, y + 230)], fill=(120, 40, 40), width=1)
        b = t.get("best")
        if b:
            d.text((70, y + 254), "VIDEO", font=font(20), fill=GREY, anchor="lm")
            ln = _wrap(d, f"“{b[0]}”", font(24, False), 760, 1)[0]
            d.text((160, y + 254), ln, font=font(24, False), fill=WHITE, anchor="lm")
            d.text((160, y + 292), f"{fmt(round(b[1]))} views", font=font(26), fill=(150, 225, 235), anchor="lm")
        else:
            d.text((70, y + 266), "belum ada video", font=font(23, False), fill=(150, 130, 120), anchor="lm")
        y += ch + gap
    d.text((48, y + 2), "Angka = views siaran yang biasa (median).  * = kurang 5 siaran, belum pasti.", font=font(20, False), fill=GREY)
    d.text((48, y + 30), "CUKUP = 5 siaran ke atas.  AWAL = baru sikit, jangan ubah jadual lagi.  Facebook tak dimasukkan.", font=font(20, False), fill=GREY)
    return y + 60


def render_platform(fol, jenis, topik):
    """Gambar kedua: setiap platform (style posting + tema video + video terbaik)."""
    from PIL import Image, ImageDraw
    W = 1080
    im = Image.new("RGB", (W, 1440), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 8], fill=GOLD)
    y2 = gabung_besar(im, d, 30, jenis or {}, topik or {}, fol)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def analyse(posts):
    posts = [p for p in posts if p.get("when") and p["when"] >= SINCE]
    totals = {}
    for p in PLAT[:5]:
        vs = [x["views"] for x in posts if x["plat"] == p and x["views"] is not None]
        totals[p] = sum(vs) if vs else None
    ranked = sorted([p for p in posts if p["views"] is not None and p.get("vid")], key=lambda p: -p["views"])
    def lbl(h):
        return f"{(h % 12) or 12} {'pagi' if h < 12 else ('petang' if h < 19 else 'malam')}" if h else "12 tengah malam"
    hours = {}
    for pl in PLAT[:5]:
        vids = [x for x in posts if x["plat"] == pl and x["views"] is not None and x.get("vid")]
        if len(vids) < 3:
            hours[pl] = (None, len(vids))
            continue
        hrs = {}
        for x in vids:
            hrs.setdefault(x["when"].astimezone(MYT).hour, []).append(x["views"])
        bh = max(hrs, key=lambda h: sum(hrs[h]) / len(hrs[h]))
        hours[pl] = ((lbl(bh), sum(hrs[bh]) / len(hrs[bh]), len(hrs[bh]), bh), len(vids))
    best = ""
    return posts, totals, ranked, hours, best


LBL = {"Facebook": "Facebook Page"}


def ujian(posts, st):
    """Keputusan ujian jam dibaca daripada ujian_state.json (direkod setiap jam pada umur 48 jam, oleh ujian_rekod.py)."""
    import jam_ujian
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), jam_ujian.STATE_FILE)
    try:
        us = json.load(open(f)) if os.path.exists(f) else {}
    except Exception:
        us = {}
    return jam_ujian.summarise(us)


def ujian_block(agg, compact=False):
    import jam_ujian
    out, total = agg if agg else ({}, 0)
    today = NOW.astimezone(MYT).date()
    active = jam_ujian.active(today)
    finished = today >= jam_ujian.END
    if not active and not out:
        return None
    lines = ["<b>🧪 UJIAN JAM VIDEO ULANGAN</b>", ""]
    if active:
        lines.append(f"Hari {(today - jam_ujian.START).days + 1}/{jam_ujian.DAYS} · esok {jam_ujian.pretty(jam_ujian.slot_for(today + timedelta(days=1)))}")
    if out and not compact:
        for sl in sorted(out):
            idx, n = out[sl]
            pc = round((idx - 1) * 100)
            lines.append(f"{jam_ujian.pretty((int(sl[:2]), int(sl[3:])))}: {'🟢▲' if pc > 0 else ('🔴▼' if pc < 0 else '▬')} {abs(pc)}% ({n} hari)")
    v, _ = jam_ujian.verdict(out, total, finished)
    if v:
        lines.append(v)
    elif not out:
        lines.append("Belum ada keputusan, perlu 2 hari selepas siar.")
    return "\n".join(lines)


def _cut(t, n):
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def tarikh_penuh():
    n = NOW.astimezone(MYT)
    hari = ["Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu", "Ahad"][n.weekday()]
    bulan = ["Januari", "Februari", "Mac", "April", "Mei", "Jun", "Julai", "Ogos", "September", "Oktober", "November", "Disember"][n.month - 1]
    return f"{hari}, {n.day} {bulan} {n.year}"


def rancangan(tpool, topik, hari_ini):
    """5 video tema minggu depan, dipilih daripada data laporan (Shukri 1/1): 2 isu semasa, 2 tema terkuat (scam paling banyak 1), 1 uji."""
    skor = {}
    for t in topik.values():
        rows = [r for r in (t.get("semua") or []) if r[2] >= 3]  # kurang 3 video di satu platform: data terlalu sikit
        if not rows:
            continue
        purata = sum(r[1] for r in rows) / len(rows) or 1
        for nm, med, n in rows:
            skor.setdefault(nm, []).append(med / purata)
    mula = hari_ini
    try:  # video tema yang sudah dijadual: minggu baharu bermula selepasnya
        vids = json.load(open("data/state.json", encoding="utf-8"))["relay"]["vids"].values()
        mula = max([mula] + [datetime.fromisoformat(v["due"]).astimezone(MYT).date() for v in vids if v.get("tema_set") and v.get("due")])
    except Exception:
        pass
    isnin = mula + timedelta(days=7 - mula.weekday())
    hari = [isnin + timedelta(days=i) for i in range(5)]
    buang = {"Berita & isu semasa", "Raya & musim"}
    if not any(d.day >= 25 or d.day <= 7 for d in hari):
        buang.add("Gaji & duit")
    susun = sorted((nm for nm in skor if nm not in buang), key=lambda nm: -sum(skor[nm]) / len(skor[nm]))
    kuat = susun[:2]
    bil = {}
    for v in tpool.values():
        bil[v[0]] = bil.get(v[0], 0) + 1
    calon = sorted((nm for nm in ("ASB & dividen", "Anak & keluarga", "Gadai", "Harga emas") if nm not in kuat), key=lambda nm: bil.get(nm, 0))[:3]
    uji = calon[isnin.isocalendar()[1] % len(calon)]
    isi = ["Isu semasa", kuat[0] if kuat else "Simpan emas (umum)", "Isu semasa", kuat[1] if len(kuat) > 1 else "Simpan emas (umum)", uji]
    musim = [d.day >= 25 or d.day <= 7 for d in hari]
    for i in range(5):  # video gaji mesti jatuh pada 25 hingga 7 hari bulan
        if isi[i] == "Gaji & duit" and not musim[i]:
            j = musim.index(True)
            isi[i], isi[j] = isi[j], isi[i]
    nama = ("Isnin", "Selasa", "Rabu", "Khamis", "Jumaat")
    jam = lambda d: "pagi" if (d - datetime(2027, 1, 8).date()).days % 2 == 0 else "malam"
    return [{"tarikh": d.isoformat(), "hari": f"{nama[i]} {d.day}/{d.month} {jam(d)}", "tema": isi[i], "uji": i == 4} for i, d in enumerate(hari)]


def caption_ahad(tpool, rc):
    """Caption hari Ahad (diluluskan Shukri 1/1): video paling naik, apa bot akan buat, apa Shukri perlu buat."""
    e = html.escape
    baris = [f"<b>📊 LAPORAN SOSIAL MEDIA</b>\n<i>{tarikh_penuh()}</i>"]
    baru = []
    for k, v in tpool.items():
        try:
            if (NOW - datetime.fromisoformat(v[2])).days <= 9 and v[3] and "tanpa tajuk" not in v[3]:
                baru.append((v[1], k.split("|")[0], v[3], v[4] if len(v) > 4 else ""))
        except Exception:
            continue
    if baru:
        views, plat, tajuk, url = max(baru)
        link = f' <a href="{e(url)}">(klik sini)</a>' if url else ""
        baris.append(f"🏆 <b>Paling naik minggu ni</b>\n• {e(_cut(tajuk, 50))}\n• {views} tontonan di {plat}{link}")
    baris.append("🎬 <b>Bot akan buat (ikut laporan)</b>\n" + "\n".join(
        f"• {r['hari']}: {e(r['tema'])}" + (" (uji)" if r["uji"] else "") for r in rc))
    baris.append("✋ <b>Anda perlu buat</b>\n• Post FB Personal sahaja")
    return "\n\n".join(baris)


def caption_rabu(tpool):
    """Caption hari Rabu (diluluskan Shukri 1/1): perjalanan video tema minggu ini. Tiada video tema = None (caption biasa)."""
    e = html.escape
    hari_ini = NOW.astimezone(MYT).date()
    isnin = hari_ini - timedelta(days=hari_ini.weekday())
    with open("data/state.json", encoding="utf-8") as f:
        vids = json.load(f)["relay"]["vids"].values()
    kunci = lambda s: re.sub(r"[^a-z0-9]", "", re.sub(r"(?i)^\s*amboi\W*", "", s or "").lower())[:24]
    nama = ("Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu", "Ahad")
    keluar, akan, naik = [], [], []
    for v in sorted((v for v in vids if v.get("tema") and v.get("due")), key=lambda v: v["due"]):
        t = datetime.fromisoformat(v["due"]).astimezone(MYT)
        if not isnin <= t.date() <= isnin + timedelta(days=6):
            continue
        tajuk = e(_cut(re.sub(r"\brm(?=\d)", "RM", (v.get("title") or "video").capitalize()), 40))
        if t > NOW.astimezone(MYT):
            akan.append(f"• {nama[t.weekday()]}: {tajuk}")
            continue
        ks = {k for k in (kunci(v.get("title")), kunci(v.get("capf"))) if len(k) >= 12}
        n = sum(r[1] or 0 for r in tpool.values() if kunci(r[3]) in ks)
        keluar.append(f"• {nama[t.weekday()]}: {tajuk}" + (f", {n} tontonan" if n else ", belum ada angka"))
        naik.append((n, tajuk))
    if not keluar and not akan:
        return None
    baris = [f"<b>📊 LAPORAN TENGAH MINGGU</b>\n<i>{tarikh_penuh()}</i>"]
    if keluar:
        baris.append("🎬 <b>Video tema yang dah keluar</b>\n" + "\n".join(keluar))
    if akan:
        baris.append("⏳ <b>Akan keluar</b>\n" + "\n".join(akan))
    if naik and max(naik)[0]:
        baris.append(f"🏆 <b>Paling naik</b>\n• {max(naik)[1]}")
    baris.append("✋ <b>Anda perlu buat</b>\n• Post FB Personal sahaja")
    return "\n\n".join(baris)


def caption(ranked, totals, best, fol, prev, agg=None, jenis=None, topik=None, ins=None):
    """Caption = tindakan sahaja (apa nak buat + pautan contoh). Angka dan senarai ada dalam gambar 2 dan 3, jadi tak diulang di sini."""
    import re
    e = html.escape
    jenis, topik, ins = jenis or {}, topik or {}, ins or {}
    tn = lambda t: t.replace(" & ", " dan ").lower()
    short = lambda t, n=36: e(_cut(t, n))
    link = lambda u: f' <a href="{e(u)}">(klik sini)</a>' if u else ""
    nama = lambda x: {"Voice over": "voice over", "Video overlay": "overlay", "Video muka": "video muka", "Video 3D": "3D", "Video kartun": "kartun", "Video carousel": "carousel"}.get(x, x.lower())
    lines = [f"<b>📊 LAPORAN SOSIAL MEDIA</b>\n<i>{tarikh_penuh()}</i>\n"]

    def jenis_teks(pl):  # jenis video: pemenang jelas, atau dua teratas yang sama kuat
        r = (ins.get("jenis") or {}).get(pl)
        if not r:
            return "bebas (data jenis masih sikit)"
        if r[0][1] >= 50 and r[0][1] >= 1.25 * r[1][1] and r[0][2] >= 5 and r[1][2] >= 5:
            return nama(r[0][0])
        return f"{nama(r[0][0])} atau {nama(r[1][0])} (sama sahaja, pilih mana-mana)"

    buat, uji = [], []
    susun = sorted(("Instagram", "Threads", "TikTok", "YouTube"), key=lambda p: -((fol or {}).get(p) or 0))  # pengikut paling ramai di atas
    for pl in susun:
        t = topik.get(pl) or {}
        if pl == "Threads":
            gr = sorted([r for r in (jenis.get(pl) or []) if r[0].startswith("Gambar") and r[2] >= 5], key=lambda r: -r[1])[:2]
            if gr:
                buat.append(f"<b>{pl}</b>\n• Tema: " + " dan ".join(e(r[0][7:]) for r in gr) + "\n• Jenis: gambar")
            continue
        cuk = [x for x in (t.get("semua") or []) if x[2] >= 5]
        if not cuk:
            continue
        th = cuk[0][0]
        ti, vw, url = (t.get("ex") or t["hi"])[th]
        buat.append(f"<b>{pl}</b>\n• Tema: {tn(th)}\n• Jenis: {jenis_teks(pl)}\n• Contoh: \"{short(ti)}\"{link(url)}")
    for pl in susun:  # uji bukan emas hanya di platform yang pernah nampak views jauh lebih tinggi daripada biasa
        bk = (topik.get(pl) or {}).get("bukan") or {}
        rujuk = max([r[1] for r in (jenis.get(pl) or []) if r[2] >= 5] or [0])
        for nm, (avg, c) in bk.items():
            if avg >= max(2 * rujuk, 50):
                uji.append(f"<b>{pl}</b>\n• Tema: bukan emas ({nm.split(': ')[1].replace(' & ', ' dan ')})\n• Jenis: video overlay, 2 video\n• Tujuan: tengok sama ada views tinggi berulang")
                break
    n = 0
    blocks = []
    for title, items in (("🎯 <b>Buat minggu ini</b>", buat or ["Belum ada yang cukup data."]), ("🧪 <b>Uji</b>", uji)):
        if not items:
            continue
        ls = []
        for it in items:
            n += 1
            ls.append(f"<b>{n}.</b> {it}")
        blocks.append(title + "\n\n" + "\n\n".join(ls))
    lines.append("\n\n".join(blocks) + "\n")
    return "\n".join(lines).rstrip()


def main():
    sample = len(sys.argv) > 1 and sys.argv[1] == "sample"
    kemas = len(sys.argv) > 1 and sys.argv[1] == "kemas"  # kemas kini data (pool) sahaja, tanpa hantar apa-apa
    ganti = len(sys.argv) > 1 and sys.argv[1] == "ganti"  # hantar baharu + pin, buang mesej lama
    chat = kumpulan.chat()
    st = json.load(open(STATE)) if os.path.exists(STATE) else {}
    prev = st.get("prev", {})
    hist = st.get("hist")
    if hist is None:  # benih: rekod laporan sebelumnya jika ada
        pf = (prev or {}).get("followers")
        hist = [{"date": prev["date"], "f": pf}] if pf and prev.get("date") else []
    global WIDE
    # kali pertama: kutip semua dari awal; selepas itu 10 hari terkini sahaja (data lama sudah disimpan dalam pool)
    WIDE = NOW - timedelta(days=(10 if st.get("wide_done") else 700))
    fol, posts = collect()
    st["wide_done"] = True
    raw_posts = list(posts)
    posts, totals, ranked, hours, best = analyse(posts)
    agg = ujian(posts, st)
    jenis = jenis_top(pool_kemas(st, raw_posts))
    topik = topik_top(topik_kemas(st, raw_posts))
    try:  # berat tema untuk overlay auto (tema_minggu.py)
        import tema_minggu
        tema_minggu.kemas(st)
    except Exception as e:
        print("tema minggu gagal:", str(e)[:80])
    import insight
    if kemas:  # simpan pool/tpool yang baru dikemas kini; prev, hist dan ID mesej tak disentuh
        json.dump(st, open(STATE, "w"), indent=1)
        print("kemas: pool", {p: len([1 for k in st.get("pool", {}) if k.startswith(p + "|")]) for p in ("TikTok", "Instagram", "Threads", "YouTube")})
        return
    ins = insight.bina(sys.modules[__name__], st, jenis)
    cap = caption(ranked, totals, best, fol, prev, agg, jenis, topik, ins)
    hari_ini = NOW.astimezone(MYT).date()
    if hari_ini.weekday() == 6 or (sample and "ahad" in sys.argv):
        try:
            st["rancangan"] = {"tarikh": hari_ini.isoformat(), "video": rancangan(st.get("tpool") or {}, topik, hari_ini)}
            cap = caption_ahad(st.get("tpool") or {}, st["rancangan"]["video"])
        except Exception as ex:  # caption lama kekal jika gagal
            print("rancangan gagal:", str(ex)[:100])
    rabu = hari_ini.weekday() == 2 or (sample and "rabu" in sys.argv)
    if rabu:
        try:
            cap = caption_rabu(st.get("tpool") or {}) or cap
        except Exception as ex:
            print("caption rabu gagal:", str(ex)[:100])
    png = render(fol, totals, ranked, hours, prev, best, hist)
    png2 = insight.render_satu(sys.modules[__name__], fol, st, ins, topik)  # satu gambar: jenis, tema, arah 7 hari, video terbaik (satu sumber data)
    print(cap)
    print('jenis:', {k: [(a, round(b), c) for a, b, c in v] for k, v in jenis.items()})
    def album(silent):
        media = json.dumps([{"type": "photo", "media": "attach://p1", "caption": cap, "parse_mode": "HTML"}, {"type": "photo", "media": "attach://p2"}])
        data = {"chat_id": chat, "media": media}
        if silent:
            data["disable_notification"] = "true"
        return tg("sendMediaGroup", data=data, files={"p1": ("laporan1.png", png), "p2": ("laporan2.png", png2)})

    if sample:
        r = album(True)
        print("sample:", r.status_code, r.text[:200])
        return
    grp = kumpulan.kumpulan()
    if grp and st.get("chat") != grp:  # laporan dipindah ke kumpulan: guna ID salinan di situ, bukan ID chat bot
        baru = kumpulan._baca(kumpulan.SF).get("relay", {}).get("pindah", {}).get("laporan") or [None, None]
        st["msg_id"], st["msg_id2"], st["chat"], st["msg_id3"] = baru[0], baru[-1], grp, None
    mid, mid2, mid3 = st.get("msg_id"), st.get("msg_id2"), st.get("msg_id3")
    ok = False
    if mid and mid2 and not mid3 and not ganti:  # sunting album sedia ada di tempat (pin kekal)
        m1 = json.dumps({"type": "photo", "media": "attach://p", "caption": cap, "parse_mode": "HTML"})
        r1 = tg("editMessageMedia", data={"chat_id": chat, "message_id": mid, "media": m1}, files={"p": ("laporan1.png", png)})
        m2 = json.dumps({"type": "photo", "media": "attach://p"})
        rs2 = [r1]
        if not rabu:  # Rabu: gambar kedua kekal ringkasan hari Ahad (Shukri 1/1)
            rs2.append(tg("editMessageMedia", data={"chat_id": chat, "message_id": mid2, "media": m2}, files={"p": ("laporan2.png", png2)}))
        ok = all(r.status_code == 200 or "not modified" in r.text for r in rs2)
        print("edit:", [r.status_code for r in rs2], r1.text[:120])
    if not ok:
        r = album(False)
        res = r.json().get("result") or []
        if len(res) < 2:
            raise RuntimeError(f"album gagal: {r.status_code} {r.text[:200]}")
        new1, new2, new3 = res[0]["message_id"], res[1]["message_id"], None
        pr = tg("pinChatMessage", data={"chat_id": chat, "message_id": new1, "disable_notification": "true"})
        print("pin:", pr.status_code, pr.text[:150])
        st["msg_id"], st["msg_id2"], st["msg_id3"] = new1, new2, new3
        json.dump(st, open(STATE, "w"), indent=1)  # simpan ID baharu serta-merta: jika langkah buang gagal, larian ulang tak hantar laporan ganda
        for old in (mid, mid2, mid3):  # buang laporan lama (gambar tunggal lama atau album lama)
            if old:
                try:
                    tg("unpinChatMessage", data={"chat_id": chat, "message_id": old})
                    dl = tg("deleteMessage", data={"chat_id": chat, "message_id": old})
                    print("buang lama:", old, dl.status_code, dl.text[:60])
                except Exception as e:  # sambungan terputus: jangan gagalkan laporan
                    print("buang lama gagal:", old, str(e)[:80])
    hist = list(hist) + [{"date": NOW.isoformat(), "f": {k: v for k, v in fol.items() if v is not None}}]
    st["hist"] = hist[-16:]
    st["prev"] = {"followers": {k: v for k, v in fol.items() if v is not None}, "views": {k: v for k, v in totals.items() if v is not None}, "date": NOW.isoformat()}
    json.dump(st, open(STATE, "w"), indent=1)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        try:
            tg("sendMessage", data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": f"⚠️ Laporan mingguan gagal: {str(e)[:250]}"})
        except Exception:
            pass
        raise
