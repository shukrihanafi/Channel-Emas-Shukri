"""Semakan sambungan Zernio: senarai akaun TikTok/YouTube dan hantar keputusan ke Telegram."""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import os, requests, zernio


def say(msg):
    try:
        requests.post(f"https://api.telegram.org/bot{os.getenv('TELEGRAM_BOT_TOKEN')}/sendMessage",
                      data={"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "text": msg}, timeout=30)
    except Exception as e:
        print("Telegram gagal:", e)


try:
    if not zernio.enabled():
        raise RuntimeError("kunci ZERNIO_API_KEY tiada")
    acc = zernio.accounts()
    print("PLATFORMS:", sorted(acc))
    ok = [p for p in ("tiktok", "youtube") if p in acc]
    miss = [p for p in ("tiktok", "youtube") if p not in acc]
    say("✅ Zernio: kunci berfungsi. Akaun ditemui: " + ", ".join(ok) + ("." if not miss else f". TIDAK ditemui: {', '.join(miss)}."))
except Exception as e:
    say(f"⚠️ Zernio semakan gagal: {str(e)[:300]}")
    raise
