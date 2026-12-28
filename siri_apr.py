"""Papar video siri (data/siri.json) dalam MEDIA APPROVAL sebagai #Schedule, TANPA butang post
(jadual dipegang oleh siri.py, jadi tiada risiko post dua kali)."""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import datetime, json, os, sys, time
import requests
import send_for_approval as sfa

token = os.environ["TELEGRAM_BOT_TOKEN"]
chat = sfa._video_chat("")
if not chat:
    sys.exit("kumpulan MEDIA APPROVAL tidak dijumpai")


def tg(method, **d):
    for _ in range(5):
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=d, timeout=60).json()
        except requests.exceptions.ConnectionError:  # sambungan diputuskan semasa jabat tangan: cuba lagi
            time.sleep(10)
            r = {"description": "sambungan gagal"}
            continue
        if r.get("ok"):
            return r["result"]
        time.sleep(r.get("parameters", {}).get("retry_after", 5) + 1)
    sys.exit(f"{method} gagal: {r.get('description')}")


here = os.path.dirname(os.path.abspath(__file__))
for x in json.load(open(os.path.join(here, "data", "siri.json"), encoding="utf-8")):
    if x["ep"] < 3:  # episod 1-2 sudah dipapar
        continue
    d = datetime.date.fromisoformat(x["date"])
    s = tg("sendMessage", chat_id=chat, disable_notification="true",
           text=f"#Schedule {d.day:02d}/{d.month:02d} 20:45 · Episod {x['ep']}\nAuto post: FB, Threads, IG, TikTok, YouTube. Tak perlu tekan apa-apa.")
    tg("sendVideo", chat_id=chat, video=x["file_id"], caption=x["caption"], reply_to_message_id=s["message_id"],
       disable_notification="true", supports_streaming="true")
    print("ok", x["ep"])
    time.sleep(4)
