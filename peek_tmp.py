import os
os.environ.setdefault("TELEGRAM_CHAT_ID","1")
import laporan as L
from datetime import timedelta
L.SINCE = L.NOW - timedelta(days=14)
import zernio
acc = zernio.accounts()
s, j = L.get(f"{zernio.BASE}/analytics", params={"limit": 100, "sortBy": "date", "order": "desc"}, headers=zernio._h())
items = j.get("posts") or j.get("data") or []
print("n", len(items), "kunci", sorted(items[0].keys()))
for p in items:
    pl=(p.get("platform") or "")
    w=L.pdt(p.get("publishedAt") or p.get("publishDate") or p.get("createdAt") or "")
    if not w or w<L.SINCE: continue
    a=p.get("analytics") or {}
    c=(p.get("content") or p.get("title") or "").replace("\n"," | ")[:90]
    dur=p.get("duration") or (p.get("media") or [{}])[0].get("duration") if isinstance(p.get("media"),list) and p.get("media") else p.get("duration")
    print(pl[:2], w.astimezone(L.MYT).strftime("%d %H:%M"), a.get("views"), dur, c)
