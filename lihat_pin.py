"""Lihat sahaja: pin teratas bagi setiap chat yang bot guna (tiada perubahan)."""
import json, os
import requests
import kumpulan

T = os.environ["TELEGRAM_BOT_TOKEN"]


def tg(m, **d):
    return requests.post(f"https://api.telegram.org/bot{T}/{m}", data=d, timeout=60).json()


st = json.load(open("data/state.json")).get("relay", {})
calon = {"kumpulan laporan": kumpulan.chat(), "chat bot": os.environ.get("TELEGRAM_CHAT_ID"), "channel": os.environ.get("TELEGRAM_CHANNEL"),
         "kumpulan video": st.get("video_chat")}
for nama, cid in calon.items():
    if not cid:
        print(nama, ": tiada ID")
        continue
    r = tg("getChat", chat_id=cid)
    res = r.get("result") or {}
    pm = res.get("pinned_message") or {}
    print(nama, "|", res.get("type"), res.get("title") or res.get("username") or res.get("first_name"), "| pin teratas:", pm.get("message_id"),
          "|", ((pm.get("caption") or pm.get("text") or "")[:50]).replace("\n", " "), "|", "" if r.get("ok") else r.get("description"))
