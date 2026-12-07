import os, json
import zernio, relay
tok = os.environ["TELEGRAM_BOT_TOKEN"]; base = f"https://api.telegram.org/bot{tok}"; owner = os.environ["TELEGRAM_CHAT_ID"]
rs = json.load(open("data/state.json"))["relay"]
out = {}
for mid, rec in sorted(rs["vids"].items(), key=lambda x: int(x[0])):
    if rec.get("type", "Video") != "Video" or not rec.get("chat"):
        continue
    try:
        med = relay._msg_media(rs, base, owner, rec)
        out[mid] = zernio.has_thumbnail(relay._fetch_file(base, tok, med[0])) if med else "tiada media"
    except Exception as e:
        out[mid] = "ralat " + str(e)[:60]
print("HASIL", json.dumps(out))
