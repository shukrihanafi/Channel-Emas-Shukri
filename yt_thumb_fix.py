import json, requests
import zernio
r = requests.get(f"{zernio.BASE}/posts", headers=zernio._h(), params={"status": "scheduled", "limit": 100}, timeout=30)
j = r.json(); items = j if isinstance(j, list) else (j.get("posts") or j.get("data") or [])
for p in items:
    pl = [x.get("platform") for x in p.get("platforms", [])]
    print("POST", p.get("_id"), pl, p.get("scheduledFor"), json.dumps([{k: str(m.get(k))[:70] for k in ("thumbnail",) if k in m} for m in p.get("mediaItems", [])]))
