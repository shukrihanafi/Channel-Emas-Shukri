"""Sekali guna: boleh atau tidak bot MEMBACA komen/mesej. Cetak status sahaja, tiada kandungan."""
import os, re, requests
import instagram, zernio
F = "https://graph.facebook.com/v21.0"; T = "https://graph.threads.net/v1.0"
def cuba(nama, url, params=None, headers=None):
    try:
        r = requests.get(url, params=params, headers=headers, timeout=40); j = r.json()
        if r.status_code < 300:
            d = j.get("data", j.get("comments", j.get("conversations", [])))
            print(nama, "BOLEH", r.status_code, "bil:", len(d) if isinstance(d, list) else "?"); return j
        e = j.get("error", j.get("message", j)); e = e.get("message", e) if isinstance(e, dict) else e
        print(nama, "TAK", r.status_code, re.sub(r"\d{5,}", "#", str(e))[:160])
    except Exception as x: print(nama, "ralat", type(x).__name__)
import fb
fid = os.environ["FB_PAGE_ID"]; p = fb.page_token(fid, os.environ["FB_PAGE_TOKEN"])
j = cuba("fb-pos", f"{F}/{fid}/published_posts", {"access_token": p, "fields": "id,comments.limit(1){id}", "limit": 5})
cuba("fb-mesej", f"{F}/{fid}/conversations", {"access_token": p, "limit": 1})
tok = os.environ["IG_TOKEN"].strip(); uid = instagram.me()["id"]
j = cuba("ig-pos", f"{F}/{uid}/media", {"access_token": tok, "fields": "id,comments_count", "limit": 25})
m = next((x for x in (j or {}).get("data", []) if x.get("comments_count")), None) or ((j or {}).get("data") or [None])[0]
if m: cuba("ig-komen", f"{F}/{m['id']}/comments", {"access_token": tok, "limit": 3})
cuba("ig-mesej", f"{F}/{uid}/conversations", {"access_token": tok, "platform": "instagram", "limit": 1})
h = {"Authorization": "Bearer " + os.environ["THREADS_TOKEN"].strip()}
j = cuba("th-pos", f"{T}/me/threads", {"fields": "id", "limit": 3}, h)
if (j or {}).get("data"): cuba("th-balasan", f"{T}/{j['data'][0]['id']}/replies", {"fields": "id"}, h)
cuba("zernio-komen", "https://zernio.com/api/v1/inbox/comments", {"limit": 1}, zernio._h())
cuba("zernio-mesej", "https://zernio.com/api/v1/inbox/conversations", {"limit": 1}, zernio._h())
# pusingan 2: kiraan dan nama platform sahaja
import fb
print("fb-fungsi", [n for n in dir(fb) if "tok" in n.lower() or "page" in n.lower()])
for n, u in (("z-komen", "inbox/comments"), ("z-mesej", "inbox/conversations")):
    j = requests.get(f"https://zernio.com/api/v1/{u}", params={"limit": 50}, headers=zernio._h(), timeout=40).json()
    d = j.get("data", [])
    print(n, "BOLEH kunci", sorted(d[0].keys()) if d else None, "platform", sorted({str(x.get("platform")) for x in d}), "bil", len(d))
    print(n, "BOLEH akaun", [(a.get("platform"), a.get("error") and "ralat") for a in (j.get("meta", {}) or {}).get("failedAccounts", [])], sorted((j.get("meta", {}) or {}).keys()))
a = requests.get("https://zernio.com/api/v1/accounts", headers=zernio._h(), timeout=40).json()
print("z-akaun BOLEH", sorted({x.get("platform") for x in a.get("accounts", [])}))
tot = [x for x in requests.get(f"{F}/{uid}/media", params={"access_token": tok, "fields": "id,comments_count", "limit": 50}, timeout=40).json().get("data", []) if x.get("comments_count")]
print("ig-ada-komen BOLEH bil-pos", len(tot), "jumlah", sum(x["comments_count"] for x in tot))
if tot: cuba("ig-komen2", f"{F}/{tot[0]['id']}/comments", {"access_token": tok, "limit": 10})
