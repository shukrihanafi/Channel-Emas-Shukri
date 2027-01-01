"""Pratonton carousel / mesej bergambar sebelum auto push: Shukri boleh tukar gambar, ayat, caption atau batalkan.
Workflow carousel/mesej menghantar pratonton dan menunggu; relay merekod arahan dalam state.json (relay.pv)."""
import datetime, json, os, re, subprocess, time
import requests

MYT = datetime.timezone(datetime.timedelta(hours=8))
NAMA = {"car": "CAROUSEL", "mesej": "MESEJ BERGAMBAR"}
FAIL = {"car": "data/carousel_state.json", "mesej": "data/mesej_state.json"}
ARAHAN = {"car": "• caption: ayat baru\n• tajuk: TAJUK BARU\n• ayat 2: baris besar (baris bawahnya = ayat kecil). Boleh ayat 2 hingga 5.",
          "mesej": "• caption: ayat baru\n• ayat: ayat baru\n• soalan: soalan baru?"}


def _hari():
    return datetime.datetime.now(MYT).date().isoformat()


def _baca(p):
    try:
        with open(p, encoding="utf-8") as f: return json.load(f)
    except Exception:
        return {}


def ubah(jenis, hari=None):
    """Perubahan yang Shukri minta untuk hari ini."""
    d = _baca("data/state.json").get("relay", {}).get("pv", {}).get(jenis, {})
    return d if d.get("tarikh") == (hari or _hari()) else {}


# ---------- sisi workflow ----------
def chat():
    """SEMUA pratonton ke kumpulan MEDIA APPROVAL (Shukri 1/1/2027); chat bot hanya jika kumpulan belum didaftar."""
    return str(_baca("data/state.json").get("relay", {}).get("video_chat") or os.environ["TELEGRAM_CHAT_ID"])


def butang(jenis, hari, henti=False):
    k = lambda t, a: {"text": t, "callback_data": f"pv:{jenis}:{a}:{hari}"}
    return {"inline_keyboard": [[k("🔄 Tukar gambar", "g")], [k("▶️ Siar semula", "s") if henti else k("⛔ Jangan siar hari ini", "h")]]}


def panel(jenis, hari, sasar):
    """Mesej kawalan di bawah gambar pratonton."""
    teks = (f"🖼 PRATONTON {NAMA[jenis]}\nAkan disiar automatik pukul {sasar:%H:%M}. Kalau ok, tak perlu buat apa-apa.\n\n"
            f"Nak ubah? Tekan butang, atau REPLY mesej ini:\n{ARAHAN[jenis]}")
    requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
                  data={"chat_id": chat(), "text": teks, "reply_markup": json.dumps(butang(jenis, hari))}, timeout=(10, 60))


def _tarik():
    subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"])


def tunggu(jenis, sasar, bina, hantar, lapor):
    """Bina, hantar pratonton, tunggu masa siar sambil ikut arahan. Pulang (hasil, batal)."""
    hari = sasar.date().isoformat(); now = lambda: datetime.datetime.now(MYT)
    sasar = max(sasar, now() + datetime.timedelta(minutes=10))  # larian lewat pun tetap ada masa untuk tengok
    _tarik(); u = ubah(jenis, hari); v = u.get("v", 0)
    hasil = bina(u); hantar(hasil); panel(jenis, hari, sasar)
    while True:
        _tarik(); u = ubah(jenis, hari)
        if u.get("v", 0) != v:
            v = u.get("v", 0)
            try:
                baru = bina(u)
                if not u.get("henti"):
                    sasar = max(sasar, now() + datetime.timedelta(minutes=10))  # masa untuk lihat versi baru
                    hantar(baru); panel(jenis, hari, sasar)
                hasil = baru
            except Exception as e:
                lapor(f"perubahan tidak dapat dibuat ({str(e)[:100]}). Versi sebelum ini dikekalkan.")
        if now() >= sasar:
            return hasil, bool(u.get("henti"))
        time.sleep(max(1, min(40, (sasar - now()).total_seconds())))


