"""Salinan posting automatik ke MEDIA APPROVAL dengan caption 'shukriee.com/fb', untuk Shukri salin ke FB peribadi.
Posting yang lalu butang kelulusan sudah ada di sana, jadi tidak disalin. Gagal salin TIDAK sekali-kali menghentikan siaran."""
import json
import os

import requests

from tag import kapsyen_fb, tag

SF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "state.json")


def salin(teks, fail=(), video=False):
    try:
        chat = json.load(open(SF)).get("relay", {}).get("video_chat")
        if not chat or not teks and not fail:
            return
        base = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}"

        def hantar(method, data, files=None):
            r = requests.post(f"{base}/{method}", data={"chat_id": chat, "disable_notification": "true", **data}, files=files, timeout=(10, 300))
            if r.status_code != 200:
                raise RuntimeError(f"status {r.status_code}")

        fail = [f for f in fail if f]
        penuh = tag(teks or "", "fb")
        cap = kapsyen_fb(teks or "") if len(penuh) <= 1024 else ""  # caption panjang: gambar dahulu, ayat penuh berasingan
        if len(fail) > 1:
            media = [{"type": "photo", "media": f"attach://p{i}", **({"caption": cap} if i == 0 and cap else {})} for i in range(len(fail))]
            hantar("sendMediaGroup", {"media": json.dumps(media)}, {f"p{i}": open(p, "rb") for i, p in enumerate(fail)})
        elif fail:
            method, medan = ("sendVideo", "video") if video else ("sendPhoto", "photo")
            hantar(method, {"caption": cap, **({"supports_streaming": "true"} if video else {})}, {medan: open(fail[0], "rb")})
        if penuh and (not fail or not cap):
            hantar("sendMessage", {"text": penuh[:4096], "disable_web_page_preview": "true"})
    except Exception as e:  # jangan cetak butiran: log repo ini terbuka
        print("Salinan /fb ke MEDIA APPROVAL gagal:", type(e).__name__)
