import os, json
import zernio, relay
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]; BASE = f"https://api.telegram.org/bot{TOKEN}"; OWNER = os.environ["TELEGRAM_CHAT_ID"]
st = json.load(open("data/state.json"))["relay"]
os.makedirs("debug", exist_ok=True); o = {}
def save(): json.dump(o, open("debug/yt_fix.json", "w"), indent=1)
try:
    rec = st["vids"]["144"]; sc = st["zn_sched_yt"]["a144"]; at = sc["at"]
    fid, ctext, _ = relay._msg_media(st, BASE, OWNER, rec)
    path = relay._fetch_file(BASE, TOKEN, fid)
    cover = zernio.cover_from_video(path); o["cover"] = bool(cover)
    if cover:
        zernio.delete_post(sc["zid"]); o["deleted"] = True
        url = zernio.upload(path)
        title = relay._yt_caption(rec.get("title") or "", ctext)
        resp = zernio.youtube_schedule(zernio.accounts()["youtube"], url, title, ctext, at, cover_url=cover)
        o["new_zid"] = ((resp or {}).get("post") or {}).get("_id")
except Exception as e:
    o["err"] = str(e)[:400]
save()