# ---------- sisi relay ----------
def _rekod(rs, jenis):
    pv = rs.setdefault("pv", {}); d = pv.get(jenis) or {}
    if d.get("tarikh") != _hari():
        d = {"tarikh": _hari()}
    pv[jenis] = d
    return d


def _sudah(jenis):
    return _baca(FAIL[jenis]).get("done") == _hari()


def tekan(rs, cb, base, tg):
    _, jenis, a, hari = cb["data"].split(":")
    jawab = lambda t: tg(base, "answerCallbackQuery", callback_query_id=cb["id"], text=t, show_alert="true")
    if hari != _hari() or _sudah(jenis):
        return jawab("Sudah lepas masa. Tak boleh diubah lagi.")
    d = _rekod(rs, jenis); d["v"] = d.get("v", 0) + 1
    if a == "g":
        d["g"] = d.get("g", 0) + 1; t = "Gambar sedang ditukar. Pratonton baru sampai dalam beberapa minit."
    else:
        d["henti"] = a == "h"; t = "Dibatalkan untuk hari ini." if a == "h" else "Akan disiar semula."
        m = cb.get("message") or {}
        tg(base, "editMessageReplyMarkup", chat_id=m.get("chat", {}).get("id"), message_id=m.get("message_id"),
           reply_markup=json.dumps(butang(jenis, hari, d["henti"])))
    jawab(t)


def lain(rs, m, base, tg):
    """Jaring keselamatan: balasan pada gambar pratonton, atau arahan tanpa REPLY, jangan sampai tersiar."""
    teks = (m.get("text") or "").strip()
    r = m.get("reply_to_message") or {}
    if not teks or not (((r.get("from") or {}).get("is_bot") and r.get("photo")) or re.match(r"(?i)(caption|tajuk|soalan|ayat(\s*[2-5])?)\s*:", teks)):
        return False
    tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"],
       text="Tidak disiarkan. Untuk ubah pratonton, REPLY mesej yang bermula \"🖼 PRATONTON\".")
    return True


def mesej(rs, m, base, tg):
    """True jika mesej ini arahan pratonton (supaya TIDAK disiarkan)."""
    asal = (m.get("reply_to_message") or {}).get("text") or ""
    teks = (m.get("text") or "").strip()
    jenis = next((k for k, n in NAMA.items() if asal.startswith(f"🖼 PRATONTON {n}")), None)
    if not jenis:
        return False
    balas = lambda t: tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"], text=t)
    if _sudah(jenis):
        balas("⚠️ Sudah disiar, tak boleh diubah lagi."); return True
    baru = {}
    r = re.match(r"(?is)\s*(caption|tajuk)\s*:\s*(.+)", teks)
    if r and (r[1].lower() == "caption" or jenis == "car"):
        baru[r[1].lower()] = r[2].strip()
    elif jenis == "car":
        r = re.match(r"(?is)\s*ayat\s*([2-5])\s*:\s*(.+)", teks)
        if r: baru["ayat"] = {r[1]: [x.strip() for x in r[2].split("\n") if x.strip()]}
    else:
        for k, val in re.findall(r"(?ims)^\s*(ayat|soalan)\s*:\s*(.+?)(?=^\s*(?:ayat|soalan)\s*:|\Z)", teks):
            baru[k.lower()] = " ".join(val.split())
    if not baru:
        balas("Saya tak faham arahan tu (tidak disiarkan ke mana-mana). Reply pratonton guna:\n" + ARAHAN[jenis]); return True
    d = _rekod(rs, jenis); d["v"] = d.get("v", 0) + 1
    if jenis == "car" and "ayat" in baru:
        d.setdefault("ayat", {}).update(baru.pop("ayat"))
    d.update(baru)
    balas("✅ Diterima. Pratonton baru akan sampai dalam beberapa minit.")
    return True
