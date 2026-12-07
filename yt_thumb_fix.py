import os, json
import zernio
st = json.load(open("data/state.json"))["relay"]
os.makedirs("debug", exist_ok=True); o = {}
for key, v in st["zn_sched_yt"].items():
    if v.get("sent") and v.get("zid"):
        try:
            p = zernio.get_post(v["zid"])
            o[key] = {"status": p.get("status"), "at": p.get("scheduledFor"), "media": [{k: (str(m.get(k))[:90]) for k in ("type", "thumbnail", "thumbnailUrl") if k in m} for m in p.get("mediaItems", [])]}
        except Exception as e:
            o[key] = {"err": str(e)[:200]}
json.dump(o, open("debug/yt_fix.json", "w"), indent=1)
