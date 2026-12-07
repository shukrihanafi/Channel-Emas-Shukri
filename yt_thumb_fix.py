import os, json, time
import zernio, relay
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]; BASE = f"https://api.telegram.org/bot{TOKEN}"
OWNER = os.environ["TELEGRAM_CHAT_ID"]
st = json.load(open("data/state.json"))["relay"]
rec = st["vids"]["134"]; zid = st["zn_sched_yt"]["a134"]["zid"]
os.makedirs("debug", exist_ok=True); o = {}
def save(): json.dump(o, open("debug/yt_fix.json", "w"), indent=1, default=str)
try:
    p = zernio.get_post(zid)
    o["status"] = p.get("status"); o["platforms"] = [{k: x.get(k) for k in ("status", "platformPostUrl", "publishedAt", "error")} for x in p.get("platforms", [])]
    fid, ctext, _ = relay._msg_media(st, BASE, OWNER, rec)
    cover = zernio.cover_from_video(relay._fetch_file(BASE, TOKEN, fid)); o["cover"] = bool(cover)
    for n in range(4):
        try:
            o["meta"] = zernio.set_youtube_thumbnail(zid, cover); o.pop("meta_err", None); break
        except Exception as e:
            o["meta_err"] = str(e)[:300]; time.sleep(40)
except Exception as e:
    o["err"] = str(e)[:400]
save()
