"""Baca tontonan video TikTok (termasuk yang disiar di luar Zernio) dari Zernio, 17/10 hingga hari ini. Baca sahaja."""
import os, json, requests, zernio
os.makedirs("debug", exist_ok=True)
acc = zernio.accounts()
rows, page, info = [], 1, {}
while page <= 30:
    r = requests.get(f"{zernio.BASE}/analytics", headers=zernio._h(), timeout=60,
                     params={"source": "external", "platform": "tiktok", "accountId": acc["tiktok"], "fromDate": "2026-10-17",
                             "toDate": "2026-12-08", "limit": 100, "page": page, "view": "full"})
    info["http"] = r.status_code
    if r.status_code >= 400:
        info["err"] = r.text[:500]
        break
    j = r.json()
    info["pagination"] = j.get("pagination")
    for p in j.get("posts") or []:
        pa = (p.get("platformAnalytics") or [{}])[0]
        rows.append({"at": p.get("publishedAt"), "views": (p.get("analytics") or {}).get("views"),
                     "content": p.get("content"), "url": pa.get("platformPostUrl"), "ext": p.get("isExternal")})
    pg = j.get("pagination") or {}
    if page >= (pg.get("pages") or 1):
        break
    page += 1
st = json.load(open("data/state.json"))["relay"]
vids = {m: {"title": v.get("title"), "cap": v.get("capf")} for m, v in st["vids"].items() if v.get("type", "Video") == "Video"}
json.dump({"info": info, "rows": rows, "vids": vids}, open("debug/tiktok_views.json", "w"), ensure_ascii=False, indent=1)
print(info, len(rows))
