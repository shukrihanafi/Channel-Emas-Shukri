"""Butang Telegram untuk video overlay: Batal / Ubah ayat. Lalai tetap auto post (tak tekan apa-apa = disiar).
Relay menulis arahan terus ke data/overlay_cmd.json (API GitHub, serta-merta); overlay_daily.py membacanya sebelum siar."""
import os, re, json, base64, datetime, time, requests

FAIL = "data/overlay_cmd.json"
MYT = datetime.timezone(datetime.timedelta(hours=8))
KOD = re.compile(r"Kod: (\S+)")
BARIS = re.compile(r"^\s*(?:ubah\s+)?([1-5])\s*[.):\-]\s*(\S.*?)\s*$", re.I)
MAKS = 60
CAP = re.compile(r"^\s*/?caption[ \t:]*(\n|$)", re.I)  # mesej "caption" + baris baharu = caption video seterusnya


def kemas_caption(t):
    """Caption mesti bermula Amboi dan berakhir shukriee.com."""
    t = t.strip()
    if not t.lower().startswith("amboi"): t = "Amboi... " + t
    if t.splitlines()[-1].strip().lower() != "shukriee.com": t += "\n\nshukriee.com"
    return t
MULA = re.compile(r"^\s*/?overlay\b(?:[ \t]+(pagi|malam)\b)?[ \t:]*", re.I)  # "overlay pagi" / "overlay malam" + ayat
SLOT_PERTAMA = datetime.datetime(2026, 12, 23, 7, 39, tzinfo=MYT)
BANTUAN = ("Tulis overlay pagi atau overlay malam, kemudian satu baris satu ayat:\n\noverlay pagi\nAmboi... ayat pembuka\nisi pertama\nisi kedua\nisi ketiga\nKlik BIO saya\n\n"
           f"Nota: maksimum {MAKS} huruf (bukan patah perkataan) setiap baris.\nNak tahan video: overlay pagi batal")


def seterusnya(now=None, pilih=None, langkau=()):
    """(kod, label) video seterusnya yang masih sempat diubah."""
    now = now or datetime.datetime.now(MYT)
    for d in range(30):
        day = now.date() + datetime.timedelta(days=d)
        for slot, h, m in (("pagi", 7, 39), ("malam", 22, 9)):
            t = datetime.datetime(day.year, day.month, day.day, h, m, tzinfo=MYT)
            if (pilih in (None, slot)) and t >= SLOT_PERTAMA and t > now + datetime.timedelta(minutes=10) and f"{day.isoformat()}-{slot}" not in langkau:
                return f"{day.isoformat()}-{slot}", f"{h}:{m:02d} {'pagi' if slot == 'pagi' else 'malam'}, {day.day}/{day.month}"


def keyboard(key, batal=False):
    if batal:
        return {"inline_keyboard": [[{"text": "↩️ Jangan batal (siar)", "callback_data": "ovr|" + key}]]}
    return {"inline_keyboard": [[{"text": "❌ Batal", "callback_data": "ovb|" + key}, {"text": "✏️ Ubah ayat", "callback_data": "ovu|" + key}]]}


def parse(text):
    """'2. ayat baharu' (satu atau beberapa baris) -> {"2": "ayat baharu"}; None jika format salah."""
    out = {}
    for line in (text or "").strip().splitlines():
        if not line.strip(): continue
        m = BARIS.match(line)
        if not m or len(m[2]) > MAKS: return None
        t = m[2]
        if m[1] == "1" and not t.lower().startswith("amboi"): t = "Amboi... " + t
        out[m[1]] = t
    return out or None


def baca():
    """Semua arahan tersimpan; None jika GitHub tak dapat dibaca."""
    repo, tok = os.getenv("GITHUB_REPOSITORY", ""), os.getenv("GITHUB_TOKEN", "")
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    for i in range(3):
        r = requests.get(f"https://api.github.com/repos/{repo}/contents/{FAIL}", headers=H, params={"ref": "main"}, timeout=20)
        if r.status_code == 404: return {}
        if r.status_code == 200: return json.loads(base64.b64decode(r.json()["content"]) or b"{}")
        time.sleep(1 + i)
    return None


def slot_ayat(data, teks, pilih=None):
    """Ayat baharu masuk slot KOSONG terdekat (tak ganti ayat yang sudah disimpan). Ayat sama ditampal semula kekal di slot asal."""
    isi = {k for k, v in data.items() if v.get("teks") and not v.get("batal")}
    for k in sorted(isi):
        if data[k]["teks"] == teks and (pilih is None or k.endswith(pilih)) and not _lewat(k):
            tarikh, slot = k.rsplit("-", 1); d = datetime.date.fromisoformat(tarikh)
            return k, f"{'7:39 pagi' if slot == 'pagi' else '10:09 malam'}, {d.day}/{d.month}"
    return seterusnya(pilih=pilih, langkau=isi)


