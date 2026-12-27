"""Cari album laporan sosmed lama (selain laporan semasa) dalam kumpulan. Baca dahulu melalui salinan sementara ke chat peribadi (dipadam serta-merta). 'buang' = padam yang dijumpai."""
import json, os, sys, time
import requests
import kumpulan

T = os.environ["TELEGRAM_BOT_TOKEN"]
dm = os.environ["TELEGRAM_CHAT_ID"]
tulen = len(sys.argv) > 1 and sys.argv[1] == "buang"


def tg(m, **d):
    for k in range(4):
        try:
            return requests.post(f"https://api.telegram.org/bot{T}/{m}", data=d, timeout=60).json()
        except requests.exceptions.RequestException as e:
            print("cuba semula", m, k + 1, str(e)[:60])
            time.sleep(2)
    return {"ok": False}


chat = kumpulan.chat()
st = json.load(open("laporan_state.json"))
keep = [st["msg_id"], st["msg_id2"]]
lama = {}
for i in range(max(1, keep[0] - 40), keep[0]):
    r = tg("forwardMessage", chat_id=dm, from_chat_id=chat, message_id=i, disable_notification="true")
    if not r.get("ok"):
        continue
    m = r["result"]
    tg("deleteMessage", chat_id=dm, message_id=m["message_id"])
    cap = (m.get("caption") or m.get("text") or "")[:45].replace("\n", " ")
    print(i, "foto" if m.get("photo") else "lain", "grup:", m.get("media_group_id"), "|", cap)
    if "LAPORAN SOSIAL MEDIA" in cap:
        lama[m.get("media_group_id")] = i
ids = []
for i in range(max(1, keep[0] - 40), keep[0]):
    pass
print("album laporan lama (grup -> mesej pertama):", lama)
if tulen:
    for g, i in lama.items():
        for x in (i, i + 1):
            if x < keep[0]:
                print("padam", x, tg("deleteMessage", chat_id=chat, message_id=x))
