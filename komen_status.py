"""Status balasan komen: tanda alert '⏳ Belum balas' / '✅ Dah balas' dan ringkasan malam.
Repo AWAM: nama, teks dan pautan komen disimpan DISULITKAN sahaja; log hanya kiraan."""
import base64, datetime, hashlib, json, os, time

MYT = datetime.timezone(datetime.timedelta(hours=8))
HARI = 7          # komen dijejak selama 7 hari
JAM_RINGKAS = 21  # ringkasan 'belum balas' 9 malam


def _fernet():
    from cryptography.fernet import Fernet
    seed = os.environ["TELEGRAM_BOT_TOKEN"].strip() + "|komen"
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(seed.encode()).digest()))


def muat(st):
    try:
        return json.loads(_fernet().decrypt(st["buka"].encode()))
    except Exception:
        return []


def simpan(st, senarai):
    st["buka"] = _fernet().encrypt(json.dumps(senarai, ensure_ascii=False).encode()).decode()


def semak(item, cek):
    """Kemas kini status setiap komen yang belum dibalas. ok: True = dah balas, False = belum, None = tak dapat disemak."""
    for x in item:
        if x.get("r") and x.get("ok") is not True:
            try:
                x["ok"] = bool(cek(x["r"]))
            except Exception as e:
                print("status", x["r"].get("s"), "gagal disemak", type(e).__name__)


def _satu(i, x):
    baris = x["t"].split("\n")
    if x.get("ok") is not None:
        baris[0] += " · " + ("✅ Dah balas" if x["ok"] else "⏳ Belum balas")
    return f"{i}. " + "\n".join(baris)


def mesej(masa, item):
    L = [f"🔔 <b>ALERT KOMEN</b> · {masa}", "━━━━━━━━━━━━━━"]
    for i, x in enumerate(item[:10], 1):
        L += [_satu(i, x), ""]
    if len(item) > 10:
        L.append(f"…dan {len(item) - 10} lagi. Sila semak aplikasi.")
    return "\n".join(L).strip()


def ringkasan(belum):
    L = [f"⏳ <b>BELUM BALAS ({len(belum)})</b> · {datetime.datetime.now(MYT):%d/%m}", "━━━━━━━━━━━━━━"]
    for i, x in enumerate(belum[:20], 1):
        b = x["t"].split("\n")
        bahagian = [b[0]] + [s.replace("👤 ", "") for s in b[1:] if s.startswith("👤")] + [s.replace("👉 ", "") for s in b[1:] if s.startswith("👉")]
        L.append(f"{i}. " + " · ".join(bahagian))
    if len(belum) > 20:
        L.append(f"…dan {len(belum) - 20} lagi.")
    return "\n".join(L)


def kemas(st, buka, cek, tg):
    """Semak semula alert lama, ubah mesej jika status berubah, buang yang selesai, hantar ringkasan malam."""
    kekal = []
    for a in buka:
        if time.time() - a["w"] > HARI * 86400:
            continue
        sebelum = [x.get("ok") for x in a["item"]]
        semak(a["item"], cek)
        if a.get("mid") and [x.get("ok") for x in a["item"]] != sebelum:
            if not tg("editMessageText", message_id=a["mid"], text=mesej(a["masa"], a["item"]), parse_mode="HTML",
                      disable_web_page_preview="true"):
                print("status: mesej alert gagal dikemas kini")
        if any(x.get("r") and x.get("ok") is not True for x in a["item"]):
            kekal.append(a)
    now = datetime.datetime.now(MYT)
    if now.hour >= JAM_RINGKAS and st.get("ringkas") != now.date().isoformat():
        belum = [x for a in kekal for x in a["item"] if x.get("ok") is False]
        if not belum or tg("sendMessage", text=ringkasan(belum), parse_mode="HTML", disable_web_page_preview="true"):
            st["ringkas"] = now.date().isoformat()
    print("status: dijejak", sum(1 for a in kekal for x in a["item"] if x.get("r") and x.get("ok") is not True))
    return kekal
