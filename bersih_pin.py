"""Sekali jalan: buang laporan sosmed LAMA yang masih dipin (selepas laporan ganda). Laporan semasa (ID dalam laporan_state.json) kekal dipin."""
import json, os, sys
import requests
import kumpulan

T = os.environ["TELEGRAM_BOT_TOKEN"]
tulen = len(sys.argv) > 1 and sys.argv[1] == "buang"


def tg(m, **d):
    return requests.post(f"https://api.telegram.org/bot{T}/{m}", data=d, timeout=60).json()


chat = kumpulan.chat()
st = json.load(open("laporan_state.json"))
keep = [st["msg_id"], st["msg_id2"]]
top = (tg("getChat", chat_id=chat).get("result") or {}).get("pinned_message") or {}
print("pin teratas:", top.get("message_id"), (top.get("caption") or "")[:40].replace("\n", " "), "| laporan semasa:", keep)
if top.get("message_id") != keep[0]:
    print("Pin teratas bukan laporan semasa, tiada tindakan.")
    sys.exit(0)
tg("unpinChatMessage", chat_id=chat, message_id=keep[0])  # sementara, untuk lihat pin di bawahnya
try:
    nxt = (tg("getChat", chat_id=chat).get("result") or {}).get("pinned_message") or {}
    mid = nxt.get("message_id")
    lama = bool(mid) and mid not in keep and "LAPORAN SOSIAL MEDIA" in (nxt.get("caption") or "")
    print("pin di bawah:", mid, (nxt.get("caption") or "")[:40].replace("\n", " "), "| laporan lama:", lama)
    if lama and tulen:
        print("unpin:", tg("unpinChatMessage", chat_id=chat, message_id=mid))
        for x in (mid, mid + 1):  # album lama: dua gambar berturutan, sebelum laporan semasa
            if x < keep[0]:
                print("padam", x, tg("deleteMessage", chat_id=chat, message_id=x))
finally:
    print("pin semula laporan semasa:", tg("pinChatMessage", chat_id=chat, message_id=keep[0], disable_notification="true"))
