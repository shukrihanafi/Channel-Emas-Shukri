"""Sekali guna: cari nombor mesej episod 1-10 dalam MEDIA APPROVAL (forward ke chat bot, padam salinan) dan simpan dalam data/siri.json."""
import kumpulan
import json, os, subprocess, sys, time
import requests
import send_for_approval as sfa
import tag

token, owner = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
chat = sfa._video_chat("")
HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "data", "siri.json")
git = lambda *a: subprocess.run(["git", *a], cwd=HERE, capture_output=True, text=True)


def tg(method, **d):
    for _ in range(6):
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=d, timeout=60).json()
        except requests.exceptions.ConnectionError:
            time.sleep(8)
            continue
        if r.get("ok"):
            return r["result"]
        wait = r.get("parameters", {}).get("retry_after")
        if not wait:
            return None
        time.sleep(wait + 1)


def intai(mid):
    f = tg("forwardMessage", chat_id=owner, from_chat_id=chat, message_id=mid, disable_notification="true")
    if f:
        tg("deleteMessage", chat_id=owner, message_id=f["message_id"])
    time.sleep(1.2)
    return f or {}


items = json.load(open(P, encoding="utf-8"))
want = {tag.bare(x["caption"]).strip(): x["ep"] for x in items}
t = tg("sendMessage", chat_id=chat, text=".", disable_notification="true")
tg("deleteMessage", chat_id=chat, message_id=t["message_id"])
found = {}
for c in range(t["message_id"] - 1, t["message_id"] - 150, -1):
    f = intai(c)
    ep = want.get(tag.bare(f.get("caption") or "").strip()) if f.get("video") else None
    if ep and ep not in found:
        for s in (c - 1, c - 2, c - 3):
            if (intai(s).get("text") or "").startswith("#Schedule") and intai(s).get("text", "").split("\n")[0].endswith(f"Episod {ep}"):
                found[ep] = (c, s)
                print("jumpa episod", ep, c, s)
                break
    if len(found) == len(items):
        break
if len(found) != len(items):
    sys.exit(f"jumpa {sorted(found)} sahaja")
for _ in range(10):
    git("fetch", "-q", "origin", "main")
    git("reset", "-q", "--hard", "origin/main")
    items = json.load(open(P, encoding="utf-8"))
    for x in items:
        x["mid"], x["sid"] = found[x["ep"]]
    json.dump(items, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    git("add", "data/siri.json")
    git("-c", "user.name=channel-bot", "-c", "user.email=bot@users.noreply.github.com", "commit", "-q", "-m", "siri: nombor mesej MEDIA APPROVAL")
    if git("push", "-q", "origin", "HEAD:main").returncode == 0:
        break
    time.sleep(3)
else:
    sys.exit("gagal simpan")
