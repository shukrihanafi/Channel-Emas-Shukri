import os, json, time, requests
from datetime import datetime, timezone
import zernio, relay

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
BASE = f"https://api.telegram.org/bot{TOKEN}"
st = json.load(open("data/state.json"))["relay"]
out = {}
os.makedirs("debug", exist_ok=True)
acc = zernio.accounts()["youtube"]

def save():
    json.dump(out, open("debug/yt_fix.json", "w"), indent=1, default=str)

OWNER = os.environ["TELEGRAM_CHAT_ID"]
for mid in ("142",):
    rec = st["vids"][mid]
    sc = st["zn_sched_yt"][f"a{mid}"]
    at = sc["at"]
    o = out.setdefault(mid, {"at": at})
    try:
        fid, ctext, _sz = relay._msg_media(st, BASE, OWNER, rec)
        rec["capf"] = ctext
        path = relay._fetch_file(BASE, TOKEN, fid)
        cover = zernio.cover_from_video(path)
        o["cover"] = bool(cover)
        if not cover:
            o["err"] = "tiada cover"; save(); continue
        zid = sc.get("zid") or zernio.find_post_id("youtube", at)
        o["zid"] = zid
        wait = (datetime.fromisoformat(at).astimezone(timezone.utc) - datetime.now(timezone.utc)).total_seconds()
        o["wait_s"] = int(wait)
        if mid != "134" and wait > 600 and zid:
            zernio.delete_post(zid)
            o["deleted"] = True
            url = zernio.upload(path)
            title = relay._yt_caption(rec.get("title") or "", rec.get("capf") or "")
            resp = zernio.youtube_schedule(acc, url, title, rec.get("capf") or "", at, cover_url=cover)
            o["new_zid"] = ((resp or {}).get("post") or {}).get("_id")
            o["mode"] = "recreate"
        else:
            o["mode"] = "after_publish"
            for _ in range(60):
                p = zernio.get_post(zid)
                if (p.get("status") or "") == "published":
                    break
                time.sleep(20)
            o["status"] = p.get("status")
            time.sleep(60)
            for n in range(5):
                try:
                    o["meta"] = zernio.set_youtube_thumbnail(zid, cover)
                    break
                except Exception as e:
                    o["meta_err"] = str(e)[:300]
                    time.sleep(45)
    except Exception as e:
        o["err"] = str(e)[:400]
    save()