def simpan(key, ubah):
    """Gabungkan `ubah` ke dalam arahan untuk `key` dan tulis terus ke GitHub. True jika berjaya."""
    repo, tok = os.getenv("GITHUB_REPOSITORY", ""), os.getenv("GITHUB_TOKEN", "")
    url = f"https://api.github.com/repos/{repo}/contents/{FAIL}"
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    for i in range(4):
        r = requests.get(url, headers=H, params={"ref": "main"}, timeout=20)
        if r.status_code not in (200, 404): time.sleep(1 + i); continue
        data, sha = {}, None
        if r.status_code == 200:
            sha = r.json()["sha"]; data = json.loads(base64.b64decode(r.json()["content"]) or b"{}")
        cur = data.get(key, {})
        for k, v in ubah.items():
            cur[k] = {**cur.get(k, {}), **v} if k == "teks" else v
        data = {k: v for k, v in sorted(data.items())[-10:]}; data[key] = cur
        body = {"message": "overlay: arahan dari Telegram", "branch": "main", "content": base64.b64encode(json.dumps(data, ensure_ascii=False, indent=1).encode()).decode()}
        if sha: body["sha"] = sha
        if requests.put(url, headers=H, json=body, timeout=20).status_code in (200, 201): return True
        time.sleep(1 + i)
    return False


def _lewat(key):
    """Masa siar sudah lepas lebih 30 minit: butang lama tidak lagi berfungsi."""
    try:
        d, slot = key.rsplit("-", 1)
        h, m = {"pagi": (7, 39), "malam": (22, 9)}[slot]
        t = datetime.datetime.fromisoformat(d).replace(hour=h, minute=m, tzinfo=MYT)
        return datetime.datetime.now(MYT) > t + datetime.timedelta(minutes=30)
    except (ValueError, KeyError):
        return False  # kod ujian


def minta_pratonton(key):
    """Bina pratonton serta-merta. "larian" jika larian siaran slot itu sudah berjalan (ia hantar sendiri), "bina" jika diminta, None jika gagal."""
    repo, tok = os.getenv("GITHUB_REPOSITORY", ""), os.getenv("GITHUB_TOKEN", "")
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    W = f"https://api.github.com/repos/{repo}/actions/workflows/"
    tarikh, slot = key.rsplit("-", 1)
    mula, akhir = {"pagi": ((4, 0), (10, 0)), "malam": ((20, 0), (23, 50))}[slot]
    try:
        for r in requests.get(W + "overlay-harian.yml/runs", headers=H, params={"per_page": 10}, timeout=20).json().get("workflow_runs", []):
            t = datetime.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).astimezone(MYT)
            if r.get("status") == "in_progress" and t.date().isoformat() == tarikh and datetime.time(*mula) <= t.time() <= datetime.time(*akhir):
                return "larian"
        r = requests.post(W + "overlay-pratonton.yml/dispatches", headers=H, json={"ref": "main", "inputs": {"kod": key}}, timeout=20)
        return "bina" if r.status_code == 204 else None
    except Exception as e:
        print("minta pratonton gagal", str(e)[:100])
        return None


def nota_pratonton(key, now=None):
    r = minta_pratonton(key)
    if r is None: return "Pratonton akan sampai sebelum video disiar."
    now = now or datetime.datetime.now(MYT)
    for h, m, label in ((7, 39, "7:45 pagi"), (22, 9, "10:15 malam")):  # video sebelum ini belum disiar
        t = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if r == "bina" and t - datetime.timedelta(minutes=15) <= now < t: return f"Pratonton sampai sekitar {label}."
    return "Pratonton sampai dalam kira-kira 5 minit."


def butang(rs, cb, base, tg):
    """Tekanan butang ov* (pemilik sudah disahkan oleh relay)."""
    act, _, key = cb.get("data", "").partition("|")
    m = cb.get("message") or {}; chat, mid = m.get("chat", {}).get("id"), m.get("message_id")
    ans = lambda t: tg(base, "answerCallbackQuery", callback_query_id=cb["id"], text=t)
    if _lewat(key): return ans("Video ini sudah lepas masa siar.")
    if act == "ovu":
        rs["ov_wait"] = {"key": key, "till": (datetime.datetime.now(MYT) + datetime.timedelta(minutes=15)).isoformat()}
        ans("Balas dengan nombor baris")
        return tg(base, "sendMessage", chat_id=chat, reply_markup=json.dumps({"force_reply": True}),
                  text=f"✏️ UBAH VIDEO OVERLAY\nBalas mesej ini dengan nombor baris dan ayat baharu, contoh:\n2. Simpan sikit-sikit pun jadi\n\nBoleh beberapa baris. Maksimum {MAKS} huruf setiap baris.\nKod: {key}")
    if not simpan(key, {"batal": act == "ovb"}): return ans("Gagal simpan, tekan sekali lagi.")
    tg(base, "editMessageReplyMarkup", chat_id=chat, message_id=mid, reply_markup=json.dumps(keyboard(key, act == "ovb")))
    ans("Dibatalkan, tak akan disiar" if act == "ovb" else "OK, akan disiar")


