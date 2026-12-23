import os, json
os.environ.setdefault("TELEGRAM_CHAT_ID", "1")
import laporan as L
import fb, ig_token
pid = os.environ["FB_PAGE_ID"]
tok = ig_token.get()
FB = L.FB
s, j = L.get(f"{FB}/{pid}", params={"fields": "id,name,followers_count", "access_token": tok})
print("PAGE", s, {k: v for k, v in j.items() if k != "access_token"} if "error" not in j else j["error"].get("message"))
s, j = L.get(f"{FB}/{pid}/posts", params={"fields": "id,created_time,attachments{media_type}", "limit": 12, "access_token": tok})
data = j.get("data", [])
print("POSTS", s, len(data), (j.get("error") or {}).get("message"))
mets = ["post_media_view", "post_impressions", "post_impressions_unique", "post_video_views", "post_total_media_view_unique", "post_reactions_by_type_total", "post_clicks"]
shown = 0
for p in data:
    vid = any("video" in str(a.get("media_type", "")).lower() for a in (p.get("attachments") or {}).get("data", []))
    if shown >= 8:
        break
    shown += 1
    out = []
    for m in mets:
        s2, j2 = L.get(f"{FB}/{p['id']}/insights", params={"metric": m, "access_token": tok})
        if "error" in j2:
            out.append(f"{m}=ERR{j2['error'].get('code')}:{str(j2['error'].get('message'))[:70]}")
        else:
            v = (j2.get("data") or [{}])[0].get("values") or []
            out.append(f"{m}={v[0].get('value') if v else 'kosong'}")
    print("POST", p["created_time"][:16], "vid" if vid else "img", " | ".join(out))
# peringkat Page
for m in ("page_media_view", "page_impressions", "page_post_engagements", "page_views_total"):
    s3, j3 = L.get(f"{FB}/{pid}/insights", params={"metric": m, "period": "day", "access_token": tok})
    if "error" in j3:
        print("PAGEINS", m, "ERR", j3["error"].get("code"), str(j3["error"].get("message"))[:90])
    else:
        v = (j3.get("data") or [{}])[0].get("values") or []
        print("PAGEINS", m, [x.get("value") for x in v[-3:]])
# had kebenaran token
try:
    import requests
    r = requests.get(f"{FB}/me/permissions", params={"access_token": tok}, timeout=30).json()
    print("PERM", [x["permission"] for x in r.get("data", []) if x.get("status") == "granted"] or r.get("error", {}).get("message"))
except Exception as e:
    print("PERM gagal", e)
