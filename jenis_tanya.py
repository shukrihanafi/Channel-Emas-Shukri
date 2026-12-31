"""Tanya jenis video melalui butang di MEDIA APPROVAL (percuma, tiada Claude).
Video baharu yang belum ada jenis (bukan daripada Claude/overlay auto) dibalas dengan satu mesej berbutang.
Tekan satu butang: jenis disimpan pada rekod video (relay.vids[mid]["jenis"]) dan dibaca oleh laporan mingguan."""
import json, re, datetime

NAMA = {"m": ("video muka", "Muka"), "v": ("voice over", "Voice over"), "o": ("overlay", "Overlay"),
        "k": ("kartun", "Kartun"), "3": ("3d", "3D"), "c": ("carousel video", "Carousel")}
TUNGGU_S = 600  # tunggu 10 minit: video daripada Claude direkod jenisnya oleh workflow lain
MAKS = 3        # paling banyak 3 soalan baharu setiap pusingan


def _kunci(t):
    # baris pertama tanpa pembuka "Amboi...", sama seperti cara send-video.yml menyimpan caption
    t = (t or "").strip().split("\n")[0]
    t = re.sub(r"(?i)^\s*(amboi\.*\s*|ramai terlepas video ni\.*\s*)", "", t)
    return re.sub(r"\W+", "", t.lower())[:28]


def _log_kunci():
    try:
        return {_kunci(r.get("caption")) for r in json.load(open("data/jenis_log.json", encoding="utf-8"))}
    except Exception:
        return set()


def _cap(rec):
    return rec.get("capf") or rec.get("cap") or rec.get("title") or ""


def tanya(rs, base, tg):
    vids = rs.get("vids", {})
    now = datetime.datetime.now(datetime.timezone.utc)
    if not rs.get("jn_init"):  # kali pertama: video sedia ada sudah dikendalikan (rekod/frame), jangan banjir soalan
        for v in vids.values():
            if not v.get("jenis"):
                v["jn_skip"] = True
        rs["jn_init"] = True
        return
    log = _log_kunci()
    n = 0
    for v in vids.values():
        if v.get("jenis") or v.get("jn_skip") or v.get("jn_msg") or v.get("rc_only") or v.get("rc_arch") or v.get("siri"):
            continue
        if v.get("type", "Video") != "Video" or not v.get("mid") or str(v.get("chat")) != str(rs.get("video_chat")):
            continue
        if _kunci(_cap(v)) in log:
            v["jn_skip"] = True
            continue
        first = v.setdefault("jn_seen", now.isoformat())
        if (now - datetime.datetime.fromisoformat(first)).total_seconds() < TUNGGU_S:
            continue
        if n >= MAKS:
            break
        rows = [[{"text": NAMA[k][1], "callback_data": f"jn|{v['mid']}|{k}"} for k in ("m", "v", "o")],
                [{"text": NAMA[k][1], "callback_data": f"jn|{v['mid']}|{k}"} for k in ("k", "3", "c")]]
        r = tg(base, "sendMessage", chat_id=v["chat"], reply_to_message_id=v["mid"], text="🎬 Jenis video ini? (untuk laporan)",
               reply_markup=json.dumps({"inline_keyboard": rows}))
        try:
            v["jn_msg"] = r.json()["result"]["message_id"]
            n += 1
        except Exception:
            pass  # gagal hantar: cuba lagi pusingan seterusnya


def tekan(rs, cb, base, tg):
    try:
        _, mid, k = cb.get("data", "").split("|")
    except ValueError:
        return
    v = rs.get("vids", {}).get(str(mid))
    if not v or k not in NAMA:
        return tg(base, "answerCallbackQuery", callback_query_id=cb["id"], text="Video tidak dijumpai.")
    v["jenis"] = NAMA[k][0]
    m = cb.get("message") or {}
    tg(base, "editMessageText", chat_id=m.get("chat", {}).get("id"), message_id=m.get("message_id"), text=f"✅ Jenis video: {NAMA[k][1]}")
    tg(base, "answerCallbackQuery", callback_query_id=cb["id"], text=f"Direkod: {NAMA[k][1]}")