def awal(rs, m, base, tg, isi, pilih=None):
    """Ayat yang ditulis terus ("overlay ...") untuk video seterusnya."""
    say = lambda t: tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"], text=t)
    if isi.strip().lower() == "batal":
        key, label = seterusnya(pilih=pilih)
        say(f"❌ Video overlay {label} dibatalkan." if simpan(key, {"batal": True}) else "⚠️ Gagal simpan, hantar sekali lagi.")
        return
    lines = [x.strip() for x in isi.splitlines() if x.strip()]
    if lines and not any(BARIS.match(x) for x in lines) and len(lines) <= 5:  # tanpa nombor: ikut turutan
        lines = [f"{i}. {x}" for i, x in enumerate(lines, 1)]
    teks = parse("\n".join(lines))
    if not teks:
        say(("" if not lines else f"⚠️ Belum disimpan. Ada baris lebih {MAKS} huruf atau format tak betul.\n\n") + BANTUAN)
        return
    data = baca()
    if data is None:
        say("⚠️ Gagal simpan, hantar sekali lagi."); return
    key, label = slot_ayat(data, teks, pilih)
    awal_lagi = key != seterusnya(pilih=pilih)[0]  # ada video lain disiar dulu
    if not simpan(key, {"teks": teks, "batal": False}):
        say("⚠️ Gagal simpan, hantar sekali lagi."); return
    rs.pop("ov_wait", None)
    say(f"✅ Disimpan untuk video {label}:\n" + "\n".join(f"{k}. {v}" for k, v in sorted(teks.items())) + "\n\n" + nota_pratonton(key) + "\nTak tekan apa-apa = auto post.")


def ubah_caption(rs, m, base, tg, isi, key):
    say = lambda t: tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"], text=t)
    if _lewat(key): say("⚠️ Video itu sudah lepas masa siar. Mesej ini tidak disiarkan ke mana-mana."); return
    if not isi.strip():
        say("Tulis: caption (baris pertama), kemudian ayat caption di bawahnya."); return
    cap = kemas_caption(isi)
    if len(cap) > 1024: say("⚠️ Caption terlalu panjang (maksimum 1024 huruf). Belum disimpan."); return
    if not simpan(key, {"caption": cap}): say("⚠️ Gagal simpan, hantar sekali lagi."); return
    rs.pop("ov_wait", None)
    say("✅ Caption disimpan:\n\n" + cap[:3500])


def mesej(rs, m, base, tg):
    """True jika mesej peribadi ini untuk video overlay (JANGAN disalin ke mana-mana channel)."""
    text = (m.get("text") or m.get("caption") or "").strip()
    rep = m.get("reply_to_message") or {}
    rtext = rep.get("text") or rep.get("caption") or ""
    ayat = text.lower() == "batal" or parse(text) or MULA.match(text)  # balasan pada mesej caption yang bukan caption
    if not m.get("photo") and not m.get("video") and (CAP.match(text) or ("CAPTION VIDEO OVERLAY" in rtext and not ayat)):
        k = KOD.search(rtext)
        ubah_caption(rs, m, base, tg, CAP.sub("", text, count=1), k[1] if k else seterusnya()[0]); return True
    if not m.get("photo") and not m.get("video") and MULA.match(text):
        awal(rs, m, base, tg, MULA.sub("", text, count=1), (MULA.match(text)[1] or "").lower() or None); return True
    wait = rs.get("ov_wait") or {}
    tunggu = bool(wait) and datetime.datetime.now(MYT) < datetime.datetime.fromisoformat(wait["till"])
    key = None
    if any(x in rtext for x in ("UBAH VIDEO OVERLAY", "CAPTION VIDEO OVERLAY", "Video overlay")) and KOD.search(rtext): key = KOD.search(rtext)[1]
    elif tunggu and text and len(text) <= 300 and not m.get("photo") and not m.get("video"): key = wait["key"]  # selepas tekan Ubah, teks pendek tak pernah disiar ke channel
    if not key: return False
    say = lambda t: tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"], text=t)
    if _lewat(key): say("⚠️ Video itu sudah lepas masa siar. Mesej ini tidak disiarkan ke mana-mana."); return True
    if text.lower() == "batal":
        say("❌ Dibatalkan, video itu tak akan disiar." if simpan(key, {"batal": True}) else "⚠️ Gagal simpan, hantar sekali lagi.")
        return True
    teks = parse(text)
    if not teks:
        say(f"⚠️ Format: nombor, titik, ayat. Contoh:\n2. Simpan sikit-sikit pun jadi\nMaksimum {MAKS} huruf. Balas mesej ✏️ tadi sekali lagi.")
        return True
    if simpan(key, {"teks": teks, "batal": False}):
        rs.pop("ov_wait", None)
        say("✅ Diterima. " + nota_pratonton(key))
    else:
        say("⚠️ Gagal simpan, hantar sekali lagi.")
    return True
