"""Kumpulan Telegram "BOT SHUKRI" (didaftar dengan /bot di dalam kumpulan): laporan sosmed, alert komen,
jadual auto push dan semua alert ralat. Berjaya hanya ke sini jika pernah gagal. Arahan dan pratonton kekal di chat bot."""
import json, os, re
import requests

SF = "data/state.json"
GAGAL = re.compile(r"(\A\s*(<b>)?\s*(⚠️|❌))|(^\s*(\d+\.\s*)?❌ )", re.M)
# Berjaya masuk kumpulan HANYA jika sebelum itu gagal (PULIH = sedang cuba semula selepas alert gagal)
PULIH = False
BERJAYA = re.compile(r"\A\s*✅[^\n]*berjaya selepas dicuba semula")
SIAP = re.compile(r"\A\s*(✅|♻️)[^\n]*(SUDAH DISIAR|sudah disiar|Sudah dihantar)")


def kumpulan():
    """ID kumpulan BOT SHUKRI, atau None jika belum didaftar."""
    try:
        with open(SF, encoding="utf-8") as f: return json.load(f).get("relay", {}).get("bot_group")
    except Exception:
        return None


def chat():
    """Chat untuk laporan dan alert: kumpulan jika sudah didaftar, jika tidak chat bot."""
    return str(kumpulan() or os.environ.get("TELEGRAM_CHAT_ID", ""))


def ralat(data):
    """Benar jika mesej ini alert ralat (bukan balasan arahan atau mesej berbutang)."""
    if data.get("reply_to_message_id") or data.get("reply_markup"): return False
    teks = str(data.get("text") or "")
    return bool(GAGAL.search(teks) or BERJAYA.search(teks) or (PULIH and SIAP.search(teks)))


def _pasang():
    asal = requests.sessions.Session.request
    if getattr(asal, "_kumpulan", False): return

    def request(self, method, url, *a, **kw):
        data = kw.get("data")
        # Masa sambung (10s) turut mengehadkan MUAT NAIK; rangkaian tersekat sekejap = "write operation timed out".
        t = kw.get("timeout")
        if isinstance(t, tuple) and (kw.get("files") or hasattr(data, "read")) and t[0] < 60:
            kw["timeout"] = (60, t[1])
        if str(url).startswith("https://api.telegram.org/") and str(url).endswith("/sendMessage") and isinstance(data, dict):
            owner, grp = os.environ.get("TELEGRAM_CHAT_ID", ""), kumpulan()
            if grp and owner and str(data.get("chat_id")) == owner and ralat(data):
                r = asal(self, method, url, *a, **{**kw, "data": {**data, "chat_id": grp}})
                if r.status_code < 300: return r  # gagal (bot dikeluarkan dll): jatuh balik ke chat bot
        return asal(self, method, url, *a, **kw)

    request._kumpulan = True
    requests.sessions.Session.request = request


def _baca(p):
    try:
        with open(p, encoding="utf-8") as f: return json.load(f)
    except Exception:
        return {}


def daftar(st, rs, gid, base, owner):
    """Daftarkan kumpulan, salin jadual, laporan sosmed dan alert komen ke situ (ikut turutan); pin jadual dan laporan sahaja.
    Mesej lama di chat bot hanya dinyahpin, tidak dipadam."""
    rs["bot_group"] = gid

    def tg(method, **d):
        try:
            r = requests.post(f"{base}/{method}", data=d, timeout=(10, 60))
            return r.json().get("result") if r.status_code < 300 else None
        except (requests.RequestException, ValueError):
            return None

    jd = st.get("pin_jadual", {}); lap = _baca("laporan_state.json"); al = _baca("data/alert_state.json")
    tg("sendMessage", chat_id=gid, text="✅ Kumpulan BOT SHUKRI didaftarkan. Laporan sosmed, alert komen, jadual auto push dan alert ralat akan sampai di sini.")
    kurang = []
    for nama, kunci, ids, semua in (("jadual auto push", "jadual", [jd.get("mid"), jd.get("mid2")], True),
                                    ("laporan sosmed", "laporan", [lap.get("msg_id"), lap.get("msg_id2")], False),
                                    ("alert komen", "alert", [al.get("pin")], False)):
        ids = sorted(i for i in ids if i)
        res = tg("copyMessages", chat_id=gid, from_chat_id=owner, message_ids=json.dumps(ids)) if ids else None
        if not res or len(res) != len(ids):
            kurang.append(nama); continue
        baru = [x["message_id"] for x in res]
        rs.setdefault("pindah", {})[kunci] = baru
        ok = [tg("pinChatMessage", chat_id=gid, message_id=m, disable_notification="true") for m in ([] if kunci == "alert" else baru if semua else baru[:1])]  # alert komen tidak dipin
        if not all(ok):
            kurang.append(f"pin {nama}"); continue
        for m in ids: tg("unpinChatMessage", chat_id=owner, message_id=m)
        if kunci == "jadual": jd["mid"], jd["mid2"] = baru[0], baru[-1]
    if kurang:
        tg("sendMessage", chat_id=gid, text="⚠️ Belum dapat dipindahkan: " + ", ".join(kurang) + ". Pastikan bot ialah admin, kemudian taip /bot sekali lagi.")


_pasang()
