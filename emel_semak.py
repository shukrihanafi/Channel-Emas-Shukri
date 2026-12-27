"""Peringatan harian 9 malam: semak email ujian hantar seorang-seorang.
Berhenti sendiri bila Shukri tekan butang 'Dah semak' (relay merekod dalam data/state.json -> relay.emsemak)
atau selepas 14 hari."""
import datetime, json, os, sys
import requests

import kumpulan

MYT = datetime.timezone(datetime.timedelta(hours=8))
MULA = datetime.date(2026, 12, 27)
HAD_HARI = 14


def _baca(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def selesai():
    return bool(_baca("data/state.json").get("relay", {}).get("emsemak", {}).get("selesai"))


def teks():
    return ("PERINGATAN: semak email ujian\n\n"
            "Email ujian hantar seorang-seorang dah ada di peti shukripublicgold@gmail.com. "
            "Cari email yang bermula [UJIAN] INDIVIDU.\n\n"
            "Semak: ada \"Hi Shukri\" di atas, tekan \"Klik sini untuk WhatsApp saya\", dan pautan hujung email nampak \"shukriee.com\" sahaja.\n\n"
            "Lepas semak, beritahu Claude \"ok\" atau apa yang tak kena. "
            "Tekan butang di bawah supaya peringatan ini berhenti.")


def butang():
    return {"inline_keyboard": [[{"text": "✅ Dah semak", "callback_data": "em:ok"}]]}


def hantar():
    hari = datetime.datetime.now(MYT).date()
    if selesai():
        print("Sudah disemak. Tiada peringatan.")
        return
    if (hari - MULA).days >= HAD_HARI:
        print("Had peringatan tamat.")
        return
    r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
                      data={"chat_id": kumpulan.chat(), "text": teks(),
                            "reply_markup": json.dumps(butang())}, timeout=30)
    print("Peringatan dihantar:", r.status_code)
    if r.status_code != 200:
        sys.exit(1)


def tekan(rs, cb, base, tg):
    """Butang 'Dah semak' ditekan: henti peringatan."""
    rs["emsemak"] = {"selesai": True, "pada": datetime.datetime.now(MYT).isoformat(timespec="seconds")}
    tg(base, "answerCallbackQuery", callback_query_id=cb["id"], text="Peringatan dihentikan. Terima kasih.")
    m = cb.get("message") or {}
    if m.get("chat", {}).get("id") and m.get("message_id"):
        tg(base, "editMessageReplyMarkup", chat_id=m["chat"]["id"], message_id=m["message_id"],
           reply_markup=json.dumps({"inline_keyboard": [[{"text": "✅ Sudah disemak", "callback_data": "noop"}]]}))


if __name__ == "__main__":
    hantar()
