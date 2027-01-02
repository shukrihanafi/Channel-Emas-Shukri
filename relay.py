"""Geganti posting manual Telegram -> WhatsApp Channel (dan Telegram Channel).

A) Shukri post terus di Telegram Channel (bot mesti admin)  -> bot salin ke WhatsApp Channel.
B) Shukri hantar mesej/gambar/video kepada bot (chat peribadi)    -> bot hantar ke WhatsApp Channel + Telegram Channel.
Video disokong sehingga 20 MB (had muat turun bot Telegram). Mesej bermula dengan "/" diabaikan. Dipanggil dalam larian alert (setiap 20 minit); offset disimpan dalam state.

C) Video siap edit: dihantar ke chat peribadi OLEH BOT (send_for_approval.py) dengan butang. Tiada apa disiar sehingga Shukri tekan
   Approve sekarang / pilih jadual. Butang diproses di sini (callback_query); item dijadual disimpan dalam state["relay"]["pending"].
"""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import subprocess
import os, re, tempfile, json, html
from datetime import datetime, timedelta, timezone
import requests
import whapi, fb, zernio, bgmusic

MAX_VIDEO = 20 * 1024 * 1024  # had muat turun fail oleh bot Telegram


def _retry(fn, tries=3):
    """Ulang panggilan rangkaian (Telegram kadang-kadang tamat masa dari GitHub)."""
    import time
    for i in range(tries):
        try:
            return fn()
        except requests.RequestException:
            if i == tries - 1:
                raise
            time.sleep(3 * (i + 1))


def _fetch_file(base, token, file_id):
    r = _retry(lambda: requests.get(f"{base}/getFile", params={"file_id": file_id}, timeout=(10, 60)))
    r.raise_for_status()
    fp = r.json()["result"]["file_path"]
    data = _retry(lambda: requests.get(f"https://api.telegram.org/file/bot{token}/{fp}", timeout=(10, 90)))
    data.raise_for_status()
    path = os.path.join(tempfile.mkdtemp(), os.path.basename(fp))
    open(path, "wb").write(data.content)
    return path


def _music_path(rs, path, text, akey=None):
    """Video tanpa muzik latar: campur muzik asli di bawah suara (semua platform guna fail yang sama). Sudah ada muzik / tak pasti / gagal = fail asal."""
    try:
        import zlib
        key = str(zlib.crc32((text or "").encode()))
        mm = rs.setdefault("bgm_cap", {})
        if key not in mm:
            mm[key] = bgmusic.pick_mood(text, avoid=rs.get("bgm_last"), seed=int(key))
            rs["bgm_last"] = mm[key]
            while len(mm) > 80:
                mm.pop(next(iter(mm)))
        out, msg = bgmusic.add_music(path, mm[key], int(key) % 1000, path + ".m.mp4", force=bool(akey) and akey in rs.get("bgm_force", []))
        print(f"Muzik latar: {msg}")
        return out or path
    except Exception as e:
        print("Muzik latar gagal, guna video asal:", e)
        return path


def _tg_push(base, target, text, path, video=False):
    api, field = ("sendVideo", "video") if video else ("sendPhoto", "photo")
    extra, files_extra = {}, {}
    if path and video:  # tempoh, saiz dan thumbnail supaya video tidak 0:00 / kosong di Telegram
        try:
            import send_for_approval as sfa
            extra = {**sfa._probe(path), "supports_streaming": "true"}
            th = sfa._thumb(path)
            if th:
                files_extra = {"thumbnail": th}
        except Exception as e:
            print("Metadata video gagal:", e)
    fl = lambda: {field: open(path, "rb"), **{k: open(v, "rb") for k, v in files_extra.items()}}
    if path and len(text) <= 1024:
        _retry(lambda: requests.post(f"{base}/{api}", data={"chat_id": target, "caption": text, **extra}, files=fl(), timeout=(10, 300))).raise_for_status()
        return
    if path:
        _retry(lambda: requests.post(f"{base}/{api}", data={"chat_id": target, **extra}, files=fl(), timeout=(10, 300))).raise_for_status()
    if text:
        _retry(lambda: requests.post(f"{base}/sendMessage", data={"chat_id": target, "text": text}, timeout=(10, 60))).raise_for_status()


MYT = timezone(timedelta(hours=8))


def _now():
    return datetime.now(timezone.utc)


TAGS = ("#BelumPost", "#DonePost", "#Approve", "#Tolak")


def send_status(base, chat, tag="#BelumPost"):
    """Mesej status berasingan (hashtag sahaja) dihantar SEBELUM video; video dibalas pada mesej ini. Caption video kekal bersih."""
    resp = _tg(base, "sendMessage", chat_id=chat, text=tag)
    try:
        return resp.json()["result"]["message_id"]
    except Exception:
        return None


def strip_tag(caption):
    lines = (caption or "").rstrip().split("\n")
    if lines and lines[-1].strip() in TAGS:
        lines.pop()
    return "\n".join(lines).rstrip()


DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _jam_hari(d):
    """Jam siaran ikut tarikh, setiap hari selang-seli pagi (11) / malam (23); Jumaat 8/1/2027 = pagi (Shukri 1/1)."""
    return 11 if (d.date() - datetime(2027, 1, 8).date()).days % 2 == 0 else 23


def next_sched_slot(rs, exclude=None):
    """Slot jadual seterusnya (waktu MYT): selang-seli hari dan jam (11:15 / 23:15). Jika tiada jadual akan datang
    (jurang), reset ke hari ini 11:15 (atau slot seterusnya yang belum lalu)."""
    now = _now().astimezone(MYT)
    fut = []
    for k, p in (rs or {}).get("pending", {}).items():
        if k == exclude:
            continue
        try:
            t = datetime.fromisoformat(p["due"]).astimezone(MYT)
        except Exception:
            continue
        if t > now + timedelta(minutes=1):
            fut.append(t)
    mk = lambda d, hh: d.replace(hour=hh, minute=15, second=0, microsecond=0)
    if not fut:
        for hh in (11, 23):
            if mk(now, hh) > now:
                return mk(now, hh)
        return mk(now + timedelta(days=1), 11)
    last = max(fut)
    days = {f"{t:%Y-%m-%d}" for t in fut}
    d = last + timedelta(days=1)
    while f"{d:%Y-%m-%d}" in days:
        d += timedelta(days=1)
    return mk(d, _jam_hari(d))


def sched_label(rs, exclude=None):
    t = next_sched_slot(rs, exclude)
    return f"⏰ Schedule @ {t:%d/%m} ({DAYS[t.weekday()]}) {t:%H:%M}"


CHECKPOINT = lambda: None  # ditetapkan oleh post.py: simpan state ke fail supaya larian yang tamat masa tidak hilang kemajuan


def approval_keyboard(page="main", kind="video", taken=(), rs=None, exclude=None):
    """Papan butang kelulusan, hanya 2 pilihan: Approve sekarang (ts) atau Schedule (sc) -> pilih tarikh (sd{off}) -> jam (sh{off}_{HH}) -> minit (sm{off}_{HH}_{MM}).
    Kedua-duanya menyebabkan bot hantar peringatan TikTok manual selepas siaran. (Callback lama ap/n20/m07/hr/h{HH}/rj masih diproses untuk mesej lama.)"""
    back = lambda cb: [{"text": "⬅️ Kembali", "callback_data": cb}]
    if page == "dates":  # tarikh + jam sekali: 3 hari bermula hari ini, jam 11:15 dan 23:15 (slot yang sudah lalu disembunyikan)
        now = _now().astimezone(MYT)
        rows = []
        used_days = {t[:10] for t in taken}  # satu posting tambahan sehari sahaja: hari yang sudah ada jadual disembunyikan
        for i in range(60):
            d = now + timedelta(days=i)
            if f"{d:%Y-%m-%d}" in used_days:
                continue
            row = []
            for hh, mm in ((11, 15), (23, 15)):
                if d.replace(hour=hh, minute=mm, second=0, microsecond=0) > now:
                    day = ("Today", "Esok", "Lusa")[i] if i < 3 else f"{DAYS[d.weekday()]} {d:%d/%m}"
                    row.append({"text": f"{day} @ {hh}{mm:02d}", "callback_data": f"sm{i}_{hh:02d}_{mm:02d}"})
            if row:
                rows.append(row)
            if len(rows) == 3:
                break
        rows.append(back("bk"))
        return {"inline_keyboard": rows}
    if page.startswith("hrs"):
        off = page[3:]
        rows, row = [], []
        for h in range(24):
            row.append({"text": f"{h:02d}", "callback_data": f"sh{off}_{h:02d}"})
            if len(row) == 6:
                rows.append(row)
                row = []
        rows.append(back("sc"))
        return {"inline_keyboard": rows}
    if page.startswith("min"):
        off, hh = page[3:].split("_")
        rows = [[{"text": f"{hh}:{m}", "callback_data": f"sm{off}_{hh}_{m}"} for m in ("00", "15", "30", "45")]]
        rows.append(back(f"sd{off}"))
        return {"inline_keyboard": rows}
    sch = [{"text": sched_label(rs, exclude) if rs is not None else "⏰ Schedule seterusnya", "callback_data": "sn"}]
    if kind != "video":  # gambar / ayat: tiada TikTok
        return {"inline_keyboard": [[{"text": "‼️ Post 5 (Now)", "callback_data": "ts"}], sch]}
    skip = {}
    try:  # TikTok / YouTube yang Shukri sudah post (atau jadual) sendiri: tiada peringatan "belum post" selepas siaran
        skip = (rs or {}).get("vids", {}).get(str(exclude or "")[1:], {})
    except Exception:
        pass
    return {"inline_keyboard": [[{"text": "‼️ Post 7 (Now)", "callback_data": "ts"}], sch] + _plat_rows(skip, False)}


PLATS = (("fb", "fb_skip", "fbp", "FB Personal", "⭐️"), ("tt", "tt_skip", "tkp", "TikTok", "📣"), ("yt", "yt_skip", "ytp", "YouTube", "🎬"))


def _plat_rows(rec, approved):
    """3 butang FB Personal / TikTok / YouTube. Sebelum kelulusan: neutral, tekan = tanda DonePost awal. Selepas Post/Schedule: 'Belum post' atau 'DonePost' pada butang yang sama (tiada mesej baharu)."""
    rows = []
    for k, flag, cb, name, ic in PLATS:
        if approved:
            done = rec.get(k) == "Done"
            txt = f"✅ {name}: DonePost" if done else f"⏳ {name}: Belum post"
        else:
            txt = f"✅ {name}: DonePost" if rec.get(flag) else f"{ic} {name}"
        rows.append([{"text": txt, "callback_data": cb}])
    return rows


def _vlabel(rec, label):
    """Letak nombor video pada butang jadual: '⏰ Dijadual 10/01 11:15' -> '⏰ 97 Dijadual 10/01 11:15' (nombor sama seperti dalam pin)."""
    if rec.get("type", "Video") != "Video" or not rec.get("mid"):
        return label
    no = rec.get("lmid") or rec["mid"]
    if label.startswith("✅ "):  # sudah / sedang disiar: '✅ V549 · Sudah disiar ke 5 platform'
        return f"✅ V{no} · {label[2:]}"
    return label.replace("⏰ ", f"⏰ {no} ", 1)


def _after_keyboard(rs, rec, key):
    """Papan butang pada mesej media selepas Post 5 / Schedule: status di atas + 3 butang platform manual (video sahaja)."""
    if rec.get("siri"):
        import siri
        return siri.papan(rec)
    pend = rs.get("pending", {})
    it = pend.get(key)
    if it:
        if rec.get("status") == "Schedule":
            t = datetime.fromisoformat(it["due"]).astimezone(MYT)
            rows = [[{"text": _vlabel(rec, f"⏰ Dijadual {t:%d/%m %H:%M}"), "callback_data": "noop"}], [{"text": "❌ Batal jadual", "callback_data": "cx"}, {"text": "‼️ Post sekarang", "callback_data": "pn"}]]
        else:
            rows = [[{"text": _vlabel(rec, f"✅ Post {7 if rec.get('type', 'Video') == 'Video' else 5} (Now): sedang dihantar"), "callback_data": "noop"}]]
    else:
        rows = [[{"text": _vlabel(rec, "✅ Sudah disiar ke 5 platform"), "callback_data": "noop"}]]
    if rec.get("type", "Video") == "Video" and any(rec.get(k) for k, *_ in PLATS) and not (it and rec.get("status") == "Schedule"):
        rows += _plat_rows(rec, True)  # selagi masih jadual: butang ringkas sahaja (Dijadual / Batal / Post sekarang)
    return {"inline_keyboard": rows}


def _tt_status_text(done, text=""):
    """Teks status TikTok yang boleh ditapis: ketik #TikTok_Belum atau #TikTok_Done dalam Telegram untuk senarai semua yang berkenaan."""
    first = next((l.strip() for l in (text or "").splitlines() if l.strip() and not l.strip().lower().startswith(("amboi", "shukriee"))), "")
    head = ("✅ TikTok: SUDAH POST\n#TikTok_Done" if done else "⏳ TikTok: BELUM POST\n#TikTok_Belum")
    return head + (f"\n🎬 {first[:60]}" if first else "")


def _tt_keyboard(done):
    return {"inline_keyboard": [[{"text": "↩️ Batal (belum post)", "callback_data": "ttu"}] if done else
                                [{"text": "✅ Dah post di TikTok", "callback_data": "ttd"}]]}


def _first_line(text):
    return next((l.strip() for l in (text or "").splitlines() if l.strip() and not l.strip().lower().startswith(("amboi", "shukriee"))), "")


def _yt_status_text(done, text=""):
    """Status YouTube manual: #YouTube_Belum / #YouTube_Done."""
    first = _first_line(text)
    head = ("✅ YouTube: SUDAH POST\n#YouTube_Done" if done else "⏳ YouTube: BELUM POST\n#YouTube_Belum")
    return head + (f"\n▶️ {first[:60]}" if first else "")


def _yt_keyboard(done):
    return {"inline_keyboard": [[{"text": "↩️ Batal (belum post)", "callback_data": "ytu"}] if done else
                                [{"text": "✅ Dah post di YouTube", "callback_data": "ytd"}]]}


def _sent_id(resp):
    try:
        return resp.json()["result"]["message_id"]
    except Exception:
        return None


def _send_reminders(base, ch, text, mid, rec, notify=print):
    """Tetapkan status FB Personal / TikTok / YouTube (Belum, atau Done jika sudah ditanda DonePost). Tiada mesej baharu: status dipaparkan pada butang mesej media."""
    for flag, k in (("tt_skip", "tt"), ("yt_skip", "yt"), ("fb_skip", "fb")):
        rec[k] = "Done" if rec.get(flag) else "Belum"
    rec["rem_sent"] = True


def _fb_status_text(done, text=""):
    """Status FB Personal manual: #FB_Belum / #FB_Done."""
    first = _first_line(text)
    head = ("✅ FB Personal: SUDAH POST\n#FB_Done" if done else "⏳ FB Personal: BELUM POST\n#FB_Belum")
    return head + (f"\n⭐️ {first[:60]}" if first else "")


def _fb_keyboard(done):
    return {"inline_keyboard": [[{"text": "↩️ Batal (belum post)", "callback_data": "fbu"}] if done else
                                [{"text": "✅ Dah post di FB Personal", "callback_data": "fbd"}]]}


def fb_reminder(base, owner, text, mid, notify=print):
    """Peringatan FB Personal manual: satu mesej status (#FB_Belum) + butang 'Dah post'."""
    r = _tg(base, "sendMessage", chat_id=owner, text=_fb_status_text(False, text),
        reply_to_message_id=mid, reply_markup=json.dumps(_fb_keyboard(False)))
    return _sent_id(r)


def yt_reminder(base, owner, text, mid, notify=print):
    """Peringatan YouTube Shorts manual: status (#YouTube_Belum) + butang, kemudian tajuk dan keterangan siap salin."""
    r = _tg(base, "sendMessage", chat_id=owner, text=_yt_status_text(False, text),
        reply_to_message_id=mid, reply_markup=json.dumps(_yt_keyboard(False)))
    return _sent_id(r)


def tt_reminder(base, owner, text, mid, notify=print):
    """Peringatan TikTok manual: mesej status (#TikTok_Belum) dengan butang 'Dah post', diikuti caption siap salin. Tanpa Claude."""
    sresp = _tg(base, "sendMessage", chat_id=owner, text=_tt_status_text(False, text),
        reply_to_message_id=mid, reply_markup=json.dumps(_tt_keyboard(False)))
    return _sent_id(sresp)


def _next_slot(hour, tomorrow=False):
    """Masa MYT HH:09 seterusnya (atau esok) sebagai UTC."""
    now = _now().astimezone(MYT)
    t = now.replace(hour=hour, minute=9, second=0, microsecond=0)
    if tomorrow:
        t = (now + timedelta(days=1)).replace(hour=hour, minute=9, second=0, microsecond=0)
    elif t <= now:
        t += timedelta(days=1)
    return t.astimezone(timezone.utc)


def _tg(base, method, **data):
    """Panggilan Telegram best-effort (jawapan butang boleh tamat tempoh)."""
    try:
        return requests.post(f"{base}/{method}", data=data, timeout=(10, 60))
    except requests.RequestException:
        return None


def _report(base, owner, text):
    """Hantar laporan ke chat bot, pulangkan message_id supaya boleh dipadam bila jadual dibatal / posting dipadam."""
    resp = _tg(base, "sendMessage", chat_id=owner, text=text, disable_web_page_preview="true")
    try:
        return resp.json()["result"]["message_id"]
    except Exception:
        return None


def _unreport(base, owner, rec):
    mid = rec.pop("rep", None)
    if mid:
        _tg(base, "deleteMessage", chat_id=owner, message_id=mid)


from tag import tag as _tag, bare as _bare, kapsyen_fb


def _deliver(st, rs, key, text, vid, photo, from_channel, notify, base, token, tg_channel, dom=None):
    """Hantar satu posting ke semua platform. vid/photo = objek Telegram (ada file_id) atau None. Pulangkan senarai destinasi.
    key = id unik (update_id atau id kelulusan) untuk bendera elak-hantar-dua-kali apabila diulang."""
    if vid:
        path = _music_path(rs, _fetch_file(base, token, vid["file_id"]), text, key)
    else:
        path = _fetch_file(base, token, photo[-1]["file_id"]) if photo else None
    parts = []
    if rs.get("wa_done") != key:  # elak hantar dua kali ke WhatsApp jika langkah kemudian perlu diulang
        try:  # WhatsApp (Whapi) gagal tidak boleh menyekat platform lain
            if vid:
                whapi.post_channel(_tag(text, "wa"), video_path=path)
            else:
                whapi.post_channel(_tag(text, "wa"), path)
            rs["wa_done"] = key
            CHECKPOINT()
            parts.append("WhatsApp Channel")
        except Exception as e:
            if vid and whapi.belum_sampai(e):  # video tidak sampai: bot hantar semula sendiri
                rd = rs.setdefault("redo", {}).setdefault(key, {"vid": vid, "text": text, "plats": [], "tries": 0,
                                                                "due": (_now() + timedelta(minutes=2)).isoformat()})
                if dom:
                    rd["mid"] = dom["id"][1:]
                if "wa" not in rd["plats"]:
                    rd["plats"].append("wa")
                notify("⚠️ WhatsApp Channel tersekat semasa muat naik. Bot akan cuba semula sendiri dalam 2 minit.")
            else:
                notify(f"⚠️ Gagal hantar ke WhatsApp Channel: {str(e)[:200]}\nPlatform lain diteruskan. Semak channel dahulu sebelum post manual.")
    else:
        parts.append("WhatsApp Channel")
    if not from_channel and tg_channel:
        if rs.get("tg_done") != key:
            _tg_push(base, tg_channel, _tag(text, "tl"), path, bool(vid))
            rs["tg_done"] = key
            CHECKPOINT()
        parts.append(f"Telegram Channel {tg_channel}")
    if fb.enabled():
        if rs.get("fb_done") != key:
            fb.post(_tag(text, "fbp"), video_path=path) if vid else fb.post(_tag(text, "fbp"), path)
            rs["fb_done"] = key
            CHECKPOINT()
        parts.append("Facebook Page")
    # Threads + Instagram: teks panjang diringkaskan, sentiasa tamat dengan shukriee.com.
    # Kegagalan di sini tidak mengulang langkah lain; platform yang gagal dimasukkan ke giliran cuba-semula (rs["redo"]).
    import threads, instagram
    for name, mod in (("th", threads), ("ig", instagram)):
        if not mod.enabled():
            continue
        if rs.get(f"{name}_done") == key:  # sudah dihantar oleh larian terdahulu: kira berjaya, bukan gagal
            parts.append("Threads" if name == "th" else "Instagram")
            continue
        try:
            _post_social(st, name, text, path, bool(vid))
            rs[f"{name}_done"] = key
            CHECKPOINT()
            parts.append("Threads" if name == "th" else "Instagram")
        except Exception as e:
            label = "Threads" if name == "th" else "Instagram"
            notify(f"⚠️ Gagal hantar posting manual ke {label}: {e} (akan dicuba lagi automatik)")
            if vid:
                rd = rs.setdefault("redo", {}).setdefault(key, {"vid": vid, "text": text, "plats": [], "tries": 0,
                                                                "due": (_now() + timedelta(minutes=10)).isoformat()})
                if name not in rd["plats"]:
                    rd["plats"].append(name)
    if vid and dom and rs.get("dom_done") != key:  # salinan ke halaman shukriee.com/videobio; gagal TIDAK menyekat apa-apa
        try:
            import domain
            if domain.enabled():
                n = domain.publish(path, dom["title"], text, dom["id"])
                rs["dom_done"] = rs["dom_ok"] = key
                rs["dom_n"] = n
                CHECKPOINT()
                parts.append(f"Halaman Video ({n}/{domain.MAX})")
        except Exception as e:
            rs["dom_done"] = key
            try:
                notify(f"⚠️ Tak masuk halaman Video Emas\nVideo: {str(dom.get('title') or '')[:80]}\n• Sebab: {str(e)[:150]}\n• Platform lain: sudah dihantar")
            except Exception:
                pass
    elif vid and dom and rs.get("dom_ok") == key:
        import domain
        parts.append(f"Halaman Video ({rs.get('dom_n')}/{domain.MAX})")
    return " + ".join(parts) or "(tiada platform berjaya)"


def _deliver_album(st, rs, key, text, file_ids, from_channel, notify, base, token, tg_channel):
    """Beberapa gambar (album Telegram) -> SATU hantaran dengan satu caption di semua platform."""
    paths = [_fetch_file(base, token, fid) for fid in file_ids]
    parts = []
    if rs.get("wa_done") != key:
        try:  # WhatsApp Channel: gambar pertama dengan caption, selebihnya mengikut (tiada caption)
            for i, p in enumerate(paths):
                whapi.post_channel(text if i == 0 else "", p)
            rs["wa_done"] = key
            CHECKPOINT()
            parts.append("WhatsApp Channel")
        except Exception as e:
            notify(f"⚠️ Gagal hantar album ke WhatsApp Channel: {str(e)[:200]}\nPlatform lain diteruskan. Sila post manual ke WhatsApp.")
    else:
        parts.append("WhatsApp Channel")
    if not from_channel and tg_channel and rs.get("tg_done") != key:
        try:
            media = [{"type": "photo", "media": f"attach://p{i}", **({"caption": _tag(text, "tl")[:1024]} if i == 0 else {})} for i in range(len(paths))]
            files = {f"p{i}": open(p, "rb") for i, p in enumerate(paths)}
            _retry(lambda: requests.post(f"{base}/sendMediaGroup", data={"chat_id": tg_channel, "media": json.dumps(media)}, files=files, timeout=(10, 300))).raise_for_status()
            rs["tg_done"] = key
            CHECKPOINT()
            parts.append(f"Telegram Channel {tg_channel}")
        except Exception as e:
            notify(f"⚠️ Gagal hantar album ke Telegram Channel: {str(e)[:200]}")
    elif from_channel or not tg_channel:
        pass
    if fb.enabled() and rs.get("fb_done") != key:
        try:
            fb.post_album(text, paths)
            rs["fb_done"] = key
            CHECKPOINT()
            parts.append("Facebook Page")
        except Exception as e:
            notify(f"⚠️ Gagal hantar album ke Facebook: {str(e)[:200]}")
    import threads, instagram
    for name, mod, limit in (("th", threads, 450), ("ig", instagram, 1200)):
        if not mod.enabled() or rs.get(f"{name}_done") == key:
            continue
        try:
            tt = threads.summarize(text, limit)
            (threads.post_album(st, tt, paths) if name == "th" else instagram.post_album(tt, paths))
            rs[f"{name}_done"] = key
            CHECKPOINT()
            parts.append("Threads" if name == "th" else "Instagram")
        except Exception as e:
            notify(f"⚠️ Gagal hantar album ke {'Threads' if name == 'th' else 'Instagram'}: {str(e)[:200]}")
    return " + ".join(parts) or "(tiada platform berjaya)"


def _flush_albums(st, rs, notify, base, token, tg_channel, wait=4):
    """Hantar album yang sudah tiada bahagian baharu selama {wait} saat."""
    n = 0
    for gid, a in list((rs.get("albums") or {}).items()):
        if (_now() - datetime.fromisoformat(a["last"])).total_seconds() < wait:
            continue
        try:
            dest = _deliver_album(st, rs, f"g{gid}", a["text"], a["photos"], a["from_channel"], notify, base, token, tg_channel)
            try:
                _tg_html(base, os.getenv("TELEGRAM_CHAT_ID", ""), _tpl_post(rs, "POSTING MANUAL SUDAH DISIAR", (dest + ", Telegram Channel (kau post sendiri)") if a["from_channel"] else dest, tg_channel, f"g{gid}"))
            except Exception:
                notify(f"✅ Posting manual ({len(a['photos'])} gambar, satu caption) disalin ke {dest}.")
            n += 1
        except Exception as e:
            notify(f"⚠️ Album gagal disalin: {str(e)[:200]}")
        del rs["albums"][gid]
    return n


def _post_social(st, name, text, path, is_video):
    import threads, instagram
    if name == "th":
        tt = _tag(threads.summarize(text, 450), "tr")
        threads.post_video(st, tt, path) if is_video else threads.post(st, tt, path)
    else:
        ic = threads.summarize(text, 1200)
        instagram.post_video(ic, path) if is_video else instagram.post(ic, path or instagram.fallback_image())


# ---------- Zernio: TikTok jadual 1 video sehari 1 petang (video baharu, bermula 5 Jan 2027) + YouTube Shorts jadual 1 petang sehari (bermula 7 Dis 2026) ----------
ZN_START = datetime(2027, 1, 5, 13, 0, tzinfo=MYT).date()      # TikTok auto (video baharu)
ZN_YT_START = datetime(2026, 12, 7, 13, 0, tzinfo=MYT).date()  # YouTube Shorts auto
ZN_HOUR = 13
ZN_LEAD = timedelta(days=3)  # hantar ke Zernio hanya bila tinggal 3 hari: tidak bergantung pada had jadual jauh
_ZN_ACC = {}
ZN_KEYS = {"tt": ("zn_sched", "zn_used", "tt_skip", ZN_START, "TikTok"), "yt": ("zn_sched_yt", "zn_used_yt", "yt_skip", ZN_YT_START, "YouTube")}


def _zn_slot(rs, k):
    """Slot seterusnya (13:00 waktu Malaysia), satu video sehari, melangkau tarikh yang sudah diguna."""
    _, ukey, _, start, _ = ZN_KEYS[k]
    used = set(rs.setdefault(ukey, []))
    d = start
    now = _now().astimezone(MYT)
    while d.isoformat() in used or datetime(d.year, d.month, d.day, ZN_HOUR, 0, tzinfo=MYT) < now + timedelta(minutes=20):
        d += timedelta(days=1)
    used.add(d.isoformat())
    rs[ukey] = sorted(used)
    return datetime(d.year, d.month, d.day, ZN_HOUR, 0, tzinfo=MYT).isoformat()


def _msg_media(rs, base, owner, rec):
    """Dapatkan file_id video dan caption penuh sesuatu mesej kelulusan (baca dengan forward, lalu padam salinan). Disimpan dalam rekod."""
    key = f"a{rec['mid']}"
    it = rs.get("pending", {}).get(key)
    if it and it.get("vid") and it["vid"].get("file_id"):
        return it["vid"]["file_id"], it["text"], it["vid"].get("file_size") or 0
    if rec.get("fid") and rec.get("capf") is not None:
        return rec["fid"], strip_tag(rec["capf"]), rec.get("fsize") or 0
    f = _tg(base, "forwardMessage", chat_id=owner, from_chat_id=rec["chat"], message_id=rec["mid"], disable_notification="true")
    m = f.json().get("result") if f is not None and f.status_code < 300 else None
    if not m:
        return None
    _tg(base, "deleteMessage", chat_id=owner, message_id=m["message_id"])
    vd = m.get("video") or {}
    if not vd.get("file_id"):
        return None
    rec["fid"], rec["capf"], rec["fsize"] = vd["file_id"], _bare(m.get("caption") or "")[:1024], vd.get("file_size") or 0
    return rec["fid"], strip_tag(rec["capf"]), rec["fsize"]


def _zn_unset(rs, rec, only=("tt", "yt"), restore=True):
    """Keluarkan video daripada giliran Zernio (yang belum dihantar): bebaskan tarikh, pulihkan tanda platform."""
    key = f"a{rec['mid']}"
    it = rs.get("zn", {}).get(key)
    for k in only:
        sk, ukey, flag, _, _ = ZN_KEYS[k]
        sc = rs.get(sk, {}).get(key)
        if not sc or sc.get("sent"):
            continue
        u = set(rs.get(ukey, []))
        if not sc.get("tema"):
            u.discard(datetime.fromisoformat(sc["at"]).astimezone(MYT).date().isoformat())
        rs[ukey] = sorted(u)
        del rs[sk][key]
        if it:
            it["plats"].pop(k, None)
        rec["zn_" + k] = False
        if restore and k in rec.get("zn_set", []):
            rec[flag] = False
            rec["zn_set"].remove(k)
    if it is not None and not it["plats"]:
        rs["zn"].pop(key, None)


def _zn_now(rs, rec, key):
    """Post sekarang: TikTok & YouTube yang belum dihantar ke Zernio dijadikan terus (dalam 2 minit); yang sudah di Zernio dikemas kini."""
    at = (_now().astimezone(MYT) + timedelta(minutes=2)).isoformat()
    for k in ("tt", "yt"):
        sk, ukey = ZN_KEYS[k][0], ZN_KEYS[k][1]
        sc = rs.get(sk, {}).get(key)
        if not sc:
            continue
        u = set(rs.get(ukey, []))
        if not sc.get("tema"):
            u.discard(datetime.fromisoformat(sc["at"]).astimezone(MYT).date().isoformat())
        rs[ukey] = sorted(u)
        if sc.get("sent"):
            try:
                zid = sc.get("zid") or zernio.find_post_id("youtube" if k == "yt" else "tiktok", sc["at"])
                if zid:
                    zernio.update_time(zid, at)
            except Exception:
                continue
        else:
            z = rs.get("zn", {}).get(key)
            if z and k in z["plats"]:
                z["plats"][k]["at"] = at
        sc["at"] = sc["now_at"] = at


def _refresh_after(rs, base, rec):
    chat, mid = rec.get("chat"), rec.get("mid")
    if chat and mid:
        _tg(base, "editMessageReplyMarkup", chat_id=chat, message_id=mid,
            reply_markup=json.dumps(_after_keyboard(rs, rec, f"a{mid}")))


def _zn_sync(rs, base, owner, notify):
    """Setiap video yang sudah dijadual / disiar ke 5 platform dimasukkan ke giliran Zernio: TikTok (jika bukan langkau/Done) dan YouTube.
    Maksimum 3 video baharu setiap larian."""
    if not zernio.enabled():
        return
    pend, zn, n, lines = rs.get("pending", {}), rs.setdefault("zn", {}), 0, []
    for rec in sorted(rs.get("vids", {}).values(), key=lambda v: int(v["mid"])):
        if n >= 3 or len(lines) >= 25:
            break
        if rec.get("type", "Video") != "Video" or not rec.get("chat") or not rec.get("mid"):
            continue
        key = f"a{rec['mid']}"
        if not (key in pend or rec.get("delivered")):
            continue
        todo = [k for k in ("tt", "yt") if not rec.get(ZN_KEYS[k][2]) and rec.get(k) != "Done" and not rec.get("zn_" + k)]
        if not todo:
            continue
        if key not in pend and not rec.get("fid"):  # perlu baca mesej (forward): had 3 setiap larian
            n += 1
        media = _msg_media(rs, base, owner, rec)
        if not media:
            rec["zn_try"] = rec.get("zn_try", 0) + 1
            if rec["zn_try"] >= 3:
                for k in todo:
                    rec["zn_" + k] = "failed"
                notify(f"⚠️ Zernio: video {rec['mid']} tidak dapat dibaca daripada Telegram, sila post TikTok/YouTube manual.")
            continue
        fid, text, size = media
        it = zn.setdefault(key, {"chat": rec["chat"], "mid": rec["mid"], "text": text, "file_id": fid, "title": rec.get("title") or "",
                                 "plats": {}, "tries": 0, "due": _now().isoformat()})
        parts = []
        for k in todo:
            pre = rs.setdefault("zn_pre", {}).pop(f"{k}{rec['mid']}", None)  # tarikh yang Shukri tetapkan awal dengan arahan 'jadual'
            if rec.get("auto") or pend.get(key, {}).get("auto"):
                at = (_now().astimezone(MYT) + timedelta(minutes=2)).isoformat()  # mod auto post: terus siar
            else:
                tema = bool(rec.get("tema_set") and key in pend and not pre)  # video tema: TikTok / YouTube pada slot yang sama
                at = datetime.fromisoformat(pend[key]["due"]).astimezone(MYT).isoformat() if tema else (pre or _zn_slot(rs, k))
            it["plats"][k] = {"at": at}
            rs.setdefault(ZN_KEYS[k][0], {})[key] = dict({"mid": rec["mid"], "chat": rec["chat"], "title": rec.get("title") or "", "at": at, "sent": False}, **({"fixed": True} if pre else {}), **({"tema": True} if rec.get("tema_set") and key in pend and not pre else {}))
            if rec.get("auto") or pend.get(key, {}).get("auto"):
                rs[ZN_KEYS[k][0]][key]["now_at"] = at  # siar terus: tidak dikira mengisi hari (lihat _zn_compact)
            rec["zn_" + k], rec[k], rec[ZN_KEYS[k][2]] = True, "Done", True
            rec.setdefault("zn_set", []).append(k)
            tm = datetime.fromisoformat(at).astimezone(MYT)
            auto_now = bool(rec.get("auto") or pend.get(key, {}).get("auto"))
            if auto_now:
                st_txt = f"terus siar sekarang ({tm:%H:%M})"
            else:
                snd = tm - ZN_LEAD
                st_txt = (f"{tm:%d/%m/%Y} {tm:%H:%M} · ✅ dihantar ke Zernio" if _now().astimezone(MYT) >= snd
                          else f"{tm:%d/%m/%Y} {tm:%H:%M} · ⏳ bot simpan, hantar ke Zernio {snd:%d/%m}")
            parts.append(f"{'📣' if k == 'tt' else '▶️'} {ZN_KEYS[k][4]}: {st_txt}")
        if "yt" in todo:
            _drop_yt_copy(base, rec)
        _refresh_after(rs, base, rec)
        lines.append(f"🤖 Video {rec['mid']}" + (f" ({rec['title']})" if rec.get("title") else "") + " masuk giliran TikTok / YouTube:\n" + "\n".join(parts))
    if lines:  # Shukri 24 Dis: laporan berjaya didiamkan, hanya ralat dihantar
        print(f"Zernio: {len(lines)} video masuk giliran")


def _process_zn_upd(rs, notify):
    """Tukar masa post yang sudah di Zernio (senarai rs['zn_upd'] = [{k, key, at}])."""
    left = []
    for u in rs.get("zn_upd") or []:
        sc = rs.get(ZN_KEYS[u["k"]][0], {}).get(u["key"])
        if not sc:
            continue
        try:
            zid = sc.get("zid") or zernio.find_post_id("youtube" if u["k"] == "yt" else "tiktok", u.get("old") or sc["at"])
            if not zid:
                raise RuntimeError("post tidak ditemui di Zernio")
            zernio.update_time(zid, u["at"])
            sc["zid"], sc["at"] = zid, u["at"]
            print(f"Zernio: masa {u['k']} video {sc['mid']} ditukar")
        except Exception as e:
            u["n"] = u.get("n", 0) + 1
            if u["n"] < 3:
                left.append(u)
            else:
                notify(f"⚠️ Tak dapat tukar masa di Zernio: {str(e)[:200]}")
    rs["zn_upd"] = left


def _zn_skip_nothumb(rs, key, it, rec, notify):
    """Video tiada thumbnail Shukri di bingkai pertama: langkau terus, tidak masuk Zernio (TikTok / YouTube)."""
    names = []
    for k in list(it["plats"]):
        sk, ukey, skipf, _, nm = ZN_KEYS[k]
        sc = rs.get(sk, {}).pop(key, None)
        if sc:
            u = set(rs.get(ukey, []))
            u.discard(datetime.fromisoformat(sc["at"]).astimezone(MYT).date().isoformat())
            rs[ukey] = sorted(u)
        names.append(nm)
        if rec is not None and not it.get("rc"):
            rec[k], rec[skipf], rec["zn_" + k] = "Done", True, "nothumb"
    if rec is not None:
        rec["norecycle"] = True
    rs["zn"].pop(key, None)
    notify(f"⏭ Video {it['mid']}{(' (' + it['title'] + ')') if it.get('title') else ''} dilangkau untuk {' dan '.join(names)}: tiada thumbnail kau di bingkai pertama, jadi tidak dihantar ke Zernio. Video lain dalam barisan anjak ke atas.")


def _rc_music(rs, rec, path, notify, force=False):
    """Video lama tambahan (tiada muzik): campur muzik latar asli di bawah suara sebelum hantar ke TikTok. Gagal / sudah ada muzik = guna video asal."""
    mid = str(rec.get("mid"))
    if rec.get("bgm_tanpa") or (rec.get("music") == "ada" and not rec.get("bgm_paksa")):  # keputusan yang Shukri sudah nampak semasa upload
        return path, None, "tanpa muzik (ikut keputusan semasa upload)" if not rec.get("bgm_tanpa") else "tanpa muzik (arahan Shukri)"
    try:
        moods = rs.setdefault("bgm_mood", {})
        if mid not in moods:
            moods[mid] = bgmusic.pick_mood(rec.get("title"), avoid=rs.get("bgm_last"), seed=int(mid))
            rs["bgm_last"] = moods[mid]
        out, msg = bgmusic.add_music(path, moods[mid], int(mid), path + ".m.mp4", force=bool(rec.get("bgm_paksa")), uncertain_add=True)
        print(f"Muzik video {mid}: {msg}")
        if out:
            return out, moods[mid], msg
        if not rec.get("music_note"):
            rec["music_note"] = msg
            notify(f"🎵 Video {mid}: muzik tidak ditambah ({msg}). Video asal dihantar.")
        return path, None, msg
    except Exception as e:
        print("Muzik gagal:", e)
        if not rec.get("music_note"):
            rec["music_note"] = "gagal"
            notify(f"🎵 Video {mid}: muzik gagal ditambah, video asal dihantar.")
        return path, None, "gagal"


def _process_zn(rs, base, token, notify):
    if rs.get("zn_upd") and zernio.enabled():
        _process_zn_upd(rs, notify)
    zn = rs.get("zn") or {}
    if not zn or not zernio.enabled():
        return
    if rs.get("zn_pause") and datetime.fromisoformat(rs["zn_pause"]) > _now():
        return  # selepas satu kegagalan, Zernio direhatkan 30 minit supaya tidak banjir ralat
    for key in list(zn):
        it = zn[key]
        if datetime.fromisoformat(it["due"]) > _now():
            continue
        rec = _vrec(rs, it.get("chat"), it.get("mid"))
        todo = [k for k, v in it["plats"].items() if _now() >= datetime.fromisoformat(v["at"]) - ZN_LEAD]
        if not todo:
            continue
        try:
            path = _fetch_file(base, token, it["file_id"])
            if it.get("rc"):
                if rec.get("rc_only"):
                    path = _rc_music(rs, rec, path, notify)[0]
            else:
                path = _music_path(rs, path, it.get("text"), key)
            if not _ZN_ACC:
                _ZN_ACC.update(zernio.accounts())
            fixed = any((rs.get(ZN_KEYS[k][0], {}).get(key) or {}).get("fixed") for k in todo)  # tarikh pilihan Shukri: jangan langkau
            if not fixed and zernio.has_thumbnail(path) is False:
                _zn_skip_nothumb(rs, key, it, rec, notify)
                continue
            for k in todo:
                plat = "tiktok" if k == "tt" else "youtube"
                if plat not in _ZN_ACC:
                    raise RuntimeError(f"akaun {plat} tidak ditemui di Zernio")
                at = it["plats"][k]["at"]
                t = datetime.fromisoformat(at)
                cover = zernio.cover_retry(path)  # thumbnail / kulit = bingkai pertama video
                if not cover and t - _now() > timedelta(hours=2):
                    # masih jauh dari masa siar: cuba lagi sejam kemudian (tidak dikira gagal), tiada apa-apa yang perlu Shukri buat
                    it["due"] = (_now() + timedelta(hours=1)).isoformat()
                    if not it.get("cover_warn"):
                        it["cover_warn"] = True
                        notify(f"⚠️ {ZN_KEYS[k][4]} video {it['mid']}: gambar thumbnail belum dapat diambil. Bot cuba semula setiap jam sebelum masa siar.")
                    continue
                url = zernio.upload(path)
                if k == "tt":
                    if not cover:  # kulit TikTok tidak boleh ditukar selepas siar: jangan hantar tanpa gambar
                        raise RuntimeError("gambar thumbnail tak dapat diambil daripada video")
                    resp = zernio.tiktok_schedule(_ZN_ACC[plat], url, it["text"], at, cover_url=cover)
                else:
                    title = _yt_caption(it.get("title") or "", it["text"])
                    resp = zernio.youtube_schedule(_ZN_ACC[plat], url, title, it["text"], at, cover_url=cover)
                sc = rs.get(ZN_KEYS[k][0], {}).get(key)
                if not cover:
                    notify(f"⚠️ YouTube video {it['mid']}: gambar thumbnail tak dapat diambil. Bot akan cuba tukar sendiri selepas video disiar.")
                    if sc:
                        sc["fixthumb"] = True
                if sc:
                    sc["sent"] = True
                    sc["zid"] = ((resp or {}).get("post") or {}).get("_id") or ""
                del it["plats"][k]
                CHECKPOINT()
                pass  # laporan masuk giliran sudah beritahu; laporan seterusnya selepas benar-benar disiar
            if not it["plats"]:
                del zn[key]
        except Exception as e:
            it["tries"] = it.get("tries", 0) + 1
            it["due"] = (_now() + timedelta(minutes=5)).isoformat()
            it["err"] = str(e)[:300]
            rs["zn_pause"] = (_now() + timedelta(minutes=5)).isoformat()
            if it["tries"] >= 3 and it.get("rc"):  # ulangan gagal: buang sahaja, rekod video asal tidak diusik
                for k in list(it["plats"]):
                    rs.get(ZN_KEYS[k][0], {}).pop(key, None)
                    u = set(rs.get(ZN_KEYS[k][1], []))
                    u.discard(it["plats"][k]["at"][:10])
                    rs[ZN_KEYS[k][1]] = sorted(u)
                del zn[key]
                notify(f"⚠️ Ulangan TikTok video {it['mid']} gagal selepas 3 percubaan, dibatalkan: {str(e)[:200]}")
            elif it["tries"] >= 3:
                for k in todo:
                    if k in it["plats"]:
                        _zn_unset(rs, rec, (k,), restore=False)
                        rec[k], rec[ZN_KEYS[k][2]], rec["zn_" + k] = "Belum", False, "failed"
                notify(f"⚠️ Zernio video {it['mid']} gagal selepas 3 percubaan, sila post manual (butang kembali 'Belum'): {str(e)[:250]}")
                _refresh_after(rs, base, rec)
            elif it["tries"] == 1:
                notify(f"⚠️ Zernio gagal (akan dicuba lagi dalam 5 minit): {str(e)[:250]}")
            break


def _auto_schedule(rs, base, owner, notify):
    """Video baharu (BelumPost) dalam MEDIA APPROVAL terus dijadual ke slot seterusnya (11:15 / 23:15 selang-seli).
    Shukri boleh 'Batal jadual' (video itu tidak dijadual semula) atau 'Post sekarang'. Maksimum 3 video setiap larian."""
    pend, done, n, got = rs.setdefault("pending", {}), rs.setdefault("cbdone", []), 0, []
    for rec in sorted(rs.get("vids", {}).values(), key=lambda v: int(v["mid"])):
        if n >= 5:
            break
        if rec.get("status") != "BelumPost" or rec.get("type", "Video") != "Video" or rec.get("delivered") or rec.get("noauto") \
                or not rec.get("chat") or not rec.get("mid"):
            continue
        mid, key = int(rec["mid"]), f"a{rec['mid']}"
        if key in pend or mid in done:
            continue
        n += 1
        media = _msg_media(rs, base, owner, rec)
        if not media:
            rec["auto_try"] = rec.get("auto_try", 0) + 1
            if rec["auto_try"] >= 3:
                rec["noauto"] = True
                notify(f"⚠️ Video {mid}: bot tak dapat baca video untuk jadual auto. Sila tekan Jadual sendiri.")
            continue
        fid, text, size = media
        if size > MAX_VIDEO:
            rec["noauto"] = True
            notify(f"⚠️ Video {mid} melebihi 20 MB, tidak boleh dijadual auto. Sila post manual.")
            continue
        t = next_sched_slot(rs, key)
        sid = rec.get("sid") or (mid - 1)
        pend[key] = {"vid": {"file_id": fid, "file_size": size}, "photo": None, "text": text, "due": t.astimezone(timezone.utc).isoformat(),
                     "tries": 0, "mid": mid, "tt": True, "chat": rec["chat"], "sid": sid}
        done.append(mid)
        rs["cbdone"] = done[-50:]
        rec["status"], rec["due"], rec["type"], rec["sid"] = "Schedule", pend[key]["due"], "Video", sid
        _send_reminders(base, rec["chat"], text, mid, rec)
        _tg(base, "editMessageText", chat_id=rec["chat"], message_id=sid, text="#Schedule")
        _refresh_after(rs, base, rec)
        got.append(f"{mid}: {t:%d/%m} {t:%H:%M}")
        CHECKPOINT()
    if got:
        notify("📅 Jadual auto (11:15 / 23:15):\n" + "\n".join(got) + "\nBatal jadual / Post sekarang: guna butang pada video.")


# Penapis ulangan: hanya video "evergreen" (ilmu, cara simpan emas) diulang. Video harga, berita, promosi, musim atau yang
# sebut tarikh/hari tertentu tidak diulang kerana mungkin sudah tidak sesuai. Shukri boleh menimpa dengan perintah "ulang <no>".
_RC_STALE = re.compile(
    r"(?i)\bharga[^.\n]{0,40}\brm\s?\d|\brm\s?\d[\d,.]*\s*(?:/|per|setiap|se)?\s*g(?:ram)?\b|\b\d{1,2}\s*[/-]\s*\d{1,2}(?:\s*[/-]\s*\d{2,4})?\b"
    r"|\b(?:jan|feb|mac|mar|apr|mei|jun|jul|ogos|sep|okt|nov|dis|januari|februari|april|julai|september|oktober|november|disember)\b\s*\d{0,4}"
    r"|\b20[2-3]\d\b|\bminggu ini\b|\bbulan ini\b|\btahun ini\b"
    r"|\bpromo(?:si)?\b|\bdiskaun\b|\bkempen\b|\bflash\s*sale\b|\braya\b|\bramadan\b|\btahun baru\b|\bcny\b|\bberita (?:terkini|hari ini)\b|\bterkini\b|\bbreaking\b|\bbaru sahaja\b|\bbaru[- ]baru ini\b")


def _rc_evergreen(v):
    """True jika video sesuai diulang. Perintah 'ulang <no>' (rc_force) menimpa penapis."""
    if v.get("rc_force"):
        return True
    txt = " ".join(str(v.get(k) or "") for k in ("title", "capf"))
    txt = re.sub(r"(?i)shukriee\.com", " ", txt)
    return not _RC_STALE.search(txt)


RC_ISI = [  # untuk video lama yang captionnya cuma ayat kosong: isi sebenar, berselang-seli
    "Ramai tunggu duit lebih baru nak mula, akhirnya tak mula-mula.\n\nSimpan emas boleh mula kecil, asalkan konsisten.",
    "Gaji masuk, asingkan dulu untuk diri sendiri.\n\nBaru belanja yang lain, supaya simpanan tak tinggal baki.",
    "Duit dalam tangan senang sangat keluar.\n\nTukar sikit kepada emas, biar ada benda disimpan.",
    "Tak perlu tunggu pandai semua baru bermula.\n\nFaham satu langkah, buat satu langkah.",
]


def _recycle_caption(rs, text, title=""):
    """Caption ulangan: caption penuh bermula "Amboi..." tanpa ayat "tengok lagi" (Shukri 23 Dis)."""
    n = rs.get("rc_n", 0)
    rs["rc_n"] = n + 1
    if re.match(r"Episod \d+\s*\n", (text or "").strip()):  # video siri: caption asal (Episod N + Amboi...) kekal
        return text.strip()
    t = _safe_caption((text or "").strip(), title).strip()
    if not t or "Tengok video ini sampai habis" in t:
        tajuk = (title or "").strip().capitalize()
        buka = "Amboi... " + (tajuk if tajuk else "simpanan anda dah sampai mana?")
        t = buka + "\n\n" + RC_ISI[n % len(RC_ISI)] + "\n\nshukriee.com"
    if not re.match(r"(?i)amboi", t):
        t = "Amboi... " + t
    if not t.endswith("shukriee.com"):
        t += "\n\nshukriee.com"
    return t


def _zn_make_recycle(rs, base, owner, rec, at, notify):
    media = _msg_media(rs, base, owner, rec)
    if not media:
        return False
    fid, text, size = media
    mid = rec["mid"]
    key = f"r{mid}_{at[:10]}"
    caption = _recycle_caption(rs, text, rec.get("title") or "")
    rs.setdefault("zn", {})[key] = {"chat": rec["chat"], "mid": mid, "text": caption, "file_id": fid, "title": rec.get("title") or "",
                                    "plats": {"tt": {"at": at}}, "tries": 0, "due": _now().isoformat(), "rc": True}
    rs.setdefault("zn_sched", {})[key] = {"mid": mid, "chat": rec["chat"], "title": rec.get("title") or "", "at": at, "sent": False, "rc": True}
    u = set(rs.setdefault("zn_used", []))
    u.add(at[:10])
    rs["zn_used"] = sorted(u)
    ru = rs.setdefault("rc_used", [])
    if mid not in ru:
        ru.append(mid)
    t = datetime.fromisoformat(at)
    notify(f"♻️ Ulang TikTok: video {mid} ({rec.get('title') or ''}) pada {t:%d/%m/%Y} {t:%H:%M}.\n"
           f"Video ini tak akan diulang lagi sehingga semua video lain sudah diulang.\n"
           f"Nak tukar masa: tt {mid} {t.day}/{t.month} hh:mm")
    return True


def _tema_slot(t):
    return t.minute == 15 and t.hour in (11, 23)


SKRIP_MUKA_MID = 720  # video muka lama (sebelum 2/1/2027) tidak disentuh
_SKRIP_KATA_BIASA = {"ini", "itu", "dah", "ke", "kan", "yang", "tak", "je", "la", "amboi"}


def _skrip_kata(s):
    w = re.findall(r"[a-z0-9]+", (s or "").lower())
    return {{"ni": "ini", "tu": "itu"}.get(x, x) for x in w} - _SKRIP_KATA_BIASA


def _skrip_senarai():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "skrip_mingguan.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _skrip_padan(rec, senarai):
    """Skrip tema yang dirakam dalam video muka ini: ikut nama skrip yang dihantar bersama video, jika tiada ikut tajuk video."""
    if rec.get("jenis") != "video muka" or int(rec.get("mid") or 0) < SKRIP_MUKA_MID:
        return None
    for nama in (rec.get("skrip"), rec.get("title")):
        t = _skrip_kata(nama)
        for x in senarai:
            u = _skrip_kata(x.get("tajuk"))
            sama = len(t & u)
            if sama >= 3 and sama >= 0.75 * min(len(t), len(u)):
                return x
    return None


def _muka_slot(x, held, now):
    """Hari terawal (mula esok, termasuk Sabtu Ahad) yang belum diisi video tema; skrip gaji hanya 25 hingga 7 hb.
    None = skrip sudah lapuk (tarikh "sampai" tidak sempat)."""
    d = now.replace(hour=11, minute=15, second=0, microsecond=0)
    for _ in range(120):
        d += timedelta(days=1)
        if x.get("sampai") and d.date().isoformat() > x["sampai"]:
            return None
        if d.date() in held or (x.get("gaji") and 7 < d.day < 25):
            continue
        return d.replace(hour=_jam_hari(d))
    return None


def _zn_ikut(rs, key, t):
    """Video dipindah ke depan: TikTok / YouTube ikut slot yang sama."""
    at = t.isoformat()
    for sk, ukey, _, _, _ in ZN_KEYS.values():
        sc = rs.get(sk, {}).get(key)
        if not sc:
            continue
        old = sc["at"]
        if not sc.get("tema"):
            u = set(rs.get(ukey, []))
            u.discard(datetime.fromisoformat(old).astimezone(MYT).date().isoformat())
            rs[ukey] = sorted(u)
        sc["at"], sc["tema"] = at, True
        sc.pop("fixed", None)
        z = rs.get("zn", {}).get(key)
        k = "tt" if sk == "zn_sched" else "yt"
        if z and k in z["plats"]:
            z["plats"][k]["at"] = at
        if sc.get("sent"):
            rs.setdefault("zn_upd", []).append({"k": k, "key": key, "at": at, "old": old})


def _skrip_batal(rs, base, owner, notify, key, x):
    """Skrip sudah lapuk: video tidak dijadual, Shukri diberitahu."""
    it = rs["pending"].pop(key)
    rec = rs["vids"][str(it["mid"])]
    if it.get("sid"):
        _tg(base, "editMessageText", chat_id=it["chat"], message_id=it["sid"], text="#BelumPost")
    for rid in rec.pop("rem_ids", []):
        _tg(base, "deleteMessage", chat_id=it["chat"], message_id=rid)
    _zn_unset(rs, rec)
    for k in ("due", "tt", "yt", "fb", "rem_sent"):
        rec.pop(k, None)
    rec["status"], rec["noauto"] = "BelumPost", True
    _refresh_after(rs, base, rec)
    notify(f"⚠️ Video {it['mid']} tidak dijadual: skrip \"{x['tajuk']}\" sudah lapuk. Kalau masih mahu siar, tekan Jadual pada video.")


def _naik(rs, key, t=None):
    """Naikkan video ke slot lebih awal; video di antaranya anjak satu slot. t=None: slot video biasa terawal (video tema kekal).
    t diberi (tarikh pilihan Shukri): semua video dari tarikh itu anjak, termasuk video tema. Pulang (slot, bil anjak) atau ayat ralat."""
    pend, vids, now = rs.get("pending", {}), rs.get("vids", {}), _now().astimezone(MYT)
    due = lambda k: datetime.fromisoformat(pend[k]["due"]).astimezone(MYT)
    rec = lambda k: vids.get(str(pend[k].get("mid"))) or {}
    biasa = lambda k: k != key and not rec(k).get("siri") and _tema_slot(due(k))
    lama = due(key)
    if t is None:
        calon = sorted((k for k in pend if biasa(k) and now + timedelta(minutes=20) < due(k) < lama and not rec(k).get("tema_set")), key=due)
        if not calon:
            return "sudah di slot terawal."
        t, lain = due(calon[0]), calon
    else:
        sama = [k for k in pend if biasa(k) and due(k).date() == t.date()]
        t = due(sama[0]) if sama else t.replace(hour=_jam_hari(t), minute=15, second=0, microsecond=0)
        if t <= now + timedelta(minutes=20):
            return "masa itu sudah lepas, pilih tarikh lain."
        if t >= lama:
            return f"video ini sudah dijadual {lama:%d/%m %H:%M}, tarikh itu bukan lebih awal."
        lain = sorted((k for k in pend if biasa(k) and t <= due(k) < lama), key=due) if sama else []
    slots = [t.astimezone(timezone.utc).isoformat()] + ([pend[k]["due"] for k in lain][1:] + [pend[key]["due"]] if lain else [])
    for k, d in zip([key] + lain, slots):
        pend[k]["due"] = rec(k)["due"] = d
        rec(k)["relabel"] = True
        if k == key or rec(k).get("tema_set"):
            _zn_ikut(rs, k, datetime.fromisoformat(d).astimezone(MYT))
    rec(key)["kunci"] = True  # video tema minggu depan tidak menolaknya semula
    return t, len(lain)


DEPAN_CMD = re.compile(r"(?i)^/?depan(?:\s+(\d+)(?=\s|$))?(?:\s+(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?)?\s*$")


def _depan_cmd(rs, m, base):
    """'depan 741' atau balas video dengan 'depan' = naik ke slot terawal; 'depan 741 9/1' = naik ke tarikh itu."""
    mt = DEPAN_CMD.match((m.get("text") or "").strip())
    if not mt:
        return False
    chat = m["chat"]["id"]
    reply = lambda t: _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text=t)
    mid, dd, mm, yy = mt.groups()
    pend = rs.get("pending", {})
    if not mid:
        r = (m.get("reply_to_message") or {}).get("message_id")
        mid = next((str(p.get("mid")) for p in pend.values() if r and r in (p.get("mid"), p.get("sid"))), None)
    if not mid:
        reply("⚠️ Taip nombor video, contoh: depan 741. Atau balas (reply) video itu dengan: depan")
        return True
    key, rec = f"a{mid}", rs.get("vids", {}).get(str(mid))
    if key not in pend or not rec or rec.get("status") != "Schedule":
        reply(f"⚠️ Video {mid} tiada dalam jadual (belum dijadual atau sudah disiar).")
        return True
    t = None
    if dd:
        now = _now().astimezone(MYT)
        try:
            t = datetime((int(yy) + (2000 if len(yy) == 2 else 0)) if yy else now.year, int(mm), int(dd), 11, 15, tzinfo=MYT)
            if not yy and t.date() < now.date():
                t = t.replace(year=t.year + 1)
        except ValueError:
            reply("⚠️ Tarikh tak sah. Contoh: depan 741 9/1")
            return True
    hasil = _naik(rs, key, t)
    if isinstance(hasil, str):
        reply(f"⚠️ Video {mid}: {hasil}")
        return True
    t, n = hasil
    CHECKPOINT()
    reply(f"✅ Video {mid} naik ke {t:%d/%m/%Y %H:%M}. {n} video anjak satu slot. TikTok dan YouTube video {mid} ikut masa sama.")
    return True


def _pindah_manual(rs, base, owner, notify):
    """Pindahan sekali yang diluluskan Shukri (data/pindah.json)."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "pindah.json"), encoding="utf-8") as f:
            arahan = json.load(f)
    except Exception:
        return
    pend = rs.get("pending", {})
    for a in arahan:
        key, t = f"a{a['mid']}", datetime.fromisoformat(a["due"]).astimezone(MYT)
        if a["id"] in rs.get("pindah_done", []) or key not in pend or t <= _now() or datetime.fromisoformat(pend[key]["due"]) <= t:
            continue
        hasil = _naik(rs, key)
        if isinstance(hasil, str) or hasil[0] != t:
            notify(f"⚠️ Video {a['mid']}: slot yang diminta sudah berubah, semak jadual.")
        rs.setdefault("pindah_done", []).append(a["id"])
        CHECKPOINT()


def _tema_anjak(rs, base, owner, notify):
    """Video tema minggu (job.json "tema": true) ambil slot hari bekerja (pagi / malam berselang); video lain anjak ke belakang
    ikut susunan asal (Shukri 31/12). Video muka daripada skrip tema juga ke depan, ikut jenis skrip (Shukri 2/1). Siri (20:45) dan giliran TikTok / YouTube 13:00 tidak diusik."""
    pend, vids, now = rs.get("pending", {}), rs.get("vids", {}), _now().astimezone(MYT)
    due = lambda k: datetime.fromisoformat(pend[k]["due"]).astimezone(MYT)
    rec = lambda k: vids.get(str(pend[k].get("mid"))) or {}
    new = sorted((k for k in pend if rec(k).get("tema") and not rec(k).get("tema_set")), key=lambda k: int(pend[k]["mid"]))
    senarai = _skrip_senarai()
    muka = {k: x for k in pend if not rec(k).get("tema_set") and not pend[k].get("auto") for x in [_skrip_padan(rec(k), senarai)] if x}
    for k in list(muka):
        if muka[k].get("sampai") and muka[k]["sampai"] <= now.date().isoformat():
            _skrip_batal(rs, base, owner, notify, k, muka.pop(k))
    if new or muka:
        held = {due(k) for k in pend if rec(k).get("tema_set") or rec(k).get("kunci")}
        movable = sorted((k for k in pend if not rec(k).get("tema") and not rec(k).get("tema_set") and not rec(k).get("kunci") and k not in muka
                          and not rec(k).get("siri") and _tema_slot(due(k))
                          and due(k).date() > now.date()), key=due)  # slot hari ini tidak diusik
        # satu video sehari, jam ikut tarikh (_jam_hari): video tema pada hari bekerja, video lain isi hari yang tinggal
        chosen, d = [], now.replace(hour=11, minute=15, second=0, microsecond=0)
        while len(chosen) < len(new):
            t = d.replace(hour=_jam_hari(d))
            if d.weekday() < 5 and t > now + timedelta(minutes=20) and d.date() not in {h.date() for h in held}:
                chosen.append(t)
            d += timedelta(days=1)
        depan = []
        for k in sorted(muka, key=lambda k: int(pend[k]["mid"])):
            t = _muka_slot(muka[k], {h.date() for h in held | set(chosen) | {t for _, t in depan}}, now)
            if t is None:
                _skrip_batal(rs, base, owner, notify, k, muka.pop(k))
                continue
            depan.append((k, t))
            _zn_ikut(rs, k, t)
        hari = {t.date() for t in held | set(chosen) | {t for _, t in depan}}
        free, d = [], now.replace(hour=11, minute=15, second=0, microsecond=0)
        while len(free) < len(movable):  # mula esok supaya hari ini tidak dapat dua video
            d += timedelta(days=1)
            if d.date() not in hari:
                free.append(d.replace(hour=_jam_hari(d)))
        moves = list(zip(new, chosen)) + depan + list(zip(movable, free))
        lines = []
        for k, t in moves:
            r = rec(k)
            if k not in new and k not in muka and t == due(k):
                continue
            pend[k]["due"] = t.astimezone(timezone.utc).isoformat()
            r["due"] = pend[k]["due"]
            r["relabel"] = True
            if k in new or k in muka:
                r["tema_set"] = True
                lines.append(f"{pend[k]['mid']}: {t:%d/%m %H:%M}")
        CHECKPOINT()
        print("Jadual video tema:", len(lines), "video")  # tidak dihantar ke Telegram (diminta Shukri)
    n = 0
    for k in sorted(pend, key=lambda k: pend[k]["due"]):  # kemas label butang sedikit demi sedikit (had Telegram)
        r = rec(k)
        if not r.get("relabel") or n >= 6:
            continue
        n += 1
        resp = _tg(base, "editMessageReplyMarkup", chat_id=pend[k]["chat"], message_id=pend[k]["mid"], reply_markup=json.dumps(_after_keyboard(rs, r, k)))
        if resp is not None and resp.status_code != 429:
            r["relabel"] = False


def _zn_compact(rs, notify):
    """Susunan rapat: video yang sudah disiar / dikeluarkan tidak meninggalkan hari kosong. Video di bawah anjak ke atas,
    video baharu sentiasa paling akhir (ikut nombor video). Tarikh pilihan Shukri (fixed), ulangan dan masa bukan 13:00 tidak diusik."""
    if not zernio.enabled():
        return
    now = _now().astimezone(MYT)
    msgs = []
    for k in ("tt", "yt"):
        sk, ukey, _, start, nm = ZN_KEYS[k]
        zs = rs.get(sk, {})
        for key, v in zs.items():  # tajuk video mungkin siap selepas masuk giliran: kemas kini
            tt = (rs.get("vids", {}).get(str(v.get("mid"))) or {}).get("title")
            if tt and not v.get("title"):
                v["title"] = tt
                z = rs.get("zn", {}).get(key)
                if z and not z.get("title"):
                    z["title"] = tt
        waiting = {u["key"] for u in rs.get("zn_upd") or [] if u["k"] == k}
        mov, occ = [], set()
        for key, v in zs.items():
            if v.get("tema"):  # slot 11:15 / 23:15 sendiri: tidak mengisi hari giliran 13:00
                continue
            if v.get("now_at") == v["at"]:  # siar terus: tidak menolak tarikh video lain yang beratur
                continue
            t = datetime.fromisoformat(v["at"]).astimezone(MYT)
            if v.get("rc") or v.get("fixed") or (t.hour, t.minute) != (ZN_HOUR, 0) or t < now + timedelta(minutes=30) or key in waiting:
                occ.add(t.date())
            else:
                mov.append((int(v["mid"]), key, v))
        if not mov:
            continue
        mov.sort(key=lambda x: x[0])
        d = max(start, now.date())
        moved = []
        for mid, key, v in mov:
            while d in occ or datetime(d.year, d.month, d.day, ZN_HOUR, 0, tzinfo=MYT) < now + timedelta(minutes=30):
                d += timedelta(days=1)
            new = datetime(d.year, d.month, d.day, ZN_HOUR, 0, tzinfo=MYT).isoformat()
            old = v["at"]
            if datetime.fromisoformat(old).astimezone(MYT).date() != d:
                v["at"] = new
                z = rs.get("zn", {}).get(key)
                if z and k in z["plats"]:
                    z["plats"][k]["at"] = new
                if v.get("sent"):
                    rs.setdefault("zn_upd", []).append({"k": k, "key": key, "at": new, "old": old})
                moved.append(f"{mid} → {d:%d/%m}")
            d += timedelta(days=1)
        if moved:
            keep = {x for x in rs.get(ukey, []) if x < now.date().isoformat()}
            keep |= {datetime.fromisoformat(v["at"]).astimezone(MYT).date().isoformat() for v in zs.values() if not v.get("tema")}
            rs[ukey] = sorted(keep)
            msgs.append(f"🔄 Susunan {nm} dirapatkan (tiada hari kosong, video baru paling akhir):\n" + ", ".join(moved[:10]) + (f" … +{len(moved) - 10} lagi" if len(moved) > 10 else ""))
    if msgs:  # senyap: susunan semula ialah kerja belakang tabir
        print(f"Zernio: susunan dirapatkan ({len(msgs)})")


def _zn_recycle(rs, base, owner, notify):
    """Hari TikTok (13:00, mula 5 Jan 2027) yang tiada video baharu diisi dengan video lama secara rawak (satu kitaran penuh dahulu)."""
    import random
    if not zernio.enabled() or rs.get("rc_off"):
        return
    now = _now().astimezone(MYT)
    start = ZN_KEYS["tt"][3]
    pend = rs.get("pending", {})
    vids = [v for v in rs.get("vids", {}).values() if v.get("type", "Video") == "Video" and v.get("chat") and v.get("mid")]
    for v in vids:  # video baharu masih menunggu masuk giliran: jangan rampas hari
        if (f"a{v['mid']}" in pend or v.get("delivered")) and not v.get("tt_skip") and v.get("tt") != "Done" and not v.get("zn_tt"):
            return
    used = set(rs.get("zn_used", []))
    d = max(start, now.date())
    for _ in range(5):
        at = datetime(d.year, d.month, d.day, ZN_HOUR, 0, tzinfo=MYT)
        if at - now > ZN_LEAD:
            return
        if d.isoformat() not in used and at >= now + timedelta(minutes=20):
            break
        d += timedelta(days=1)
    else:
        return
    queued = {str(x.get("mid")) for x in rs.get("zn_sched", {}).values()}
    done = set(rs.get("rc_used", []))
    pool = [v for v in vids if not v.get("norecycle") and not _rc_baru(v, vids) and _rc_evergreen(v) and str(v["mid"]) not in queued]
    fresh = [v for v in pool if v["mid"] not in done]
    if not fresh:
        rs["rc_used"], fresh = [], pool
    if not fresh:
        return
    rec = _rc_terlama(fresh, vids)
    _zn_make_recycle(rs, base, owner, rec, at.isoformat(), notify)


RC7_PLATS = (("fb", "Facebook"), ("th", "Threads"), ("ig", "Instagram"), ("yt", "YouTube"))
RC8_PLATS = RC7_PLATS + (("tt", "TikTok"),)  # ulangan malam 19:39: 5 platform


RC_MIN_HARI = 21  # video yang baru disiar tidak diulang (Shukri 23 Dis: video pagi diulang hari sama)


def _rc_tarikh(v, vids):
    """Tarikh video ini kali terakhir keluar. "" = video lama yang dimuat masuk (paling lama). Rekod tanpa tarikh: ikut jirannya sebelum itu."""
    ada = [v[k] for k in ("done_at", "due") if v.get(k)]
    if ada:
        return max(ada)
    if v.get("rc_only"):
        return ""
    dulu = [(int(o["mid"]), o["done_at"]) for o in vids if o.get("done_at") and o.get("mid") and int(o["mid"]) < int(v["mid"])]
    return max(dulu)[1] if dulu else ""


def _rc_baru(v, vids):
    """Benar jika video disiar (atau dijadualkan siar) dalam RC_MIN_HARI hari lepas, atau belum sampai masanya."""
    try:
        return _now() - datetime.fromisoformat(_rc_tarikh(v, vids)) < timedelta(days=RC_MIN_HARI)
    except (TypeError, ValueError):
        return False


def _rc_terlama(pool, vids):
    """Paling lama dulu, bukan rawak (Shukri 23 Dis)."""
    return min(pool, key=lambda v: (_rc_tarikh(v, vids), int(v["mid"])))


ISI_MIN_HARI = 30  # isi slot kosong: video sama tidak diulang dalam 30 hari (Shukri 1/1)
ISI_MULA = "2027-01-01"
_ISI_LAPUK = re.compile(r"(?i)\b(?:gaji|bonus|berita|dilaporkan|akhbar|bank negara|bnm|dividen|terbaru|sale|ditahan|dibekukan|terganggu|gangguan|siber|kecoh|atm)\b"
                        r"|\b(?:emas|harga)\s+(?:jatuh|turun|naik)\b|^\s*episod\b")  # berita, perubahan harga, gaji dan siri tidak diulang


def _isi_kunci(s):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"(?i)^\s*amboi\W*", "", s or "").lower())[:24]


def _isi_tontonan():
    """Jumlah tontonan setiap video (semua platform), dipadankan ikut tajuk daripada rekod laporan."""
    idx = {}
    try:
        with open("laporan_state.json", encoding="utf-8") as f:
            for v in json.load(f).get("tpool", {}).values():
                idx[_isi_kunci(v[3])] = idx.get(_isi_kunci(v[3]), 0) + (v[1] or 0)
    except Exception:
        pass
    return idx


def _isi_pick(rs):
    """Video lama paling ramai ditonton yang belum diulang dalam kitaran ini; bukan berita, gaji atau bermusim."""
    vids = rs.get("vids", {}).values()
    had = (_now().astimezone(MYT).date() - timedelta(days=ISI_MIN_HARI)).isoformat()
    baru = {m for m, d in rs.get("isi_hist", {}).items() if d > had}
    pool = [v for v in vids if v.get("type", "Video") == "Video" and v.get("chat") and v.get("mid") and not v.get("norecycle")
            and not _rc_baru(v, vids) and _rc_evergreen(v) and (v.get("rc_only") or v.get("rc_arch") or v.get("delivered"))
            and str(v["mid"]) not in baru and not any(_ISI_LAPUK.search(str(v.get(k) or "")) for k in ("title", "capf"))]
    used = {str(x) for x in rs.get("rc7_used", [])}
    fresh = [v for v in pool if str(v["mid"]) not in used] or pool
    if not fresh:
        return None
    tonton = _isi_tontonan()
    skor = lambda v: max([tonton.get(k, 0) for k in (_isi_kunci(v.get("title")), _isi_kunci(v.get("capf"))) if len(k) >= 12] or [0])
    return max(fresh, key=lambda v: (skor(v), -int(v["mid"])))


def _isi_slot(st, rs, base, token, owner, notify):
    """Hari tanpa video dalam giliran: slot pagi / malam (ikut _jam_hari) diisi video lama (Shukri 1/1: tanpa henti)."""
    now = _now().astimezone(MYT)
    today = now.date()
    if today.isoformat() < ISI_MULA:
        return
    cur = rs.get("isi")
    if not cur or cur.get("date") != today.isoformat():

        def slot_hari_ini(due):
            try:
                t = datetime.fromisoformat(due).astimezone(MYT)
            except (TypeError, ValueError):
                return False
            return t.date() == today and _tema_slot(t)

        if any(slot_hari_ini(p.get("due")) for p in rs.get("pending", {}).values()) or any(
                slot_hari_ini(v.get("due")) for v in rs.get("vids", {}).values()):
            return
    _process_rc7(st, rs, base, token, owner, notify, tag="isi", hour=_jam_hari(now), minute=15, gate=False,
                 plats_all=RC8_PLATS, start_default=ISI_MULA, start_fixed=ISI_MULA)


def _rc7_pick(rs):
    """Pilih video lama untuk ulangan harian (kitaran sendiri: semua diulang sekali dahulu sebelum mula semula)."""
    used = {str(x) for x in rs.get("rc7_used", [])}
    pool = [v for v in rs.get("vids", {}).values() if v.get("type", "Video") == "Video" and v.get("chat") and v.get("mid")
            and not v.get("norecycle") and not _rc_baru(v, rs.get("vids", {}).values()) and _rc_evergreen(v) and (v.get("rc_only") or v.get("rc_arch") or v.get("delivered"))]
    fresh = [v for v in pool if str(v["mid"]) not in used]
    if not fresh:
        rs["rc7_used"], fresh = [], pool
    return _rc_terlama(fresh, rs.get("vids", {}).values()) if fresh else None


def _sanitize_vids(rs, notify):
    """Baiki rekod video yang tajuk / caption mengandungi monolog AI tersasul (tajuk dibersihkan, caption dibina semula)."""
    fixed = []
    for v in rs.get("vids", {}).values():
        bad_t, bad_c = _leaky(v.get("title")), _leaky(v.get("capf")) or _leaky(v.get("cap"))
        if not (bad_t or bad_c):
            continue
        if bad_t:
            v["title"] = _clean_title(v.get("title"))[:80]
        if bad_c:
            v["capf"] = _caption_fallback(v.get("title") or "")
            if _leaky(v.get("cap")):
                v["cap"] = ""
        fixed.append(str(v.get("mid")))
    if fixed:
        notify("🧹 Caption / tajuk video " + ", ".join(fixed) + " ada ayat AI tersasul, sudah dibersihkan. Video ulang akan guna caption yang bersih.")


def _rc8_hm():
    """Jam ulangan malam hari ini: ikut ujian jam (jam_ujian.py), 19:39 jika ujian tidak aktif."""
    import jam_ujian
    return jam_ujian.slot_for(_now().astimezone(MYT).date())


def _process_rc7(st, rs, base, token, owner, notify, tag="rc7", hour=ZN_HOUR, gate=True, plats_all=None, start_default="2026-12-09", start_fixed=None, minute=0):
    """(tag rc8: ulangan malam jam 19:39 setiap hari, 5 platform termasuk TikTok, tanpa syarat hari tiada video baru.)
    Ulangan harian jam 13:00 ke Facebook Page, Threads, Instagram dan YouTube (Telegram / WhatsApp / TikTok tidak termasuk).
    Satu video sehari; setiap platform ditanda siap sendiri supaya tidak disiar dua kali jika ada yang gagal dan dicuba semula."""
    P = plats_all or RC7_PLATS
    if rs.get(tag + "_off"):
        return
    now = _now().astimezone(MYT)
    start = datetime.fromisoformat(start_fixed or rs.setdefault(tag + "_start", start_default)).date()
    slot = datetime(now.year, now.month, now.day, hour, minute, tzinfo=MYT)
    if now.date() < start or now < slot:
        return
    cur = rs.get(tag)
    if not cur or cur.get("date") != now.date().isoformat():
        if now > slot + timedelta(hours=4):
            return  # terlalu lewat: langkau hari ini
        today = now.date()
        pend_new = any(it.get("vid") and datetime.fromisoformat(it["due"]).astimezone(MYT).date() == today for it in rs.get("pending", {}).values())
        rec_new = any(v.get("type", "Video") == "Video" and not v.get("rc_only") and not v.get("rc_arch") and v.get("due")
                      and datetime.fromisoformat(v["due"]).astimezone(MYT).date() == today for v in rs.get("vids", {}).values())
        yt_new = today.isoformat() in rs.get("zn_used_yt", []) or any(
            not x.get("rc") and datetime.fromisoformat(x["at"]).astimezone(MYT).date() == today for x in rs.get("zn_sched_yt", {}).values())
        plats = [p for p, _ in P if not ((yt_new) if p == "yt" else (pend_new or rec_new))] if gate else [p for p, _ in P]  # slot 13:00: hanya hari tiada video baru; slot pagi: setiap hari
        if not plats:
            rs[tag] = {"date": today.isoformat(), "mid": None, "done": [], "plats": [], "tries": 0}
            return
        rec = _isi_pick(rs) if tag == "isi" else _rc7_pick(rs)
        if not rec:
            return
        cur = rs[tag] = {"date": today.isoformat(), "mid": rec["mid"], "done": [], "plats": plats, "tries": 0,
                           "text": _recycle_caption(rs, strip_tag(rec.get("capf") or ""), rec.get("title") or "")}
        rs.setdefault("rc7_used", []).append(rec["mid"])
        rs.setdefault("isi_hist", {})[str(rec["mid"])] = today.isoformat()  # semua ulangan direkod bertarikh
        CHECKPOINT()
    todo = [(p, n) for p, n in P if p in cur.get("plats", [p for p, _ in P]) and p not in cur["done"]]
    if not cur.get("mid") or not todo or cur.get("giveup") or (cur.get("next") and now < datetime.fromisoformat(cur["next"])):
        return
    rec = rs.get("vids", {}).get(str(cur["mid"])) or {}
    if not rec.get("fid"):
        _msg_media(rs, base, owner, rec)  # baca dari mesej kelulusan (disimpan dalam rekod)
    if not rec.get("fid"):
        cur["giveup"] = True
        notify(f"⚠️ Ulangan harian: video {cur['mid']} tidak dapat dibaca, hari ini dilangkau.")
        return
    path = _fetch_file(base, token, rec["fid"])
    if rec.get("rc_only"):
        path = _rc_music(rs, rec, path, notify)[0]
    text, errs = cur["text"], []
    import threads, instagram
    for p, nm in todo:
        try:
            if p == "fb":
                if fb.enabled():
                    fb.post(text, video_path=path)
            elif p in ("th", "ig"):
                if (threads if p == "th" else instagram).enabled():
                    _post_social(st, p, text, path, True)
            elif p == "yt" and zernio.enabled():
                if not _ZN_ACC:
                    _ZN_ACC.update(zernio.accounts())
                if "youtube" not in _ZN_ACC:
                    raise RuntimeError("akaun youtube tidak ditemui di Zernio")
                cover = zernio.cover_retry(path)
                url = zernio.upload(path)
                zernio.youtube_schedule(_ZN_ACC["youtube"], url, _yt_caption(rec.get("title") or "", text), text,
                                        (_now() + timedelta(minutes=3)).isoformat(), cover_url=cover)
            elif p == "tt" and zernio.enabled():
                if not _ZN_ACC:
                    _ZN_ACC.update(zernio.accounts())
                if "tiktok" not in _ZN_ACC:
                    raise RuntimeError("akaun tiktok tidak ditemui di Zernio")
                cover = zernio.cover_retry(path)
                if not cover:  # kulit TikTok tidak boleh ditukar selepas siar: jangan hantar tanpa gambar
                    raise RuntimeError("gambar thumbnail tak dapat diambil daripada video")
                url = zernio.upload(path)
                zernio.tiktok_schedule(_ZN_ACC["tiktok"], url, text, (_now() + timedelta(minutes=3)).isoformat(), cover_url=cover)
                ru = rs.setdefault("rc_used", [])
                if cur["mid"] not in ru:
                    ru.append(cur["mid"])  # kitaran ulangan TikTok sama: tidak diulang lagi pada slot 13:00
            cur["done"].append(p)
            CHECKPOINT()
        except Exception as e:
            errs.append(f"{nm}: {str(e)[:120]}")
    if errs:
        cur["tries"] += 1
        cur["next"] = (_now() + timedelta(minutes=10)).isoformat()
        if cur["tries"] >= 3:
            cur["giveup"] = True
            notify(f"⚠️ Ulangan harian video {cur['mid']} gagal selepas 3 percubaan (siap: {', '.join(n for p, n in P if p in cur['done']) or 'tiada'}). " + " | ".join(errs))
        elif cur["tries"] == 1:
            notify(f"⚠️ Ulangan harian video {cur['mid']}: ada yang gagal, bot cuba lagi dalam 10 minit. " + " | ".join(errs))
    else:
        _pl = [(p, n) for p, n in P if p in cur.get("plats", [])]
        _L = [f"♻️ <b>ULANGAN {hour:02d}:{minute:02d} · VIDEO {_vno(rec, rec.get('lmid') or cur['mid'])} SUDAH DISIAR</b>", "🔁 VIDEO ULANGAN" + (" (overlay)" if rec.get("jenis") == "overlay" else "")] + ([html.escape(str(rec['title']).upper())] if rec.get("title") else []) + ["━━━━━━━━━━━━━━"]
        if tag == "rc8":
            import jam_ujian
            _d = _now().astimezone(MYT).date()
            if jam_ujian.active(_d):
                _L.append(f"🧪 Ujian jam hari {(_d - jam_ujian.START).days + 1}/{jam_ujian.DAYS} · esok {jam_ujian.pretty(jam_ujian.slot_for(_d + timedelta(days=1)))}")
                _L.append("━━━━━━━━━━━━━━")
        _L += [f"{i}. ✅ {n}" for i, (p, n) in enumerate(_pl, 1)]
        _L += ["━━━━━━━━━━━━━━", f"📊 {len(_pl)} / {len(_pl)} siap"]
        try:
            _tg_html(base, os.getenv("TELEGRAM_CHAT_ID", ""), "\n".join(_L))
        except Exception:
            notify(f"♻️ Ulangan {hour:02d}:{minute:02d}: video {cur['mid']} sudah disiar ke {', '.join(n for p, n in _pl)}.")


_REP_PL = [("tg", "Telegram Channel"), ("wa", "WhatsApp Channel"), ("fb", "Facebook Page"), ("th", "Threads"), ("ig", "Instagram")]


def _rep5(rs, dest, tg_channel, key):
    """Keputusan hantaran 5 platform + Halaman Video daripada teks destinasi _deliver, disimpan supaya laporan boleh dibina semula."""
    import threads, instagram
    try:
        import domain
        dom_on = domain.enabled()
    except Exception:
        dom_on = False
    redo = (rs.get("redo", {}).get(key) or {}).get("plats", [])

    def st(present, on, short=None):
        if present:
            return "ok"
        if short and short in redo:
            return "redo"
        return "fail" if on else "off"
    mdom = re.search(r"Halaman Video \((\d+)/(\d+)\)", dest or "")
    return {"tg": st("Telegram Channel" in dest, bool(tg_channel)), "wa": st("WhatsApp Channel" in dest, True, "wa"),
            "fb": st("Facebook Page" in dest, fb.enabled()), "th": st("Threads" in dest, threads.enabled(), "th"),
            "ig": st("Instagram" in dest, instagram.enabled(), "ig"), "dom": st(bool(mdom), dom_on),
            "dom_n": f"{mdom.group(1)}/{mdom.group(2)}" if mdom else ""}


def _zn_state(rs, rec, k):
    """Keadaan TikTok (tt) / YouTube (yt) satu video: (ikon, teks)."""
    mid = rec.get("mid")
    nm = "TikTok" if k == "tt" else "YouTube"
    zr = (rs.get("zrep") or {}).get(str(mid), {}).get(k)
    if zr:
        if zr.get("st") == "ok":
            return "ok", (f'<a href="{html.escape(zr["url"])}">buka video</a>' if zr.get("url") else "sudah disiar")
        return "fail", "gagal, post manual"
    sk = ZN_KEYS[k][0]
    sc = (rs.get(sk) or {}).get(f"a{mid}")
    if not sc and (rec.get(k) == "Done" or rec.get(f"zn_{k}")):  # rekod jadual sudah dibuang selepas siar
        return "ok", "sudah disiar"
    if sc:
        try:
            t = datetime.fromisoformat(sc["at"]).astimezone(MYT)
            when = f"{t:%d/%m %H:%M}"
        except Exception:
            when = ""
        return "wait", when + (" · sedang diproses" if sc.get("sent") else "")
    return "off", "manual"


def _tpl_post(rs, head, dest, tg_channel, key):
    """Laporan templat bernombor (sama seperti laporan video) untuk posting biasa / salinan manual."""
    d = _rep5(rs, dest, tg_channel, key)
    ic = {"ok": "✅", "fail": "❌", "redo": "⏳", "off": "➖"}
    L = [f"✅ <b>{head}</b>", "━━━━━━━━━━━━━━"]
    for i, (kk, nm) in enumerate(_REP_PL, 1):
        st = d.get(kk, "off")
        L.append(f"{i}. {ic[st]} {nm}" + {"fail": " · gagal", "redo": " · cuba lagi 10 minit", "off": " · tidak digunakan"}.get(st, ""))
    on = [d.get(k) for k, _ in _REP_PL if d.get(k) != "off"]
    bad = on.count("fail")
    L += ["━━━━━━━━━━━━━━", f"📊 {on.count('ok')} / {len(on)} siap" + (f" · {bad} gagal" if bad else "")]
    return "\n".join(L)


def _tg_html(base, chat, text):
    _tg(base, "sendMessage", chat_id=chat, text=text, parse_mode="HTML", disable_web_page_preview="true")


def _vno(rec, n):
    """Nombor video yang boleh ditekan: terus lompat ke video itu dalam kumpulan Telegram."""
    link = _msg_link(rec.get("chat"), n)
    return f'<a href="{link}">{n}</a>' if link else str(n)


def _rep_text(rs, rec):
    n = rec.get("lmid") or rec.get("mid")
    d = rec.get("rep5") or {}
    ttl = html.escape((rec.get("title") or "").upper())
    rows = []
    for i, (kk, nm) in enumerate(_REP_PL, 1):
        rows.append((i, nm, d.get(kk, "off"), ""))
    for i, k in ((6, "tt"), (7, "yt")):
        ic, tx = _zn_state(rs, rec, k)
        rows.append((i, "TikTok" if k == "tt" else "YouTube", ic, tx))
    rows.append((8, "Halaman Video", d.get("dom", "off"), d.get("dom_n") or ""))
    icon = {"ok": "✅", "fail": "❌", "redo": "⏳", "wait": "⏳", "off": "➖"}
    jenis = "🔁 VIDEO ULANGAN" if rec.get("ulang") else "🎞 VIDEO OVERLAY" if rec.get("jenis") == "overlay" else "🆕 VIDEO BARU"
    L = [f"✅ <b>VIDEO {_vno(rec, n)} SUDAH DISIAR</b>", jenis] + ([ttl] if ttl else []) + ["━━━━━━━━━━━━━━"]
    for i, nm, st, tx in rows:
        extra = {"redo": "cuba lagi 10 minit", "fail": (tx or "gagal"), "off": (tx or "tidak aktif")}.get(st, tx)
        if i == 8 and st == "ok" and tx:
            L.append(f"{i}. {icon[st]} {nm} ({tx})")
            continue
        L.append(f"{i}. {icon[st]} {nm}" + (f" · {extra}" if extra else ""))
    ok = [r for r in rows if r[2] == "ok"]
    bad = [r for r in rows if r[2] == "fail"]
    L += ["━━━━━━━━━━━━━━", f"📊 {len(ok)} / 8 siap" + (f" · {len(bad)} gagal" if bad else "")]
    fbp = rec.get("fb")
    if fbp == "Belum":
        L.append(f"🙋 FB Personal: belum (taip done fb {n})")
    elif fbp == "Done":
        L.append("✅ FB Personal: siap")
    return "\n".join(L)


def _rep_push(rs, base, chat, rec):
    """Satu laporan untuk satu video: hantar kali pertama, kemudian ubah mesej yang sama bila TikTok / YouTube siap."""
    reg = rs.setdefault("rep", {})
    k = str(rec.get("mid"))
    text = _rep_text(rs, rec)
    cur = reg.get(k)
    if cur:
        r = _tg(base, "editMessageText", chat_id=cur["chat"], message_id=cur["mid"], text=text, parse_mode="HTML", disable_web_page_preview="true")
        if r is not None and (r.status_code == 200 or "not modified" in (r.text or "")):
            return True
    r = _tg(base, "sendMessage", chat_id=chat, text=text, parse_mode="HTML", disable_web_page_preview="true")
    try:
        res = r.json()["result"]  # laporan boleh dialih ke kumpulan BOT SHUKRI: simpan chat sebenar supaya boleh diubah
        reg[k] = {"chat": (res.get("chat") or {}).get("id", chat), "mid": res["message_id"]}
        return True
    except Exception:
        return False


def _zn_report(rs, notify, base=None):
    """Selepas Zernio benar-benar menyiar TikTok / YouTube: laporan di Telegram (pautan video); gagal / lambat pun dilaporkan."""
    if not zernio.enabled():
        return
    now, calls = _now(), 0
    for k in ("tt", "yt"):
        sk, nm = ZN_KEYS[k][0], ZN_KEYS[k][4]
        for key, sc in list(rs.get(sk, {}).items()):
            if not sc.get("sent") or not sc.get("zid") or sc.get("rep"):
                continue
            at = datetime.fromisoformat(sc["at"])
            if now < at + timedelta(seconds=90) or calls >= 4:
                continue
            calls += 1
            try:
                p = zernio.get_post(sc["zid"])
            except Exception as e:
                print("Semak status Zernio gagal:", e)
                continue
            pl = (p.get("platforms") or [{}])[0]
            st = (pl.get("status") or p.get("status") or "").lower()
            _rec = (rs.get("vids") or {}).get(str(sc["mid"]))
            _own = os.getenv("TELEGRAM_CHAT_ID", "")
            if st == "published":
                url = pl.get("platformPostUrl") or ""
                sc["rep"] = True
                sc["rep_at"] = now.isoformat()
                rs.setdefault("zrep", {}).setdefault(str(sc["mid"]), {})[k] = {"st": "ok", "url": url}
                if not (base and _rec and _rec.get("rep5") and _rep_push(rs, base, _own, _rec)):  # tiada laporan pusat: mesej biasa
                    notify(f"✅ {nm} video {sc['mid']} ({sc.get('title') or ''}) sudah disiar{(chr(10) + url) if url else ''}")
            elif st in ("failed", "error", "cancelled"):
                sc["rep"] = True
                err = pl.get("errorMessage") or pl.get("error") or p.get("errorMessage") or ""
                rs.setdefault("zrep", {}).setdefault(str(sc["mid"]), {})[k] = {"st": "fail"}
                if base and _rec and _rec.get("rep5"):
                    _rep_push(rs, base, _own, _rec)
                notify(f"⚠️ {nm} video {sc['mid']} GAGAL disiar oleh Zernio ({st}). {str(err)[:200]} Sila post manual.")
            elif now > at + timedelta(minutes=30):
                sc["rep"] = True
                notify(f"⚠️ {nm} video {sc['mid']} belum tersiar 30 minit selepas masanya (status: {st or 'tidak diketahui'}). Semak di zernio.com.")


def _zn_fixthumb(rs, base, notify):
    """YouTube yang dihantar tanpa thumbnail: selepas disiar, bot ambil bingkai pertama video dan tukar thumbnail sendiri (3 percubaan)."""
    if not zernio.enabled() or not base:
        return
    token = base.rsplit("/bot", 1)[-1]
    now = _now()
    for key, sc in list(rs.get("zn_sched_yt", {}).items()):
        if not sc.get("fixthumb") or not sc.get("rep") or not sc.get("zid"):
            continue
        last = sc.get("fix_at") or sc.get("rep_at")
        if last and now < datetime.fromisoformat(last) + timedelta(seconds=(60 if not sc.get("fix_at") else 120)):
            continue
        sc["fix_at"] = now.isoformat()
        try:
            rec = rs.get("vids", {}).get(str(sc["mid"])) or {}
            if not rec.get("fid"):
                raise RuntimeError("video tidak dapat dibaca")
            cover = zernio.cover_retry(_fetch_file(base, token, rec["fid"]))
            if not cover:
                raise RuntimeError("gambar thumbnail tak dapat diambil")
            zernio.set_youtube_thumbnail(sc["zid"], cover)
            sc.pop("fixthumb", None)
            notify(f"🖼 Thumbnail YouTube video {sc['mid']} ditukar sendiri oleh bot.")
        except Exception as e:
            sc["fixn"] = sc.get("fixn", 0) + 1
            if sc["fixn"] >= 3:
                sc.pop("fixthumb", None)
                notify(f"⚠️ YouTube video {sc['mid']}: bot gagal tukar thumbnail ({str(e)[:150]}). Beritahu Claude nombor video ini.")


RC_CMD = re.compile(r"^(jangan|ulang)\s+(?:(?:tt|tiktok)\s+)?(\d+)(?:\s+(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?:\s+(?:pukul\s+)?(\d{1,2})(?:[:.](\d{2}))?)?)?\s*$", re.I)


def _music_summary(c):
    """Ringkasan muzik untuk disahkan Shukri selepas 'ulang siap'."""
    a, t, g = c.get("m_ada", []), c.get("m_tiada", []), c.get("m_ragu", [])
    if not (a or t or g):
        return ""
    L = ["", "", "🎵 MUZIK LATAR (sila semak):"]
    if a:
        L.append(f"• Sudah ada muzik, TAK ditambah ({len(a)}): " + ", ".join(map(str, a)))
    if t:
        L.append(f"• Tiada muzik, akan ditambah ({len(t)}): " + ", ".join(map(str, t)))
    if g:
        L.append(f"• Tak pasti, akan ditambah ({len(g)}): " + ", ".join(map(str, g)))
    L += ["", "Bot silap? Taip:", "ulang tanpa muzik 281 (jangan tambah muzik)", "ulang paksa muzik 281 (mesti tambah muzik)", "Dengar dulu: ulang contoh 281"]
    return "\n".join(L)


def _rc_remove(rs, k):
    """Buang satu video lama tambahan (🆕) daripada senarai ulangan, termasuk jadual ulangan yang belum dihantar ke Zernio."""
    for zk in [zk for zk, zv in rs.get("zn_sched", {}).items() if str(zv.get("mid")) == str(k) and zv.get("rc") and not zv.get("sent")]:
        rs["zn_sched"].pop(zk, None)
        rs.get("zn", {}).pop(zk, None)
    rs["rc_used"] = [x for x in rs.get("rc_used", []) if str(x) != str(k)]
    rs["vids"].pop(str(k), None)


C = lambda t: f"<code>{t}</code>"
BANTUAN = "\n".join([
    "<b>📖 ARAHAN CHAT</b>",
    "<i>Tekan butang di bawah mesej ini: arahan terus tersalin. Tampal di chat, tukar nombor video, hantar.</i>",
    "",
    "━━━━━━━━━━━━━━",
    "<b>🕐 TUKAR TARIKH / MASA</b>",
    "━━━━━━━━━━━━━━",
    "Nombor = nombor video (pautan dalam senarai). Waktu Malaysia.",
    "• Semua 7 platform sekali: " + C("all 150 30/12 11:15"),
    "• 5 platform: " + C("5 150 30/12 11:15"),
    "• TikTok: " + C("tt 150 8/12 13:00"),
    "• YouTube: " + C("yt 150 8/12 13:00"),
    "Kalau video sudah di Zernio, bot ubah masa terus di sana.",
    "• Naik ke giliran terawal (yang lain anjak): " + C("depan 741"),
    "• Naik ke tarikh pilihan (yang lain anjak): " + C("depan 741 9/1"),
    "• Atau balas (reply) video itu dengan: depan",
    "",
    "━━━━━━━━━━━━━━",
    "<b>📌 EDIT SENARAI PIN</b>",
    "━━━━━━━━━━━━━━",
    "• Dah post di FB Personal: " + C("done fb 150"),
    "• Dah post TikTok / YouTube: " + C("done tt 150") + " atau " + C("done yt 150"),
    "• Kembali belum post: " + C("belum 150 tt"),
    "",
    "━━━━━━━━━━━━━━",
    "<b>🗑 BUANG VIDEO</b>",
    "━━━━━━━━━━━━━━",
    "• Buang dari semua platform (video dipadam): " + C("buang all 482"),
    "• Buang dari 5 platform sahaja: " + C("buang 5 482"),
    "• Buang dari TikTok sahaja: " + C("buang tt 482"),
    "• Buang dari YouTube sahaja: " + C("buang yt 482"),
    "• Banyak arahan sekali: satu baris satu arahan, contoh dua baris: " + C("buang all 495\nall 497 17/12 20:00"),
    "",
    "━━━━━━━━━━━━━━",
    "<b>♻️ VIDEO ULANGAN</b>",
    "━━━━━━━━━━━━━━",
    "• Tengok semua video ulangan: " + C("ulang senarai"),
    "• Mula hantar video lama tambahan: " + C("ulang mula"),
    "• Habis hantar (bot beri ringkasan muzik): " + C("ulang siap"),
    "• Buang satu dari ulangan: " + C("ulang buang 281"),
    "• Buang semua video lama tambahan: " + C("ulang buang semua"),
    "• Masukkan semula ke ulangan: " + C("ulang 281"),
    "• Ulang pada masa tertentu: " + C("ulang 281 8/12 13:00"),
    "• Keluarkan dari ulangan: " + C("jangan 281"),
    "• Betulkan tajuk video: " + C("ulang tajuk 366 TAJUK BARU"),
    "• Henti ulangan harian FB/Threads/IG/YouTube: " + C("ulang sosial henti"),
    "• Hidupkan semula: " + C("ulang sosial mula"),
    "",
    "━━━━━━━━━━━━━━",
    "<b>🎵 MUZIK (video lama 🆕)</b>",
    "━━━━━━━━━━━━━━",
    "• Dengar contoh dengan muzik: " + C("ulang contoh 281"),
    "• Tukar jenis muzik: " + C("ulang muzik 281"),
    "• Jangan letak muzik: " + C("ulang tanpa muzik 281"),
    "• Mesti letak muzik: " + C("ulang paksa muzik 281"),
    "• Hantar semula dengan butang, siar ke semua: " + C("ulang siar 281"),
    "",
    "Lupa arahan? Taip " + C("bantuan"),
])


BANTUAN_BTN = [("🕐 Tukar masa posting", "all 150 30/12 11:15"),
               ("✅ Dah post FB", "done fb 150"), ("✅ Dah post TikTok", "done tt 150"),
               ("♻️ Senarai ulangan", "ulang senarai"), ("♻️ Masuk ulangan", "ulang 281"),
               ("♻️ Buang ulangan", "ulang buang 281"), ("♻️ Betulkan tajuk", "ulang tajuk 366 TAJUK BARU"),
               ("🎵 Dengar muzik", "ulang contoh 281"), ("🎵 Tukar muzik", "ulang muzik 281"),
               ("🗑 Buang video", "buang all 482")]
_BR = [1, 2, 2, 2, 2, 1]  # bilangan butang setiap baris
def _bantuan_rows():
    out, i = [], 0
    for n in _BR:
        out.append([{"text": a, "copy_text": {"text": b}} for a, b in BANTUAN_BTN[i:i + n]])
        i += n
    return out
BANTUAN_KB = json.dumps({"inline_keyboard": _bantuan_rows()})


def _rc_cmd(rs, m, base, owner):
    """'jangan 150' = keluarkan video daripada ulangan; 'ulang 150' = masukkan semula; 'ulang 150 8/12 13:00' = ulang di TikTok pada masa itu."""
    txt = (m.get("text") or "").strip()
    if re.match(r"(?i)^#?(ulang\s+)?(bantuan|arahan|help)\s*$", txt):
        _tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"], text=BANTUAN, parse_mode="HTML", reply_markup=BANTUAN_KB)
        return True
    mr = re.match(r"(?i)^#?ulang\s+sosial\s+(henti|mula)\s*$", txt)
    if mr:
        rs["rc7_off"] = mr.group(1).lower() == "henti"
        _tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"],
            text=("⏸ Ulangan harian ke Facebook, Threads, Instagram dan YouTube dihentikan. Mula semula: ulang sosial mula" if rs["rc7_off"]
                  else "▶️ Ulangan harian jam 1 petang ke Facebook, Threads, Instagram dan YouTube dihidupkan."))
        return True
    mt_ = re.match(r"(?i)^#?ulang\s+tajuk\s+(\d+)\s+(.{2,80})$", txt)
    if mt_:
        rec = rs.get("vids", {}).get(mt_.group(1))
        ok = bool(rec and rec.get("rc_only"))
        if ok:
            rec["title"] = _clean_title(mt_.group(2).strip())[:80].upper()
            rec["capf"] = _simple_caption(rec["title"])
        _tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"],
            text=(f"✅ Tajuk video {mt_.group(1)} ditukar: {rec['title']}" if ok else "⚠️ Hanya untuk video lama tambahan (🆕). Taip: ulang senarai"))
        return True
    mc = re.match(r"(?i)^#?ulang\s+contoh\s+(\d+)\s*$", txt)
    if mc:
        chat = m["chat"]["id"]
        reply0 = lambda t: _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text=t)
        rec = rs.get("vids", {}).get(mc.group(1))
        if not rec or not rec.get("rc_only") or not rec.get("fid"):
            reply0("⚠️ Contoh muzik hanya untuk video lama tambahan (🆕). Taip: ulang senarai")
            return True
        reply0("🎵 Sedang buat contoh dengan muzik, tunggu sebentar...")
        try:
            path = _fetch_file(base, base.rsplit("/bot", 1)[-1], rec["fid"])
            out, mood, msg = _rc_music(rs, rec, path, lambda *a: None)
            if mood:
                _tg_push(base, chat, f"🎵 Contoh video {mc.group(1)} dengan muzik ({mood}).\nBegini bot hantar ke TikTok bila video ini diulang. Tak suka muzik ini: ulang muzik {mc.group(1)} (tukar mood).", out, video=True)
            else:
                reply0(f"⚠️ Muzik tidak ditambah: {msg}. Kalau video ini sebenarnya TIADA muzik, taip: ulang paksa muzik {mc.group(1)}")
        except Exception as e:
            print("Contoh muzik gagal:", e)
            reply0("⚠️ Contoh muzik gagal, cuba lagi.")
        return True
    ms = re.match(r"(?i)^#?ulang\s+siar\s+(\d+)\s*$", txt)
    if ms:
        chat = m["chat"]["id"]
        rec = rs.get("vids", {}).get(ms.group(1))
        if not rec or not rec.get("rc_only") or not rec.get("fid"):
            _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text="⚠️ Hanya untuk video lama tambahan (🆕). Taip: ulang senarai")
            return True
        nm = _video_to_approval(rs, {"chat": {"id": chat}, "message_id": m["message_id"], "video": {"file_id": rec["fid"], "file_size": rec.get("fsize") or 0},
                                "caption": rec.get("capf") or ""}, base, lambda t: _tg(base, "sendMessage", chat_id=chat, text=t))
        if nm:
            rs["bgm_force"] = (rs.get("bgm_force", []) + [f"a{nm}"])[-40:]
        _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"],
            text=f"📤 Video {ms.group(1)} dihantar semula dengan butang. Tekan Schedule atau Post sekarang untuk siar ke 5 platform + TikTok + YouTube. Muzik latar ditambah sendiri sebelum siar (jika video belum ada muzik). Video ini kekal dalam senarai ulangan.")
        return True
    mn = re.match(r"(?i)^#?ulang\s+tanpa\s+muzik\s+(\d+)\s*$", txt)
    if mn:
        rec = rs.get("vids", {}).get(mn.group(1))
        ok = bool(rec and rec.get("rc_only"))
        if ok:
            rec["bgm_tanpa"] = True
            rec.pop("bgm_paksa", None)
        _tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"],
            text=(f"✅ Video {mn.group(1)}: bot TAK akan tambah muzik. Mahu muzik semula: ulang paksa muzik {mn.group(1)}" if ok else "⚠️ Hanya untuk video lama tambahan (🆕). Taip: ulang senarai"))
        return True
    mp = re.match(r"(?i)^#?ulang\s+paksa\s+muzik\s+(\d+)\s*$", txt)
    if mp:
        rec = rs.get("vids", {}).get(mp.group(1))
        ok = bool(rec and rec.get("rc_only"))
        if ok:
            rec["bgm_paksa"] = True
            rec.pop("bgm_tanpa", None)
        _tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"],
            text=(f"✅ Video {mp.group(1)}: muzik akan ditambah walaupun bot rasa video ini sudah ada muzik. Taip: ulang contoh {mp.group(1)}" if ok else "⚠️ Hanya untuk video lama tambahan (🆕). Taip: ulang senarai"))
        return True
    mu = re.match(r"(?i)^#?ulang\s+muzik\s+(\d+)\s*$", txt)
    if mu:
        chat = m["chat"]["id"]
        rec = rs.get("vids", {}).get(mu.group(1))
        if not rec or not rec.get("rc_only"):
            _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text="⚠️ Hanya untuk video lama tambahan (🆕). Taip: ulang senarai")
            return True
        cur = rs.setdefault("bgm_mood", {}).get(mu.group(1))
        order = ["tenang", "ceria", "tegas", "mewah"]
        rs["bgm_mood"][mu.group(1)] = order[(order.index(cur) + 1) % 4] if cur in order else order[0]
        rs["bgm_last"] = rs["bgm_mood"][mu.group(1)]
        _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text=f"🎵 Video {mu.group(1)}: mood muzik ditukar kepada {rs['bgm_mood'][mu.group(1)]}. Taip: ulang contoh {mu.group(1)} untuk dengar.")
        return True
    mb = re.match(r"(?i)^#?ulang\s+(senarai|buang\s+semua|buang\s+(\d+))\s*$", txt)
    if mb:
        chat = m["chat"]["id"]
        reply0 = lambda t: _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text=t)
        pool = {k: v for k, v in rs.get("vids", {}).items() if v.get("rc_only")}
        w = mb.group(1).lower()
        if w == "senarai":
            allv = {k: v for k, v in rs.get("vids", {}).items() if v.get("type", "Video") == "Video" and v.get("chat") and v.get("mid")}
            used = {str(x) for x in rs.get("rc_used", [])}
            queued = {str(x.get("mid")) for x in rs.get("zn_sched", {}).values()}
            ok = {k: v for k, v in allv.items() if not v.get("norecycle")}
            out = {k: v for k, v in allv.items() if v.get("norecycle")}
            def row(k, v):
                st = "⏳" if k in queued else ("✔" if k in used else "○")
                mm = ""
                if v.get("rc_only"):
                    mm = " 🔇" if v.get("bgm_tanpa") or (v.get("music") == "ada" and not v.get("bgm_paksa")) else " 🎵"
                return f"{st} {k}{' 🆕' if v.get('rc_only') else ''}{mm}: {v.get('title') or '(tiada tajuk)'}"
            lines = [f"♻️ SENARAI ULANGAN TIKTOK ({len(ok)} video)", "○ belum diulang kitaran ini · ✔ sudah diulang · ⏳ dah dijadual · 🆕 video lama tambahan kau · 🎵 bot letak muzik · 🔇 tak letak muzik", ""]
            lines += [row(k, v) for k, v in ok.items()]
            if out:
                lines += ["", f"⛔ Dikeluarkan daripada ulangan ({len(out)}):"] + [f"{k}: {v.get('title') or '(tiada tajuk)'}" for k, v in out.items()]
            lines += ["", "Keluarkan: jangan 150 · Masuk semula: ulang 150 · Buang video tambahan 🆕: ulang buang 501"]
            txt2, buf = "\n".join(lines), ""
            for ln in lines:
                if len(buf) + len(ln) + 1 > 3800:
                    reply0(buf)
                    buf = ""
                buf += ln + "\n"
            if buf.strip():
                reply0(buf)
            return True
        gone = list(pool) if "semua" in w else ([mb.group(2)] if mb.group(2) in pool else [])
        if not gone:
            reply0("⚠️ Nombor itu tiada dalam senarai video lama. Taip: ulang senarai")
            return True
        for k in gone:
            _rc_remove(rs, k)
        reply0(f"✅ {len(gone)} video lama dibuang daripada senarai ulangan. Boleh hantar semula (taip: ulang mula). Video asal dalam kumpulan ini, padam sendiri jika perlu.")
        return True
    md = re.match(r"(?i)^#?ulang\s+(mula|siap)\s*$", txt)
    if md:
        chat = m["chat"]["id"]
        if md.group(1).lower() == "mula":
            rs["rc_mode"] = True
            rs["rc_cnt"] = {"ok": 0, "skip": 0, "big": 0, "dup": 0, "m_ada": [], "m_tiada": [], "m_ragu": []}
            _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text="♻️ Mod ULANGAN hidup. Hantar semua video lama di sini (tak perlu caption). Bila siap, taip: ulang siap")
        else:
            c = rs.pop("rc_cnt", {"ok": 0, "skip": 0, "big": 0, "dup": 0})
            rs["rc_mode"] = False
            _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text=f"✅ Mod ULANGAN tutup. Masuk ulangan TikTok: {c['ok']} video. Dilangkau (tiada thumbnail): {c['skip']}. Terlalu besar: {c['big']}. Sudah ada (duplicate, tidak ditambah): {c.get('dup', 0)}. Bot guna video ini bila TikTok tiada video baru."
                 + _music_summary(c))
        return True
    txt = re.sub(r"(\d/\d{1,2}(?:/\d{2,4})?\s+(?:pukul\s+)?)(\d{1,2})(\d{2})\s*$", r"\1\2:\3", txt)
    mt = RC_CMD.match(txt)
    if not mt:
        return False
    chat = m["chat"]["id"]
    cmd, mid, dd, mm, yy, hh, mi = mt.groups()
    reply = lambda t: _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text=t)
    rec = rs.get("vids", {}).get(mid)
    if not rec or rec.get("type", "Video") != "Video" or not rec.get("chat"):
        reply(f"⚠️ Video {mid} tiada dalam senarai.")
        return True
    if cmd.lower() == "jangan":
        rec["norecycle"] = True
        reply(f"✅ Video {mid} dikeluarkan daripada ulangan SEMUA platform.")
        return True
    if not dd:
        rec.pop("norecycle", None)
        rec["rc_force"] = True  # Shukri pilih sendiri: penapis evergreen tidak menolaknya
        reply(f"✅ Video {mid} dimasukkan semula dalam ulangan SEMUA platform.")
        return True
    now = _now().astimezone(MYT)
    try:
        year = (int(yy) + (2000 if len(yy) == 2 else 0)) if yy else now.year
        at = datetime(year, int(mm), int(dd), int(hh) if hh else ZN_HOUR, int(mi) if mi else 0, tzinfo=MYT)
        if not yy and at < now:
            at = at.replace(year=year + 1)
    except ValueError:
        reply("⚠️ Tarikh/masa tak sah. Contoh: ulang 150 8/12 13:00")
        return True
    if at < now + timedelta(minutes=20):
        reply("⚠️ Masa itu sudah lepas (atau kurang 20 minit lagi).")
        return True
    if not _zn_make_recycle(rs, base, owner, rec, at.isoformat(), lambda t: reply(t)):
        reply(f"⚠️ Video {mid} tak dapat dibaca daripada Telegram.")
    return True


ZN_CMD = re.compile(r"^jadual\s+(?:(tiktok|tt|youtube|yt|5|lima|semua)\s+)?(\d+)\s+(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?:\s+(?:pukul\s+)?(\d{1,2})(?:[:.](\d{2}))?)?\s*$", re.I)


def _zn_cmd(rs, m, base):
    """Taip dalam MEDIA APPROVAL: 'jadual 150 8/12 13:00' (TikTok) atau 'jadual yt 150 8/12 13:00' (YouTube) = tukar tarikh/masa video itu.
    Hanya selagi video masih disimpan bot (belum dihantar ke Zernio)."""
    txt = (m.get("text") or "").strip()
    if re.match(r"^(tiktok|tt|youtube|yt|5|lima|semua)\s+\d+\s+\d{1,2}/\d", txt, re.I):
        txt = "jadual " + txt  # boleh taip terus: tt 134 7/12 15:00
    loose = re.match(r"^(?:jadual\s+)?(?:tiktok|tt|youtube|yt|5|lima|semua)?\s*\d+\s+\d{1,2}/\d", txt, re.I) and \
        re.match(r"^(jadual|tiktok|tt|youtube|yt|5|lima|semua)\b", txt, re.I)
    txt = re.sub(r"(\d/\d{1,2}(?:/\d{2,4})?\s+(?:pukul\s+)?)(\d{1,2})(\d{2})\s*$", r"\1\2:\3", txt)  # 1230 -> 12:30
    mt = ZN_CMD.match(txt)
    if not mt:
        if loose:  # nampak seperti arahan tetapi format salah: jangan jadikan ia post teks
            chat0 = m["chat"]["id"]
            _tg(base, "sendMessage", chat_id=chat0, reply_to_message_id=m["message_id"], text="⚠️ Format tak betul. Contoh: tt 134 7/12 15:00 atau yt 134 8/12 13:00 atau 5 134 30/12 11:15 atau all 134 30/12 11:15")
            return True
        return False
    chat = m["chat"]["id"]
    pl, mid, dd, mm, yy, hh, mi = mt.groups()
    plc = (pl or "").lower()
    k = "yt" if plc in ("youtube", "yt") else "tt"
    nm = ZN_KEYS[k][4]
    now = _now().astimezone(MYT)
    reply = lambda t: _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text=t)
    try:
        year = (int(yy) + (2000 if len(yy) == 2 else 0)) if yy else now.year
        at = datetime(year, int(mm), int(dd), int(hh) if hh else ZN_HOUR, int(mi) if mi else 0, tzinfo=MYT)
        if not yy and at < now:
            at = at.replace(year=year + 1)
    except ValueError:
        reply("⚠️ Tarikh/masa tak sah. Contoh: tt 150 8/12 13:00")
        return True
    if plc in ("5", "lima", "semua"):  # tukar masa siaran 5 platform (selagi masih jadual dalam bot)
        key5 = f"a{mid}"
        rec5 = rs.get("vids", {}).get(str(mid))
        if at < now + timedelta(minutes=5):
            reply("⚠️ Masa itu sudah lepas (atau kurang 5 minit lagi). Pilih masa yang lebih jauh.")
        elif key5 in rs.get("pending", {}) and rec5 and rec5.get("status") == "Schedule":
            rs["pending"][key5]["due"] = at.astimezone(timezone.utc).isoformat() if at.tzinfo else at.isoformat()
            rec5["due"] = rs["pending"][key5]["due"]
            _refresh_after(rs, base, rec5)
            reply(f"✅ Video {mid}: 5 platform ditukar ke {at:%d/%m/%Y} {at:%H:%M}.")
        else:
            reply(f"⚠️ Video {mid} tiada dalam jadual 5 platform (mungkin sudah disiar).")
        return True
    if at < now + timedelta(minutes=20):
        reply("⚠️ Masa itu sudah lepas (atau kurang 20 minit lagi). Pilih masa yang lebih jauh.")
        return True
    iso, when = at.isoformat(), f"{at:%d/%m/%Y} {at:%H:%M}"
    sk, ukey = ZN_KEYS[k][0], ZN_KEYS[k][1]
    zs = rs.get(sk, {})
    key = next((q for q, v in zs.items() if str(v.get("mid")) == mid), None)
    if key:
        if zs[key].get("sent"):
            try:
                zid = zs[key].get("zid") or zernio.find_post_id("youtube" if k == "yt" else "tiktok", zs[key]["at"])
                if not zid:
                    raise RuntimeError("post tidak ditemui di Zernio")
                zernio.update_time(zid, iso)
                zs[key]["zid"] = zid
            except Exception as e:
                reply(f"⚠️ Tak dapat tukar di Zernio: {str(e)[:200]}. Tukar terus di zernio.com (Posts).")
                return True
        used = set(rs.get(ukey, []))
        used.discard(datetime.fromisoformat(zs[key]["at"]).astimezone(MYT).date().isoformat())
        used.add(at.date().isoformat())
        rs[ukey] = sorted(used)
        zs[key]["at"] = iso
        zs[key]["fixed"] = True  # tarikh pilihan Shukri: susunan automatik tidak mengubahnya
        z = rs.get("zn", {}).get(key)
        if z and k in z["plats"]:
            z["plats"][k]["at"] = iso
        reply(f"✅ {nm} video {mid} ditukar ke {when}.")
        return True
    v = rs.get("vids", {}).get(str(mid))
    if v and v.get("type", "Video") == "Video":
        # arahan jelas daripada Shukri: walaupun video ditanda siap/langkau sebelum ini, masukkan semula ke giliran
        v[k] = "Belum"
        v[ZN_KEYS[k][2]] = False
        v.pop("zn_" + k, None)
        rs.setdefault("zn_pre", {})[f"{k}{mid}"] = iso
        reply(f"✅ Video {mid}: {nm} akan disiar {when}.")
        return True
    reply(f"⚠️ Video {mid} tiada dalam giliran {nm} auto (mungkin sudah disiar manual).")
    return True


def _process_redo(st, rs, base, token, notify):
    """Cuba semula WhatsApp/Threads/Instagram yang gagal (sehingga 3 percubaan tambahan, jarak 10 minit)."""
    redo = rs.get("redo") or {}
    for key in list(redo):
        it = redo[key]
        if datetime.fromisoformat(it["due"]) > _now():
            continue
        path = _music_path(rs, _fetch_file(base, token, it["vid"]["file_id"]), it.get("text"), key)
        for name in list(it["plats"]):
            label = {"wa": "WhatsApp Channel", "th": "Threads"}.get(name, "Instagram")
            try:
                if name == "wa":
                    whapi.post_channel(_tag(it["text"], "wa"), video_path=path)
                else:
                    _post_social(st, name, it["text"], path, True)
                rs[f"{name}_done"] = key
                CHECKPOINT()
                it["plats"].remove(name)
                notify(f"✅ {label} berjaya selepas dicuba semula.")
                rec = (rs.get("vids") or {}).get(str(it.get("mid")))
                if rec and rec.get("rep5"):  # kemas laporan video yang sama
                    rec["rep5"][name] = "ok"
                    _rep_push(rs, base, os.getenv("TELEGRAM_CHAT_ID", ""), rec)
            except Exception as e:
                it["tries"] += 1
                it["due"] = (_now() + timedelta(minutes=2 if name == "wa" else 5)).isoformat()
                if it["tries"] >= 3 * len(it["plats"]) or (name == "wa" and not whapi.belum_sampai(e)):  # WhatsApp mungkin sudah terima: jangan hantar dua kali
                    it["plats"].remove(name)
                    notify(f"❌ {label} gagal selepas beberapa percubaan: {str(e)[:300]}. Sila post manual ke {label}.")
        if not it["plats"]:
            del redo[key]
        break  # satu item setiap larian (elak larian terlalu lama)


def _vid_obj(m):
    """Objek video daripada mesej Telegram: video biasa, atau fail (document) berjenis video."""
    v = m.get("video")
    if v:
        return v
    d = m.get("document")
    if d and str(d.get("mime_type", "")).startswith("video/"):
        return d
    return None


def _video_to_approval(rs, m, base, notify):
    """Shukri hantar video terus dalam kumpulan MEDIA APPROVAL: bot hantar semula video itu (guna file_id, tanpa muat turun)
    dengan butang Approve / Jadual / Tolak. Video lebih 20 MB tidak boleh dimuat turun bot Telegram: beri panduan (jalan Google Drive)."""
    v = _vid_obj(m)
    if not v:
        return
    chat, mid = m["chat"]["id"], m["message_id"]
    caption = (m.get("caption") or "").strip()[:1024]
    size = v.get("file_size") or 0
    if size > MAX_VIDEO:
        _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=mid, text=(
            f"⚠️ Video ini {size / 1048576:.0f} MB, melebihi had 20 MB yang boleh dimuat turun bot Telegram, jadi bot tidak boleh kecilkan atau siarkannya dari sini.\n\n"
            "Pilihan:\n"
            "1) Hantar semula sebagai VIDEO (bukan Fail) supaya Telegram kecilkan dahulu.\n"
            "2) Letak video di Google Drive: emas > video-approval (caption: fail .txt dengan nama sama). Bot akan kecilkan automatik (kira-kira 30 minit) dan hantar ke sini dengan butang."))
        return
    is_video = bool(m.get("video"))
    method, field = ("sendVideo", "video") if is_video else ("sendDocument", "document")
    data = {"chat_id": chat, field: v["file_id"], "caption": kapsyen_fb(caption), "reply_markup": json.dumps(approval_keyboard(rs=rs))}
    sid = send_status(base, chat)
    if sid:
        data["reply_to_message_id"] = sid
    if is_video:
        data["supports_streaming"] = "true"
    resp = _tg(base, method, **data)
    new_mid = None
    try:
        new_mid = resp.json()["result"]["message_id"]
        _vrec(rs, chat, new_mid)
    except Exception:
        pass
    if resp is None or resp.status_code >= 300:
        notify(f"⚠️ Gagal sediakan butang kelulusan untuk video dalam kumpulan: {(resp.text[:200] if resp is not None else 'tiada jawapan')}")
    return new_mid


def _simple_caption(title):
    """Caption ringkas untuk video lama (tiada caption) berdasarkan tajuk thumbnail: mula 'Amboi...', perenggan pendek, akhir 'shukriee.com'."""
    t = _clean_title(title)
    fallback = _caption_fallback(t)
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key or not t:
        return fallback
    try:
        import news
        import aiwatch
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=60,
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                          json={"model": news.MODEL, "max_tokens": 250, "messages": [{"role": "user", "content":
                                "Tulis caption TikTok ringkas dalam bahasa Melayu untuk video tentang menyimpan emas (Public Gold) bertajuk: " + t + "\n"
                                "Peraturan: mula dengan 'Amboi...' diikuti soalan atau teaser menarik (sedikit FOMO atau sindiran ringan); "
                                "2 atau 3 perenggan pendek dipisahkan baris kosong; jangan reka fakta, harga atau janji untung; "
                                "baris terakhir 'shukriee.com' sahaja. Balas caption sahaja."}]})
        aiwatch.check(r, "caption ulangan")
        r.raise_for_status()
        c = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text").strip()
        if not c.startswith("Amboi") or _leaky(c):
            return fallback
        if not c.rstrip().endswith("shukriee.com"):
            c = c.rstrip() + "\n\nshukriee.com"
        return c[:900]
    except Exception as e:
        print("Caption ulangan gagal:", e)
        return fallback


def _rc_wanted(rs, m):
    """Video ini untuk ulangan TikTok? Ya jika mod ulangan hidup, caption ada #ulang, atau album yang captionnya ada #ulang."""
    gid = m.get("media_group_id")
    if "#ulang" in (m.get("caption") or "").lower():
        if gid:
            rs.setdefault("rc_gids", []).append(gid)
            rs["rc_gids"] = rs["rc_gids"][-20:]
        return True
    return bool(rs.get("rc_mode") or (gid and gid in rs.get("rc_gids", [])))


def _rc_intake(rs, m, base, notify):
    """Video lama (ada thumbnail Shukri, tiada caption) dihantar untuk ULANGAN TikTok sahaja: tiada butang kelulusan, tidak disiar ke 5 platform."""
    v = _vid_obj(m)
    chat, mid = m["chat"]["id"], m["message_id"]
    c = rs.setdefault("rc_cnt", {"ok": 0, "skip": 0, "big": 0})
    c.setdefault("dup", 0)
    react = lambda e: _tg(base, "setMessageReaction", chat_id=chat, message_id=mid, reaction=json.dumps([{"type": "emoji", "emoji": e}]))
    if str(mid) in rs.get("vids", {}):
        return
    if (v.get("file_size") or 0) > MAX_VIDEO:
        c["big"] += 1
        _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=mid, text="⚠️ Video ini lebih 20 MB, bot tak boleh baca. Hantar semula sebagai VIDEO (bukan Fail) atau kecilkan dahulu.")
        return
    def dup_say(k0, why):
        c["dup"] += 1
        react("🤔")
        o = rs["vids"].get(k0) or {}
        _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=mid,
            text=f"♻️ Video ini sudah ada ({why}): nombor {k0}{(' · ' + o['title']) if o.get('title') else ''}. Tidak ditambah lagi.")
    fuid = v.get("file_unique_id")
    if fuid:
        for k0, o in rs.get("vids", {}).items():
            if o.get("fuid") == fuid:
                return dup_say(k0, "fail yang sama")
    token = base.rsplit("/bot", 1)[-1]
    path = _fetch_file(base, token, v["file_id"])
    fp = zernio.video_fp(path)
    if fp:
        for k0, o in rs.get("vids", {}).items():
            if o.get("fp") and zernio.fp_same(fp, o["fp"]):
                return dup_say(k0, "isi video sama")
    if zernio.has_thumbnail(path) is False:
        c["skip"] += 1
        react("👎")
        _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=mid, text="⏭ Dilangkau: tiada thumbnail kau di bingkai pertama video ini, jadi tidak masuk ulangan.")
        return
    title = ""
    try:
        jpg = zernio.frame0_jpg(path)
        title = _read_title(jpg) if jpg else ""
    except Exception as e:
        print("Baca tajuk ulangan gagal:", e)
    nt = re.sub(r"[^a-z0-9]", "", title.lower())
    if len(nt) >= 8:
        for k0, o in rs.get("vids", {}).items():
            if o.get("type", "Video") == "Video" and re.sub(r"[^a-z0-9]", "", (o.get("title") or "").lower()) == nt:
                return dup_say(k0, "tajuk thumbnail sama")
    cap = (m.get("caption") or "").strip()
    cap = re.sub(r"(?i)#ulang\w*", "", cap).strip()
    cap = cap if cap.startswith("Amboi") else _simple_caption(title)
    rs.setdefault("vids", {})[str(mid)] = {"chat": chat, "mid": mid, "type": "Video", "status": "Ulang", "title": title, "title_v": 4,
                                           "fid": v["file_id"], "capf": cap, "fsize": v.get("file_size") or 0, "delivered": True, "fixed": True, "rc_only": True, "fuid": fuid, "fp": fp,
                                           "tt": "Done", "yt": "Done", "fb": "Done", "tt_skip": True, "yt_skip": True, "fb_skip": True,
                                           "zn_tt": "rc", "zn_yt": "rc"}
    c["ok"] += 1
    try:
        hm = bgmusic.has_music(path)
    except Exception as e:
        print("Semak muzik gagal:", e)
        hm = None
    mk = "ada" if hm is True else ("tiada" if hm is False else "ragu")
    rs["vids"][str(mid)]["music"] = mk
    c.setdefault("m_" + mk, []).append(mid)
    react("👍")
    mt = {"ada": "🎵 Sudah ada muzik: bot TAK tambah muzik", "tiada": "🎵 Tiada muzik: bot akan letak muzik", "ragu": "🎵 Tak pasti (mungkin effect / bising): bot akan letak muzik"}[mk]
    _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=mid, text=f"✅ Masuk ulangan: nombor {mid}{(' · ' + title) if title else ''}\n{mt}")


def _ov_terus(m):
    """Mesej dalam MEDIA APPROVAL yang jelas untuk video overlay: balas mesej overlay, atau bermula 'overlay'."""
    import overlay_cmd
    rep = m.get("reply_to_message") or {}
    rtext = rep.get("text") or rep.get("caption") or ""
    return ("Kod: " in rtext and "overlay" in rtext.lower()) or bool(overlay_cmd.MULA.match((m.get("text") or "").strip()))


def _ov_mesej(rs, m, base, notify):
    """True jika diambil oleh video overlay (JANGAN jadikan posting). Balasan kepada mesej lain tidak disentuh."""
    if m.get("photo") or m.get("video") or not m.get("text"): return False
    try:
        import overlay_cmd
        if m.get("reply_to_message") and not _ov_terus(m): return False
        return overlay_cmd.mesej(rs, m, base, _tg)
    except Exception as e:
        notify(f"⚠️ Gagal proses ubah video overlay: {str(e)[:150]}")
        return True


def _media_to_approval(rs, m, base, notify):
    """Mesej Shukri dalam kumpulan MEDIA APPROVAL: video, gambar atau ayat. Bot hantar semula dengan butang kelulusan."""
    if _vid_obj(m):
        return _video_to_approval(rs, m, base, notify)
    chat = m["chat"]["id"]
    photo, text = m.get("photo"), (m.get("text") or "").strip()
    if photo:
        method, typ = "sendPhoto", "Image"
        data = {"photo": photo[-1]["file_id"], "caption": kapsyen_fb((m.get("caption") or "").strip()[:1024])}
    elif text and not text.startswith("/"):
        method, typ = "sendMessage", "Ayat"
        data = {"text": kapsyen_fb(text[:4096], 4096), "disable_web_page_preview": "true"}
    else:
        return
    data.update(chat_id=chat, reply_markup=json.dumps(approval_keyboard("main", "other", rs=rs)))
    sid = send_status(base, chat)
    if sid:
        data["reply_to_message_id"] = sid
    resp = _tg(base, method, **data)
    try:
        _vrec(rs, chat, resp.json()["result"]["message_id"])["type"] = typ
    except Exception:
        notify(f"⚠️ Gagal sediakan butang kelulusan untuk {typ} dalam kumpulan: {(resp.text[:200] if resp is not None else 'tiada jawapan')}")


_LMAP = {}


def _msg_link(chat, mid):
    """Pautan terus ke mesej di kumpulan peribadi (hanya ada untuk supergroup, id bermula -100)."""
    s = str(chat)
    mid = _LMAP.get(str(mid), mid)
    return f"https://t.me/c/{s[4:]}/{mid}" if s.startswith("-100") and mid else None


def _handle_callback(rs, cb, owner, base, notify):
    """Proses satu tekanan butang kelulusan. Tiada penyiaran di sini: hanya masukkan ke giliran 'pending' (due = sekarang atau jadual)."""
    if str(cb.get("from", {}).get("id")) != owner:
        _tg(base, "answerCallbackQuery", callback_query_id=cb["id"], text="Tidak dibenarkan.")
        return
    if cb.get("data", "").startswith("pv:"):  # pratonton carousel / mesej bergambar
        import pratonton
        return pratonton.tekan(rs, cb, base, _tg)
    if cb.get("data", "").startswith("em:"):  # peringatan semak email individu: tekan 'Dah semak'
        import emel_semak
        return emel_semak.tekan(rs, cb, base, _tg)
    if cb.get("data", "").startswith("jn|"):  # butang jenis video (muka / VO / overlay ...)
        import jenis_tanya
        return jenis_tanya.tekan(rs, cb, base, _tg)
    if cb.get("data", "").startswith("ov"):  # video overlay: batal / ubah ayat
        import overlay_cmd
        return overlay_cmd.butang(rs, cb, base, _tg)
    sr = rs.get("vids", {}).get(str((cb.get("message") or {}).get("message_id")))
    if sr and sr.get("siri") and sr.get("chat") == (cb.get("message") or {}).get("chat", {}).get("id"):  # video siri berjadual
        import siri
        return siri.tekan(rs, cb, sr, base)
    m = cb.get("message") or {}
    vid, data = _vid_obj(m), cb.get("data", "")
    photo = m.get("photo")
    kind = "video" if vid else "other"
    typ = "Video" if vid else ("Image" if photo else "Ayat")
    taken = {datetime.fromisoformat(p["due"]).astimezone(MYT).strftime("%Y-%m-%d %H:%M") for k, p in rs.get("pending", {}).items()
             if k != f"a{m.get('message_id')}"}  # slot jadual yang sudah dipilih oleh posting lain
    kb = lambda page="main": approval_keyboard(page, kind, taken, rs, f"a{m.get('message_id')}")
    chat, mid = m.get("chat", {}).get("id"), m.get("message_id")
    ans = lambda t: _tg(base, "answerCallbackQuery", callback_query_id=cb["id"], text=t)
    mark = lambda markup: _tg(base, "editMessageReplyMarkup", chat_id=chat, message_id=mid, reply_markup=json.dumps(markup))
    done = rs.setdefault("cbdone", [])
    pend = rs.setdefault("pending", {})
    key = f"a{mid}"
    sid = (m.get("reply_to_message") or {}).get("message_id")

    def retag(tag, markup):  # tukar hashtag pada mesej status berasingan, dan kemas kini butang video
        if sid:
            _tg(base, "editMessageText", chat_id=chat, message_id=sid, text=tag)
        mark(markup)
    if data == "noop":
        return ans("Sudah diproses.")
    if data == "cx":  # batal jadual (hanya jika belum disiar)
        if key in pend:
            del pend[key]
            if mid in done:
                done.remove(mid)
            retag("#BelumPost", kb())
            rec = _vrec(rs, chat, mid)
            rec["status"] = "BelumPost"
            rec.pop("due", None)
            for rid in rec.pop("rem_ids", []):  # padam peringatan yang sudah dihantar semasa jadual
                _tg(base, "deleteMessage", chat_id=chat, message_id=rid)
            _zn_unset(rs, rec)
            for k in ("tt", "yt", "fb", "rem_sent"):
                rec.pop(k, None)
            rec["noauto"] = True  # dibatalkan oleh Shukri: bot tidak jadualkan semula
            _unreport(base, owner, rec)
            return ans("Jadual dibatalkan")
        return ans("Sudah disiar, tidak boleh dibatalkan.")
    if data == "pn":  # post sekarang (5 platform) untuk video yang sudah dijadual
        if key in pend and _vrec(rs, chat, mid).get("status") == "Schedule":
            rec = _vrec(rs, chat, mid)
            pend[key]["due"] = _now().isoformat()
            rec["status"], rec["due"] = "Approve", pend[key]["due"]
            rec["auto"] = True
            _zn_now(rs, rec, key)
            retag("#DonePost", _after_keyboard(rs, rec, key))
            return ans("Dihantar sekarang ke 5 platform")
        return ans("Sudah disiar.")
    if data in ("ttd", "ttu"):  # status TikTok manual: dah post / batal
        isdone = data == "ttd"
        body = (m.get("text") or "")
        first = next((l[2:].strip() for l in body.splitlines() if l.startswith("🎬")), "")
        txt = _tt_status_text(isdone, first)
        _tg(base, "editMessageText", chat_id=chat, message_id=mid, text=txt, reply_markup=json.dumps(_tt_keyboard(isdone)))
        vm = (m.get("reply_to_message") or {}).get("message_id")
        if vm:
            rec = _vrec(rs, chat, vm)
            rec["tt"] = "Done" if isdone else "Belum"
            if f"a{vm}" not in pend:
                rec["delivered"] = True
            if isdone:
                rec["done_at"] = _now().isoformat()
        return ans("Ditanda: sudah post ✅" if isdone else "Ditanda: belum post")
    if data in ("ytd", "ytu"):  # status YouTube manual
        isdone = data == "ytd"
        body = (m.get("text") or "")
        first = next((l[2:].strip() for l in body.splitlines() if l.startswith("▶️")), "")
        txt = _yt_status_text(isdone, first)
        _tg(base, "editMessageText", chat_id=chat, message_id=mid, text=txt, reply_markup=json.dumps(_yt_keyboard(isdone)))
        vm = (m.get("reply_to_message") or {}).get("message_id")
        if vm:
            rec = _vrec(rs, chat, vm)
            rec["yt"] = "Done" if isdone else "Belum"
            if f"a{vm}" not in pend:
                rec["delivered"] = True
            if isdone:
                rec["yt_done_at"] = _now().isoformat()
        return ans("Ditanda: sudah post ✅" if isdone else "Ditanda: belum post")
    if data == "hr":
        mark(kb("dates"))
        return ans("Pilih tarikh")
    if data == "sc":
        mark(kb("dates"))
        return ans("Pilih tarikh")
    if data == "sn":  # satu butang: slot jadual seterusnya (selang-seli)
        pass
    if re.fullmatch(r"sd\d+", data):
        mark(kb("hrs" + data[2:]))
        return ans("Pilih jam (waktu Malaysia)")
    if re.fullmatch(r"sh\d+_\d\d", data):
        mark(kb("min" + data[2:]))
        return ans("Pilih minit")
    if data == "bk":
        mark(kb())
        return ans("")
    if data in ("fbd", "fbu"):  # status FB Personal manual
        isdone = data == "fbd"
        body = (m.get("text") or "")
        first = next((l[2:].strip() for l in body.splitlines() if l.startswith("⭐️")), "")
        txt = _fb_status_text(isdone, first)
        _tg(base, "editMessageText", chat_id=chat, message_id=mid, text=txt, reply_markup=json.dumps(_fb_keyboard(isdone)))
        vm = (m.get("reply_to_message") or {}).get("message_id")
        if vm:
            rec = _vrec(rs, chat, vm)
            rec["fb"] = "Done" if isdone else "Belum"
            if f"a{vm}" not in pend:
                rec["delivered"] = True
            if isdone:
                rec["fb_done_at"] = _now().isoformat()
        return ans("Ditanda: sudah post ✅" if isdone else "Ditanda: belum post")
    if data in ("tkp", "ytp", "fbp"):  # FB Personal / TikTok / YouTube: sebelum kelulusan = tanda awal; selepas Post/Schedule = tukar Belum post <-> DonePost
        rec = _vrec(rs, chat, mid)
        k, f, nm = {"tkp": ("tt", "tt_skip", "TikTok"), "ytp": ("yt", "yt_skip", "YouTube"), "fbp": ("fb", "fb_skip", "FB Personal")}[data]
        if key in pend or mid in done or rec.get(k) in ("Belum", "Done"):  # sudah diluluskan
            nd = rec.get(k) != "Done"
            rec[k], rec[f] = ("Done" if nd else "Belum"), nd
            if k == "yt" and nd:
                _drop_yt_copy(base, rec)
            rec[k + "_done_at" if k == "fb" else "done_at"] = _now().isoformat() if nd else None
            if key not in pend:
                rec["delivered"] = True
            mark(_after_keyboard(rs, rec, key))
            return ans(f"{nm}: sudah post ✅" if nd else f"{nm}: belum post")
        rec[f] = not rec.get(f)
        mark(kb())
        return ans(f"{nm}: DonePost ✅" if rec[f] else f"{nm}: tanda dibuang")
    if not (vid or photo or m.get("text")):
        return ans("Mesej ini bukan media kelulusan.")
    if key in pend or mid in done:
        return ans("Sudah diproses.")
    text = strip_tag((m.get("caption") or m.get("text") or "").strip())
    if data == "rj":
        done.append(mid)
        rs["cbdone"] = done[-50:]
        retag("#Tolak", {"inline_keyboard": [[{"text": "❌ Ditolak (tidak disiar)", "callback_data": "noop"}]]})
        return ans("Ditolak, tiada apa disiar.")
    if vid and (vid.get("file_size") or 0) > MAX_VIDEO:
        ans("Video melebihi 20 MB.")
        return notify(f"⚠️ Video {vid['file_size'] / 1048576:.0f} MB melebihi had 20 MB bot Telegram, tidak boleh disiar auto. Sila post manual.")
    tt = False
    if data == "ap":
        due, label = _now(), "✅ 5 platform sekarang (tiada TikTok)"
    elif data == "ts":
        due, label, tt = _now(), "✅ 5 platform sekarang", True
    elif data == "sn":
        t = next_sched_slot(rs, key)
        due, tt = t.astimezone(timezone.utc), True
        label = f"⏰ Dijadual {t:%d/%m %H:%M}"
    elif re.fullmatch(r"sm\d+_\d\d_\d\d", data):
        off, hh, mm = data[2:].split("_")
        t = (_now().astimezone(MYT) + timedelta(days=int(off))).replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
        if t <= _now().astimezone(MYT):
            mark(kb("dates"))
            return ans("Masa itu sudah lalu, pilih semula.")
        if t.strftime("%Y-%m-%d") in {x[:10] for x in taken}:
            mark(kb("dates"))
            return ans("Hari itu sudah ada jadual posting lain, pilih hari lain.")
        due, tt = t.astimezone(timezone.utc), True
        label = f"⏰ Dijadual {t:%d/%m %H:%M}"
    elif data == "n20" or data == "m07" or (data.startswith("h") and data[1:].isdigit()):
        if data == "n20":
            due = _next_slot(20)
        elif data == "m07":
            due = _next_slot(7, tomorrow=True)
        else:
            due = _next_slot(int(data[1:]))
        label, tt = f"⏰ Dijadual {due.astimezone(MYT):%d/%m %H:%M}", True
    else:
        return ans("Butang tidak dikenali.")
    if not vid:  # gambar / ayat: tiada peringatan TikTok
        tt = False
        label = label.replace(" + 📣 peringatan TikTok", "")
    pend[key] = {"vid": vid, "photo": photo, "text": text, "due": due.isoformat(), "tries": 0, "mid": mid, "tt": tt, "chat": chat, "sid": sid}
    done.append(mid)
    rs["cbdone"] = done[-50:]
    sched = data not in ("ap", "ts")
    rec = _vrec(rs, chat, mid)
    rec["status"], rec["due"], rec["type"] = ("Schedule" if sched else "Approve"), due.isoformat(), typ
    if not sched:
        rec["auto"] = True  # terus siar: TikTok & YouTube pun terus
    if sid:
        rec["sid"] = sid
    if tt and not rec.get("rem_sent"):  # status FB Personal / TikTok / YouTube terus pada butang (tiada mesej baharu)
        _send_reminders(base, chat, text, mid, rec)
    CHECKPOINT()
    rows = [[{"text": _vlabel(rec, label), "callback_data": "noop"}]] + ([[{"text": "❌ Batal jadual", "callback_data": "cx"}, {"text": "‼️ Post sekarang", "callback_data": "pn"}]] if sched else [])
    if tt and not sched:
        rows += _plat_rows(rec, True)
    retag("#Schedule" if sched else "#DonePost", {"inline_keyboard": rows})
    ans(label)
    _unreport(base, owner, rec)
    if sched:
        link = _msg_link(chat, mid)
        rec["rep"] = _report(base, owner, f"#Schedule {typ} {label}.\n\n{typ} akan post ke 5 platform pada waktu jadual.\n" + ("Peringatan TikTok akan dihantar selepas itu.\n" if tt else "") + "\n"
                             + (f"{typ} : {link}" if link else f"{typ} : dalam kumpulan MEDIA APPROVAL (tapis #Schedule)"))
    else:
        rec["rep"] = _report(base, owner, f"{label}. {typ} akan disiar ke 5 platform sebentar lagi."
                             + (" Peringatan TikTok akan dihantar selepas itu." if tt else ""))


def _nombor(it):
    """Nombor video/posting yang boleh ditekan (HTML), terus ke mesej dalam kumpulan."""
    mid = it.get("mid")
    link = _msg_link(it.get("chat"), mid) if mid else None
    label = f"{'V' if it.get('vid') else ''}{mid or ''}"
    return ("Video " if it.get("vid") else "Posting ") + (f'<a href="{link}">{label}</a>' if link else label)


def _ralat_siar(it, e, tindakan):
    """Alert ralat ringkas: nombor video/posting yang boleh ditekan."""
    s = str(e)
    plat = "Facebook" if s.startswith("Facebook") else "platform"
    sebab = "format video tidak diterima" if "1363024" in s else s[:150]
    return f"⚠️ {_nombor(it)} gagal disiar ke {plat}\nSebab: {html.escape(sebab)}\n{tindakan}"


def _siar_pulih(it, dest):
    """Laporan selepas posting yang pernah gagal akhirnya berjaya."""
    return f"✅ {_nombor(it)} berjaya selepas dicuba semula\nDah disiar: {html.escape(dest)}\nMasalah selesai. Anda tak perlu buat apa-apa."


def _ke_bot(base, rs, teks):
    """Hantar laporan berformat ke BOT SHUKRI (chat bot jika kumpulan tiada / gagal)."""
    for chat in (rs.get("bot_group"), os.getenv("TELEGRAM_CHAT_ID", "")):
        if chat:
            r = _tg(base, "sendMessage", chat_id=chat, text=teks, parse_mode="HTML", disable_web_page_preview=True)
            if r is not None and r.status_code < 300:
                return


def _process_pending(st, rs, base, token, tg_channel, notify):
    n = 0
    pend = rs.setdefault("pending", {})
    for key in sorted(pend, key=lambda k: pend[k]["due"]):
        it = pend[key]
        if datetime.fromisoformat(it["due"]) > _now():
            continue
        try:
            _r0 = _vrec(rs, it.get("chat"), it.get("mid")) if it.get("vid") else {}
            _dom = ({"id": f"v{it.get('mid')}", "title": (_r0.get("title") or (it["text"].split("\n")[0][:60]))} if it.get("vid") and it.get("mid") else None)
            dest = _deliver(st, rs, key, it["text"], it.get("vid"), it.get("photo"), False, notify, base, token, tg_channel, dom=_dom)
            del pend[key]
            n += 1
            if it.get("tries"):
                _ke_bot(base, rs, _siar_pulih(it, dest))
            rec = _vrec(rs, it.get("chat"), it.get("mid"))
            if it.get("vid") and it.get("mid"):  # video: satu laporan kemas (nombor 1-8), ditambah bila TikTok / YouTube siap
                try:
                    rec["ulang"] = bool(rec.get("delivered"))  # sudah pernah disiar sebelum ini
                    if it.get("jenis"):
                        rec["jenis"] = it["jenis"]
                    rec["rep5"] = _rep5(rs, dest, tg_channel, key)
                    rec["delivered"] = True
                    ok_rep = _rep_push(rs, base, os.getenv("TELEGRAM_CHAT_ID", ""), rec)
                    CHECKPOINT()  # simpan segera: larian yang terputus tidak mengulang laporan
                except Exception as e:
                    print("Laporan video gagal:", e)
                    ok_rep = False
                if not ok_rep:
                    notify(f"✅ Video lulus disiar ke {dest}.")
            else:
                try:
                    _tg_html(base, os.getenv("TELEGRAM_CHAT_ID", ""), _tpl_post(rs, "POSTING SUDAH DISIAR", dest, tg_channel, key))
                except Exception:
                    notify(f"✅ Posting lulus disiar ke {dest}.")
            rec["delivered"] = True
            if it.get("auto"):
                rec["auto"] = True
            rec["done_at"] = _now().isoformat()
            if it.get("sid"):
                rec["sid"] = it["sid"]
            if it.get("tt") and not rec.get("rem_sent"):  # status platform dulu supaya butang FB / TikTok / YouTube kekal selepas disiar
                _send_reminders(base, it.get("chat") or os.getenv("TELEGRAM_CHAT_ID", ""), it["text"], it.get("mid"), rec, notify)
            _mark_done(base, rec)
        except Exception as e:
            it["tries"] = it.get("tries", 0) + 1
            if it["tries"] >= 5:
                del pend[key]
                _ke_bot(base, rs, _ralat_siar(it, e, "Sudah cuba 5 kali dan gagal. Sila beritahu Claude."))
            elif it["tries"] == 1:
                _ke_bot(base, rs, _ralat_siar(it, e, "Bot akan cuba lagi sendiri. Anda tak perlu buat apa-apa."))
            break
    return n


def _vrec(rs, chat, mid):
    """Rekod status satu video dalam kumpulan MEDIA APPROVAL (untuk laporan pusat)."""
    return rs.setdefault("vids", {}).setdefault(str(mid), {"chat": chat, "mid": mid, "status": "BelumPost", "type": "Video"})


def _dash_text(rs, ntesti=0):
    now = _now()
    vids = rs.setdefault("vids", {})
    for key, it in rs.get("pending", {}).items():  # pastikan item dalam giliran ada rekod
        rec = _vrec(rs, it.get("chat"), it.get("mid"))
        if not it.get("vid") and rec.get("type") == "Video":
            rec["type"] = "Image" if it.get("photo") else "Ayat"
        if rec["status"] == "BelumPost" or "due" not in rec:
            rec["status"] = "Schedule" if datetime.fromisoformat(it["due"]) > now + timedelta(minutes=2) else "Approve"
            rec["due"] = it["due"]
    old = lambda v, h: v.get("done_at") and now - datetime.fromisoformat(v["done_at"]) > timedelta(hours=h)
    def alldone(v):
        return v.get("tt") != "Belum" and v.get("yt") != "Belum" and v.get("fb") != "Belum" and (v.get("tt") == "Done" or v.get("yt") == "Done")
    for k in [k for k, v in vids.items() if (alldone(v) and old(v, 48))
              or (v.get("type", "Video") == "Video" and v.get("delivered") and not v.get("tt") and not v.get("yt") and not v.get("fb"))
              or (v.get("type", "Video") != "Video" and v.get("delivered") and old(v, 48))]:
        v = vids[k]
        if v.get("type", "Video") == "Video" and v.get("chat") and v.get("mid") and not v.get("norecycle") and not v.get("rc_arch") and not v.get("rc_only"):
            # video yang sudah selesai siar tidak dibuang terus: simpan ringkas supaya kekal dalam senarai ulangan TikTok
            vids[k] = {"chat": v["chat"], "mid": v["mid"], "type": "Video", "status": "Ulang", "title": v.get("title") or "", "title_v": 4,
                       "fid": v.get("fid"), "capf": v.get("capf"), "fsize": v.get("fsize") or 0, "delivered": True, "rc_arch": True,
                       "tt": "Done", "yt": "Done", "fb": "Done", "tt_skip": True, "yt_skip": True, "fb_skip": True, "zn_tt": "rc", "zn_yt": "rc"}
            if vids[k]["fid"] is None:
                vids[k].pop("fid"), vids[k].pop("capf")
        else:
            del vids[k]
    link = lambda v: _msg_link(v.get("chat"), v.get("mid")) or "(MEDIA APPROVAL)"
    ttl = lambda v: (f"🎬 {html.escape(v['title'])}\n" if v.get("title") else "")
    today = now.astimezone(MYT).date()
    SEP = "━━━━━━━━━━━━━━"
    hdr = lambda t: [SEP, f"<b>{t}</b>", SEP, ""]
    def lk(v):  # nombor mesej sebagai pautan: tekan terus ke video
        u = _msg_link(v.get("chat"), v.get("mid"))
        return f'<a href="{u}">{v["mid"]}</a>' if u else str(v["mid"])
    ttx = lambda v: html.escape(v.get("title") or "Video (tiada tajuk)")
    pitem = lambda ic, v, tag: f"{ic} <b>{ttx(v)}</b> · {lk(v)}"
    need = lambda v, k, flag: v.get("type", "Video") == "Video" and v.get(k) != "Done" and (
        v.get(k) == "Belum" or (v.get(k) is None and not v.get(flag) and not v.get("delivered")))

    def when(v):
        t = datetime.fromisoformat(v["due"]).astimezone(MYT)
        rel = {0: "Today ", 1: "Esok ", 2: "Lusa "}.get((t.date() - today).days, "")
        return f"{rel}{t:%d/%m} ({DAYS[t.weekday()]}) {t:%H:%M}"

    def count(items):
        cnt = {}
        for s in items:
            cnt[s] = cnt.get(s, 0) + 1
        return " , ".join(f"{cnt[s]} {s}" for s in ("Schedule", "Approve", "BelumPost", "Done", "Belum") if s in cnt)

    sched, pend, tk = [], [], []
    vcnt, ncnt, tcnt = [], [], []
    for v in vids.values():
        isv = v.get("type", "Video") == "Video"
        typ = v.get("type", "Video")
        ic = "🔴" if isv else "🟢"
        if v.get("delivered") or v["status"] == "Approve":
            continue  # Approve terus siar: rujuk laporan Channel Emas Shukri
        (vcnt if isv else ncnt).append(v["status"])
        if v["status"] == "Schedule" and v.get("due"):
            sched.append((v["due"], v["mid"], f"{ic} {typ} {when(v)}\n     <b>{ttx(v)}</b> · {lk(v)}" if isv else f"{ic} {typ} {when(v)}\n     {lk(v)}"))
        else:
            pend.append((v["mid"], f"{ic} #BelumPost <b>{ttx(v)}</b> · {lk(v)}" if isv else f"{ic} #BelumPost {typ} · {lk(v)}"))
    for v in vids.values():
        if need(v, "tt", "tt_skip"):  # yang sudah Done tidak perlu dalam laporan
            tcnt.append("Belum")
            tk.append((False, v["mid"], pitem("📣", v, "#TikTok_Belum")))
    yl, ycnt = [], []
    for v in vids.values():
        if need(v, "yt", "yt_skip"):
            ycnt.append("Belum")
            yl.append((v["mid"], pitem("▶️", v, "#YouTube_Belum")))
    yl.sort()
    fl, fcnt = [], []
    for v in vids.values():
        if need(v, "fb", "fb_skip"):
            fcnt.append("Belum")
            fl.append((v["mid"], pitem("⭐️", v, "#FB_Belum")))
    fl.sort()
    cand = [v for v in vids.values() if not (v.get("delivered") or v["status"] == "Approve")]
    _PIN.clear()
    _PIN.update(sched=sorted([v for v in cand if v["status"] == "Schedule" and v.get("due")], key=lambda v: v["due"]),
                pend=sorted([v for v in cand if not (v["status"] == "Schedule" and v.get("due"))], key=lambda v: v["mid"]),
                fb=sorted([v for v in vids.values() if need(v, "fb", "fb_skip")], key=lambda v: v["mid"]),
                tt=sorted([v for v in vids.values() if need(v, "tt", "tt_skip")], key=lambda v: v["mid"]),
                yt=sorted([v for v in vids.values() if need(v, "yt", "yt_skip")], key=lambda v: v["mid"]), testi=ntesti)
    sched.sort(key=lambda x: x[:2])
    pend.sort()
    tk.sort(key=lambda x: x[:2])
    vis = lambda t: len(html.unescape(re.sub(r"<[^>]+>", "", t)))
    lst = lambda items, i, cap, empty: [f"{n}. {x[i]}" for n, x in enumerate(items[:cap], 1)] \
        + ([f"... +{len(items) - cap} lagi"] if len(items) > cap else []) + ([""] if items else [empty, ""])

    def part1(cap):
        L = ["<b>STATUS MEDIA POSTING</b>", ""] + hdr("1️⃣ ON SCHEDULE")
        for n, x in enumerate(sched[:cap], 1):
            L += [f"{n}. {x[2]}", ""]
        if not sched:
            L += ["Tiada posting dijadualkan.", ""]
        L += hdr("2️⃣ PENDING POST") + lst(pend, 1, cap, "Tiada posting menunggu kelulusan.")
        leg = lambda ic, name, c, empty: [f"{ic} {name}", f"Jumlah: {count(c)}" if c else empty, ""]
        L += hdr("3️⃣ LEGEND") + leg("🔴", "VIDEO @ 5 PLATFORM", vcnt, "Tiada video dalam proses.") \
            + leg("🟢", "NON VIDEO @ 5 PLATFORM", ncnt, "Tiada gambar / ayat dalam senarai.") \
            + hdr("4️⃣ 🙋🏻‍♂️ TESTIMONI (Auto push)") + [f"Jumlah: {ntesti}", ""] + hdr("5️⃣ HASHTAG SEARCH") \
            + ["#Schedule", "#BelumPost", "#DonePost", "#testimoni", "", "Post manual TikTok / YouTube / FB: lihat pin STATUS POST MANUAL."]
        return "\n".join(L)

    for sk in ("zn_sched", "zn_sched_yt"):
        zs = rs.setdefault(sk, {})
        for k in [k for k, v in zs.items()
                  if not v.get("fixthumb") and datetime.fromisoformat(v["at"]) < now - ((timedelta(minutes=15) if v.get("rep") else timedelta(minutes=60)) if v.get("sent") else timedelta(days=1))]:  # sudah siar: hilang dari senarai
            del zs[k]
    ztt = lambda v: html.escape(v.get("title") or (vids.get(str(v.get("mid"))) or {}).get("title") or "Video (tiada tajuk)")
    zline = lambda v: (lambda t: ("♻️ " if v.get("rc") else "") + f"🗓 {t:%d/%m} ({DAYS[t.weekday()]}) {t:%H:%M} · <b>{ztt(v)}</b> · {lk(v)}\n     "
                                 + ("✅ sudah di Zernio (disiar ikut jadual)" if v.get("sent") else "⏳ bot simpan (hantar 3 hari awal)"))(datetime.fromisoformat(v["at"]).astimezone(MYT))
    za = sorted(rs["zn_sched"].values(), key=lambda v: v["at"])
    ya = sorted(rs["zn_sched_yt"].values(), key=lambda v: v["at"])

    def part2(cap):
        L = ["<b>STATUS POST MANUAL</b>", "<i>TikTok · YouTube · FB Personal (belum DonePost)</i>", ""]
        zm = {str(v.get("mid")) for v in za}
        ym = {str(v.get("mid")) for v in ya}
        tk2 = [x for x in tk if str(x[1]) not in zm]
        yl2 = [x for x in yl if str(x[0]) not in ym]
        L += hdr("1️⃣ 📣 TIKTOK") + ["Auto (Zernio)", ""] \
            + (lst([(0, zline(v)) for v in za], 1, cap, "") if za else []) \
            + (["Belum dalam jadual (#TikTok_Belum):"] + lst(tk2, 2, cap, "") if tk2 else []) \
            + ([] if (za or tk2) else ["Tiada video TikTok dalam senarai.", ""])
        L += hdr("2️⃣ ▶️ YOUTUBE") + ["Auto (Zernio)", ""] \
            + (lst([(0, zline(v)) for v in ya], 1, cap, "") if ya else []) \
            + (["Belum dalam jadual (#YouTube_Belum):"] + lst(yl2, 1, cap, "") if yl2 else []) \
            + ([] if (ya or yl2) else ["Tiada video YouTube dalam senarai.", ""])
        L += hdr("3️⃣ ⭐️ FB PERSONAL POST") + ["#FB_Belum", ""] + lst(fl, 1, cap, "Tiada video FB Personal dalam senarai.")
        L += hdr("4️⃣ JUMLAH") + [f"📣 TikTok: {len(za)} dalam jadual auto, {len(tk2)} belum", f"▶️ YouTube: {len(ya)} dalam jadual auto, {len(yl2)} belum", f"⭐️ FB Personal: {len(fl)} belum", "",
                                  "#TikTok_Belum #TikTok_Done", "#YouTube_Belum #YouTube_Done", "#FB_Belum #FB_Done"]
        L += ["", "Arahan tukar tarikh dan lain-lain: lihat pin ARAHAN CHAT."]
        return "\n".join(L)

    out = []
    for fn in (part1, part2):  # setiap pin muat had 4096 aksara Telegram (teks nampak, bukan tag HTML)
        for cap in (99, 20, 15, 12, 9, 7, 5, 3, 1):
            txt = fn(cap)
            if vis(txt) <= 3950:
                break
        out.append(txt)
    return tuple(out)


def _gone(base, chat, mid):
    """True jika mesej sudah dipadam. Bot tidak dapat peristiwa padam, jadi uji dengan setMessageReaction kosong (tiada kesan nampak)."""
    resp = _tg(base, "setMessageReaction", chat_id=chat, message_id=mid, reaction="[]")
    if resp is None or resp.status_code < 300:
        return False
    try:
        d = resp.json().get("description", "").lower()
    except Exception:
        return False
    return "not found" in d or "message_id_invalid" in d


def _zn_purge(rs, mid):
    """Video dipadam: buang semua jadual TikTok / YouTube di bot dan di Zernio (jika belum siar)."""
    for k in ("tt", "yt"):
        sk, ukey = ZN_KEYS[k][0], ZN_KEYS[k][1]
        for key, sc in [(a, b) for a, b in rs.get(sk, {}).items() if str(b.get("mid")) == str(mid)]:
            if sc.get("sent") and sc.get("zid") and not sc.get("rep") and zernio.enabled():
                try:
                    zernio.delete_post(sc["zid"])
                except Exception as e:
                    print("Padam jadual Zernio gagal:", e)
            rs[sk].pop(key, None)
            rs.get("zn", {}).pop(key, None)
            u = set(rs.get(ukey, []))
            try:
                u.discard(datetime.fromisoformat(sc["at"]).astimezone(MYT).date().isoformat())
            except Exception:
                pass
            rs[ukey] = sorted(u)
    rs["rc_used"] = [x for x in rs.get("rc_used", []) if str(x) != str(mid)]


def _sweep_deleted(rs, base, owner, notify, st=None):
    """Sync laporan bila Shukri padam posting asal: buang rekod (dan jadual) yang mesejnya sudah tiada. Sahkan 2 kali berturut-turut."""
    now = _now()
    last = rs.get("sweep_at")
    if last and now - datetime.fromisoformat(last) < timedelta(seconds=60):
        return
    rs["sweep_at"] = now.isoformat()
    for k, e in list(((st or {}).get("testi", {}).get("extra") or {}).items()):  # testimoni baharu yang dipadam: buang dari kitaran + padam mesej "disimpan"
        if not e.get("chat"):
            continue
        if not _gone(base, e["chat"], int(k)):
            e.pop("miss", None)
            continue
        if e.get("rep"):  # "not found" muktamad: terus padam
            _tg(base, "deleteMessage", chat_id=e["chat"], message_id=e["rep"])
        del st["testi"]["extra"][k]
    vids = rs.get("vids", {})
    queued = {str(x.get("mid")) for sk in ("zn_sched", "zn_sched_yt") for x in rs.get(sk, {}).values()}
    for k, v in list(vids.items()):
        if not v.get("chat") or not v.get("mid") or v.get("rc_arch") or v.get("rc_only"):
            continue
        listed = str(v["mid"]) in queued or any(v.get(f) == "Belum" for f in ("tt", "yt", "fb"))
        if v.get("delivered") and not listed:
            continue
        if not _gone(base, v["chat"], v["mid"]):
            v.pop("miss", None)
            continue
        v["miss"] = v.get("miss", 0) + 1
        if v["miss"] < 2:
            continue
        for pk in [pk for pk, it in rs.get("pending", {}).items() if str(it.get("mid")) == str(v["mid"]) and it.get("chat") == v["chat"]]:
            del rs["pending"][pk]
        _unreport(base, owner, v)
        if listed:
            _zn_purge(rs, v["mid"])
            notify(f"🗑 Video {v['mid']}{(' (' + v['title'] + ')') if v.get('title') else ''} sudah kau padam, jadi bot buang daripada senarai pin dan jadual TikTok / YouTube. Video lain anjak ke atas.")
        del vids[k]


def _rc_pin_text(rs):
    """Pin VIDEO ULANGAN: ringkasan kitaran ulangan TikTok (siapa sudah diulang, dijadual, belum)."""
    vids = {k: v for k, v in rs.get("vids", {}).items() if v.get("type", "Video") == "Video" and v.get("chat") and v.get("mid") and not v.get("norecycle")}
    used = {str(x) for x in rs.get("rc_used", [])}
    sch = sorted((x for x in rs.get("zn_sched", {}).values() if x.get("rc")), key=lambda x: x["at"])
    queued = {str(x.get("mid")) for x in sch}
    new = {k: v for k, v in vids.items() if v.get("rc_only")}
    done = [k for k in vids if k in used and k not in queued]
    todo = [k for k in vids if k not in used and k not in queued]
    SEP = "━━━━━━━━━━━━━━"
    L = ["<b>♻️ VIDEO ULANGAN</b>", "<i>Video lama diulang auto ikut giliran. Senarai penuh: taip ulang senarai</i>", "", SEP, "<b>📊 RINGKASAN</b>", SEP,
         f"Jumlah dalam giliran: {len(vids)} (🆕 video lama tambahan: {len(new)})",
         f"✔ Sudah diulang kitaran ini: {len(done)}", f"⏳ Dijadual: {len(sch)}", f"○ Belum diulang: {len(todo)}"]
    if new:
        n = lambda t: sum(1 for v in new.values() if v.get("music") == t)
        L += ["", f"🎵 Muzik video 🆕: sudah ada {n('ada')} · bot letak {n('tiada') + n('ragu')}"]
    c7 = rs.get("rc7") or {}
    L += ["", SEP, "<b>📣 ULANGAN HARIAN 13:00</b>", SEP,
          "Facebook · Threads · Instagram · YouTube (TikTok ikut jadual di bawah)" + (" — <b>DIHENTIKAN</b>" if rs.get("rc7_off") else ""),
          f"Mula: {rs.get('rc7_start', '2026-12-09')} · hanya pada hari tiada video baru (sama macam TikTok) · jam 13:00"]
    if c7.get("date") and not c7.get("mid"):
        L.append(f"Hari ini ({c7['date']}): ada video baru, jadi tiada ulangan.")
    if c7.get("mid"):
        r7 = rs.get("vids", {}).get(str(c7["mid"])) or {}
        u7 = _msg_link(r7.get("chat"), c7["mid"])
        L.append(f"Terakhir ({c7.get('date')}): <b>{html.escape(_clean_title(r7.get('title')) or 'Video')}</b>" + (f' · <a href="{u7}">{c7["mid"]}</a>' if u7 else "")
                 + (" ✅" if len(c7.get("done", [])) >= len(c7.get("plats", [])) else " ⏳"))
    L += ["", SEP, "<b>🗓 DIJADUAL SETERUSNYA</b>", SEP, ""]
    if not sch:
        L += ["Tiada ulangan dijadual."]
    for x in sch[:10]:
        t = datetime.fromisoformat(x["at"]).astimezone(MYT)
        v = vids.get(str(x.get("mid"))) or {}
        u = _msg_link(x.get("chat") or v.get("chat"), x.get("mid"))
        ttl = html.escape(x.get("title") or v.get("title") or "Video (tiada tajuk)")
        L.append(f"{'🆕 ' if v.get('rc_only') else ''}{t:%d/%m} ({DAYS[t.weekday()]}) {t:%H:%M} · <b>{ttl}</b>" + (f' · <a href="{u}">{x.get("mid")}</a>' if u else ""))
    if len(sch) > 10:
        L.append(f"... +{len(sch) - 10} lagi")
    lk = lambda k: (lambda u: f'<a href="{u}">{k}</a>' if u else str(k))(_msg_link(vids[k].get("chat"), vids[k].get("mid")))
    ttl = lambda k: html.escape((_clean_title(vids[k].get("title")) or "Video (tiada tajuk)")[:38])
    rows = [("⏳", k) for k in vids if k in queued] + [("○", k) for k in todo] + [("✔", k) for k in done]
    rows.sort(key=lambda r: ("⏳○✔".index(r[0]), int(r[1])))
    vis = lambda t: len(html.unescape(re.sub(r"<[^>]+>", "", t)))
    head = L + ["", SEP, "<b>📋 SEMUA VIDEO ULANGAN</b>", SEP, "<i>⏳ dijadual · ○ belum diulang · ✔ sudah diulang · 🆕 video lama tambahan. Tekan nombor untuk ke video.</i>", ""]
    body = []
    for ic, k in rows:
        body.append(f"{ic} {'🆕 ' if vids[k].get('rc_only') else ''}<b>{ttl(k)}</b> · {lk(k)}")
        if vis("\n".join(head + body)) > 3900:
            body.pop()
            body.append(f"... +{len(rows) - len(body)} lagi (taip ulang senarai)")
            break
    return "\n".join(head + body)


def _stok_text(rs):
    """Pin: video yang ada sekarang boleh bertahan sampai bila untuk setiap platform (anjak sendiri bila video baru ditambah)."""
    today = _now().astimezone(MYT).date()
    fm = lambda d: f"{d:%d/%m/%Y}"
    SEP = "━━━━━━━━━━━━━━"
    due = sorted(datetime.fromisoformat(i["due"]).astimezone(MYT) for i in rs.get("pending", {}).values() if i.get("vid"))
    due = [x for x in due if x.date() >= today]
    yt = sorted(d for d in (datetime.fromisoformat(x["at"]).astimezone(MYT).date() for x in rs.get("zn_sched_yt", {}).values() if not x.get("rc")) if d >= today)
    tt = sorted(d for d in (datetime.fromisoformat(x["at"]).astimezone(MYT).date() for x in rs.get("zn_sched", {}).values() if not x.get("rc")) if d >= today)
    pool = [v for v in rs.get("vids", {}).values() if v.get("type", "Video") == "Video" and v.get("chat") and v.get("mid") and not v.get("norecycle") and _rc_evergreen(v)]
    p7 = [v for v in pool if v.get("rc_only") or v.get("rc_arch") or v.get("delivered")]
    n7 = len([v for v in p7 if str(v["mid"]) not in {str(x) for x in rs.get("rc7_used", [])}]) or len(p7)
    ntt = len([v for v in pool if str(v["mid"]) not in {str(x) for x in rs.get("rc_used", [])}]) or len(pool)
    days = lambda last: (last - today).days + 1
    last5 = due[-1].date() if due else today - timedelta(days=1)
    lastyt = yt[-1] if yt else today - timedelta(days=1)
    lasttt = tt[-1] if tt else max(ZN_START, today) - timedelta(days=1)
    def blok(ikon, nama, baru_habis, cukup, tanpa_ulang=False):
        r = [f"<b>{ikon} {nama}</b>"]
        if tanpa_ulang:
            r.append(f"Cukup sampai: <b>{fm(cukup)}</b> ({max((cukup - today).days + 1, 0)} hari lagi)")
        else:
            r.append(f"Video baru: sampai {fm(baru_habis)}")
            r.append(f"Video ulangan (video lama): {fm(baru_habis + timedelta(days=1))} hingga <b>{fm(cukup)}</b>")
            r.append(f"Cukup sampai: <b>{fm(cukup)}</b> ({max((cukup - today).days + 1, 0)} hari lagi)")
        return r
    L = ["<b>📆 POSTING CUKUP SAMPAI BILA</b>",
         "<i>Tambah video baru sebelum tarikh 'Cukup sampai', supaya tiada hari kosong. Bila kau tambah video, tarikh anjak ke depan sendiri.</i>", ""]
    L += blok("📘", "FACEBOOK · THREADS · INSTAGRAM", last5, last5 + timedelta(days=n7)) + [""]
    L += blok("▶️", "YOUTUBE", lastyt, lastyt + timedelta(days=n7)) + [""]
    L += blok("🎵", "TIKTOK", lasttt, lasttt + timedelta(days=ntt)) + ["Auto TikTok bermula " + fm(ZN_START) + ". Sebelum itu kau post sendiri.", ""]
    L += blok("💬", "TELEGRAM · WHATSAPP", last5, last5, tanpa_ulang=True) + ["Tiada video lama diulang di sini.", ""]
    L += ["Maksud: selepas video baru habis, hari-hari seterusnya diisi video ulangan (video lama) sehingga tarikh 'Cukup sampai'. Selepas itu video lama mula diulang kali kedua."]
    return "\n".join(L)


_PIN = {}
P5 = "Telegram · WhatsApp · FB · Threads · IG"


def _pin_nums(rs):
    today = _now().astimezone(MYT).date()
    due = sorted((datetime.fromisoformat(i["due"]).astimezone(MYT), i) for i in rs.get("pending", {}).values() if i.get("vid"))
    yt = sorted((datetime.fromisoformat(x["at"]).astimezone(MYT), x) for x in rs.get("zn_sched_yt", {}).values() if not x.get("rc"))
    tt = sorted((datetime.fromisoformat(x["at"]).astimezone(MYT), x) for x in rs.get("zn_sched", {}).values() if not x.get("rc"))
    return today, due, yt, tt


def _ttl(rs, mid, n=34):
    return _sh(((rs.get("vids", {}).get(str(mid)) or {}).get("title")) or "Video", n)


def _vline(v):
    t = datetime.fromisoformat(v["due"]).astimezone(MYT)
    typ = v.get("type", "Video")
    return t, typ, _sh(_clean_title(v.get("title")) or ("Video" if typ == "Video" else ("Gambar" if typ == "Image" else "Ayat")), 40)


BULAN_MY = ("Januari", "Februari", "Mac", "April", "Mei", "Jun", "Julai", "Ogos", "September", "Oktober", "November", "Disember")


def _wd(s):
    """Anggaran lebar teks (unit em) supaya tajuk muat satu baris."""
    t = 0.0
    for c in s:
        if c == " " or c in "ilj.,!'|:;":
            t += .25
        elif c in "tfrI()-":
            t += .33
        elif c in "mw":
            t += .83
        elif c in "MW":
            t += .88
        elif c.isupper():
            t += .64
        elif c.isdigit():
            t += .56
        elif c == "…":
            t += 1.0
        elif c == "?":
            t += .5
        elif c == "%":
            t += .8
        else:
            t += .53
    return t


def _sh(title, n=22):
    """Tajuk untuk pin: huruf biasa (bukan semua besar), dipendekkan."""
    t = _clean_title(title) or ""
    AC = {"GAP", "PG", "FB", "IG", "KWSP", "ATM", "RM", "EPF", "PGG", "AR-RAHNU"}
    t = " ".join(w if (re.search(r"[0-9]", w) or w.strip("?!.,").upper() in AC) else "-".join(x[:1].upper() + x[1:].lower() for x in w.split("-")) for w in t.split())
    bud = n * 0.56  # lebar sebenar (huruf lebar seperti M, m, w lebih makan tempat), supaya satu baris di telefon
    if _wd(t) > bud:  # potong pada hujung perkataan
        w = t
        while " " in w and _wd(w + "…") > bud:
            w = w.rsplit(" ", 1)[0]
        if len(w) < 8 or _wd(w + "…") > bud:
            w = t
            while len(w) > 1 and _wd(w + "…") > bud:
                w = w[:-1]
        t = w.rstrip(" ,.?!-") + "…"
    return html.escape(t)


def _slot(t):
    """11:15 = ☀️, 23:15 = 🌙; jam lain ditulis sebagai jam."""
    hm = f"{t:%H:%M}"
    return "☀️" if hm == "11:15" else ("🌙" if hm == "23:15" else hm)


def _ringkas_text(rs):
    """Pin 1: RINGKASAN, muat satu skrin."""
    today, due, yt, tt = _pin_nums(rs)
    fm = lambda d: f"{d:%d/%m}"
    DAYS_MY = ("Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu", "Ahad")
    vc = rs.get("video_chat")
    N = lambda m: (lambda u: f'<a href="{u}">{m}</a>' if u else str(m))(_msg_link(vc, m))
    SEP = "━━━━━━━━━━━━━━"
    L = [f"<b>📌 RINGKASAN · {DAYS_MY[today.weekday()]} {today.day}/{today.month}</b>", SEP, "<b>📅 HARI INI</b>"]
    hari = {}  # (masa, video) -> platform; platform pada masa dan video sama digabung
    def add(t, mid, plat, ti):
        hari.setdefault((t, mid), [ti, []])[1].append(plat)
    for v in _PIN.get("sched", []):
        t, typ, ti = _vline(v)
        if t.date() == today:
            add(t, v["mid"], P5, ti)
    for t, x in yt:
        if t.date() == today:
            add(t, x.get("mid"), "YouTube", _ttl(rs, x.get("mid")))
    for t, x in tt:
        if t.date() == today:
            add(t, x.get("mid"), "TikTok", _ttl(rs, x.get("mid")))
    c8 = rs.get("rc8") or {}
    if c8.get("mid") and c8.get("date") == today.isoformat():
        add(datetime(today.year, today.month, today.day, *((19, 39) if today.isoformat() >= "2026-12-23" else (7, 9)), tzinfo=MYT), c8["mid"], "Ulangan: FB · Threads · IG · YouTube · TikTok", _ttl(rs, c8["mid"]))
    c7 = rs.get("rc7") or {}
    if c7.get("mid") and c7.get("date") == today.isoformat():
        add(datetime(today.year, today.month, today.day, ZN_HOUR, 0, tzinfo=MYT), c7["mid"], "Ulangan: FB · Threads · IG · YouTube", _ttl(rs, c7["mid"]))
    for (t, mid), (ti, pl) in sorted(hari.items(), key=lambda z: z[0][0]):
        pn = "Semua 7 platform" if (P5 in pl and "YouTube" in pl and "TikTok" in pl) else (" + ".join(pl) if P5 not in pl else " + ".join(["5 platform" if x == P5 else x for x in pl]))
        L += [f"<b>{t:%H:%M}</b> · {pn}", f"  {N(mid)} · {ti}"]
    if not hari:
        L.append("Tiada video dijadual hari ini.")
    dd = [x for x in due if x[0].date() >= today]
    last5 = dd[-1][0].date() if dd else today - timedelta(days=1)
    ytl = [t.date() for t, _ in yt if t.date() >= today]
    ttl_ = [t.date() for t, _ in tt if t.date() >= today]
    lastyt = ytl[-1] if ytl else today - timedelta(days=1)
    lasttt = ttl_[-1] if ttl_ else max(ZN_START, today) - timedelta(days=1)
    pool = [v for v in rs.get("vids", {}).values() if v.get("type", "Video") == "Video" and v.get("chat") and v.get("mid") and not v.get("norecycle") and _rc_evergreen(v)]
    p7 = [v for v in pool if v.get("rc_only") or v.get("rc_arch") or v.get("delivered")]
    used7 = {str(x) for x in rs.get("rc7_used", [])}
    n7 = len([v for v in p7 if str(v["mid"]) not in used7]) or len(p7)
    ntt = len([v for v in pool if str(v["mid"]) not in {str(x) for x in rs.get("rc_used", [])}]) or len(pool)
    f = lambda d: f"{d:%d/%m} ({max((d - today).days + 1, 0)} hari)"
    L += [SEP, "<b>☁️ ZERNIO</b> <i>(bot hantar 3 hari sebelum)</i>"]
    warn = []
    for ic, nm, lst in (("▶️", "YouTube", yt), ("🎵", "TikTok", tt)):
        ok = [x for t, x in lst if x.get("sent")]
        L.append(f"<b>{ic} {nm.upper()} · {len(ok)} hantar, {len(lst) - len(ok)} tunggu</b>")
        cur = None
        nx = next(((t, x) for t, x in lst if not x.get("sent")), None)
        for t, x in [(t, x) for t, x in lst if x.get("sent")] + ([nx] if nx else []):
            if (t.year, t.month) != cur:
                cur = (t.year, t.month)
                L.append(BULAN_MY[t.month - 1].upper())
            L.append(f"{'✅' if x.get('sent') else '⏳'} {t.day} · {N(x.get('mid'))} · {_ttl(rs, x.get('mid'), 18)}")
        for t, x in lst:
            if not x.get("sent") and (t.date() - today).days <= 2:
                er = ((rs.get("zn") or {}).get(f"a{x.get('mid')}") or {}).get("err")
                warn.append(f"{nm} {t.day}/{t.month} ({N(x.get('mid'))}) patut sudah masuk, belum!" + (" Sebab: " + html.escape(str(er))[:120] if er else ""))
    L += ["⚠️ " + w for w in warn[:3]]
    if (last5 - today).days + 1 <= 7:
        L += [SEP, f"⚠️ Tambah video baru sebelum {fm(last5)}"]
    return "\n".join(L)


def _cukup(rs):
    """Sampai bila stok video cukup untuk setiap platform (video baru + ulangan)."""
    today, due, yt, tt = _pin_nums(rs)
    dd = [x for x in due if x[0].date() >= today]
    last5 = dd[-1][0].date() if dd else today - timedelta(days=1)
    ytl = [t.date() for t, _ in yt if t.date() >= today]
    ttl_ = [t.date() for t, _ in tt if t.date() >= today]
    lastyt = ytl[-1] if ytl else today - timedelta(days=1)
    lasttt = ttl_[-1] if ttl_ else max(ZN_START, today) - timedelta(days=1)
    pool = [v for v in rs.get("vids", {}).values() if v.get("type", "Video") == "Video" and v.get("chat") and v.get("mid") and not v.get("norecycle") and _rc_evergreen(v)]
    p7 = [v for v in pool if v.get("rc_only") or v.get("rc_arch") or v.get("delivered")]
    used7 = {str(x) for x in rs.get("rc7_used", [])}
    n7 = len([v for v in p7 if str(v["mid"]) not in used7]) or len(p7)
    ntt = len([v for v in pool if str(v["mid"]) not in {str(x) for x in rs.get("rc_used", [])}]) or len(pool)
    f = lambda d: f"{d:%d/%m} ({max((d - today).days + 1, 0)} hari)"
    if rs.get("rc8_off"):
        ext = lambda last, n: last + timedelta(days=n)
    else:  # ulangan pagi guna 1 video sehari sepanjang giliran, selepas giliran habis 2 sehari (pagi + 13:00)
        def ext(last, n):
            q = max((last - today).days + 1, 0)
            return last + timedelta(days=max(n - q, 0) // 2)
    return {"5": f(last5), "fb": f(ext(last5, n7)), "yt": f(ext(lastyt, n7)), "tt": f(ext(lasttt, ntt)), "n7": n7, "due": len(dd)}


def _giliran_text(rs):
    """Pin 2: GILIRAN VIDEO BARU, satu baris setiap video + senarai kerja manual."""
    today, due, yt, tt = _pin_nums(rs)
    lk = lambda v: (lambda u: f'<a href="{u}">{v["mid"]}</a>' if u else str(v["mid"]))(_msg_link(v.get("chat"), v.get("mid")))
    vc = rs.get("video_chat")
    sc = _PIN.get("sched", [])
    SEP = "━━━━━━━━━━━━━━"
    sh = _sh
    L = ["<b>📋 GILIRAN POSTING</b>", SEP, f"<b>📲 5 PLATFORM · {len(sc)} video</b>", f"<i>{P5}</i>", SEP]
    cur = None
    for v in sc[:20]:  # hanya 20 teratas dipaparkan
        t = _vline(v)[0]
        if (t.year, t.month) != cur:
            cur = (t.year, t.month)
            L.append(f"<b>📅 {BULAN_MY[t.month - 1].upper()}</b>")
        sl = _slot(t)
        L.append(f"{t.day} {sl} {lk(v)} · {sh(v.get('title'), 22 if sl in ('☀️', '🌙') else 16)}")
    if not sc:
        L.append("Tiada posting dijadualkan.")
    ck = _cukup(rs)
    if len(sc) > 20:
        L += ["", f"... + {len(sc) - 20} lagi video"]

    def tarikh(x):  # "09/02 (46 hari)" -> "9 Februari (46 hari)"
        d, hari = x.split(" ", 1)
        return f"{int(d[:2])} {BULAN_MY[int(d[3:5]) - 1].title()} {hari}"
    ULANG = "♻️ Video ulangan sambung bila video baru habis."
    L += ["", f"⏳ Telegram · WhatsApp cukup sampai {tarikh(ck['5'])}",
          "⏳ FB · Threads · IG", f"      📅 cukup sampai {tarikh(ck['fb'])}", f"      {ULANG}"]
    ytf = [(t, x) for t, x in yt if t.date() >= today]
    ttf = [(t, x) for t, x in tt if t.date() >= today]
    for ic, nm, lst in (("▶️", "YOUTUBE", ytf), ("🎵", "TIKTOK", ttf)):
        L += ["", SEP, f"<b>{ic} {nm} · {len(lst)} video · {ZN_HOUR}:00</b>", SEP]
        if not lst:
            L.append("tiada" if nm == "YOUTUBE" else f"tiada (auto bermula {ZN_START:%d/%m/%Y})")
            continue
        cur, row = None, []
        def flush():
            if row:
                L.append("    ".join(row))
                row.clear()
        for t, x in lst[:20]:  # hanya 20 terawal dipaparkan (semua boleh diklik)
            if (t.year, t.month) != cur:
                flush()
                cur = (t.year, t.month)
                L.append(f"<b>{BULAN_MY[t.month - 1].upper()}</b>")
            u = _msg_link(vc, x.get("mid"))
            num = f'<a href="{u}">{x.get("mid")}</a>' if u else str(x.get("mid"))
            row.append(f"{t.day}{'' if t.hour == ZN_HOUR else t.strftime(' %H:%M')} · {num}")
            if len(row) == 3:
                flush()
        flush()
        if len(lst) > 20:
            L.append(f"... + {len(lst) - 20} lagi video")
        L += [f"⏳ Cukup sampai {tarikh(ck['yt' if nm == 'YOUTUBE' else 'tt'])}", f"{ULANG} Posting tak berhenti."]
    pend = _PIN.get("pend", [])
    if pend:
        L += ["━━━━━━━━━━━━━━", f"<b>⏳ MENUNGGU KELULUSAN ({len(pend)})</b>"] + [f"#BelumPost {html.escape(_clean_title(v.get('title')) or v.get('type', 'Video'))[:30]} · {lk(v)}" for v in pend[:8]]
        if len(pend) > 8:
            L.append(f"... +{len(pend) - 8} lagi")
    for key, nm, tag in (("tt", "TikTok", "#TikTok_Belum"), ("yt", "YouTube", "#YouTube_Belum"), ("fb", "⭐️ FB Personal (post sendiri)", "#FB_Belum")):
        items = _PIN.get(key, [])
        if items:
            L += ["━━━━━━━━━━━━━━", f"<b>{nm} belum dalam jadual ({len(items)})</b> {tag}", " · ".join(lk(v) for v in items[:20]) + (f" ... + {len(items) - 20} lagi" if len(items) > 20 else "")]
    L += ["━━━━━━━━━━━━━━", f"🙋🏻‍♂️ Testimoni auto push: {_PIN.get('testi', 0)}"]
    L += ["━━━━━━━━━━━━━━", "<b>🙋 PERLU KAU BUAT</b>",
          f"⭐️ FB Personal belum post: {len(_PIN.get('fb', []))}",
          f"⏳ Menunggu kelulusan: {len(pend)}",
          "━━━━━━━━━━━━━━", f"Giliran: {ck['due']} video · Ulangan sedia: {ck['n7']} · Arahan: taip bantuan"]
    return _had_pautan("\n".join(L))


def _had_pautan(s, maks=95):
    """Telegram hanya paparkan ~100 format/pautan setiap mesej. Simpan pautan senarai 'belum dalam jadual' dahulu;
    pautan jadual yang berlebihan (paling jauh tarikhnya) jadi nombor biasa."""
    cari = [i for i in (s.find("YOUTUBE ·"), s.find("belum dalam jadual")) if i >= 0]  # YouTube, TikTok dan senarai belum diutamakan
    mula = min(cari) if cari else len(s)
    atas, bawah = s[:mula], s[mula:]
    baki = max(maks - len(re.findall(r"<b>|<i>|(?<!\w)#\w+", s)) - bawah.count("<a href="), 0)
    n = [0]

    def satu(m):
        n[0] += 1
        return m[0] if n[0] <= baki else m[1]

    return re.sub(r'<a href="[^"]*">([^<]*)</a>', satu, atas) + bawah


def _sync_schedule(rs, base, owner, st=None):
    """Satu mesej laporan pusat di kumpulan MEDIA APPROVAL; disunting di tempat bila status berubah (boleh di-pin)."""
    chat = rs.get("video_chat")
    if not chat:
        return
    if rs.get("sched_msg") and not rs.get("sched_gone"):  # padam laporan lama di chat bot
        _tg(base, "deleteMessage", chat_id=owner, message_id=rs["sched_msg"])
        rs["sched_gone"] = True
    if not rs.get("title_try"):  # tukar nama kumpulan kepada MEDIA APPROVAL (perlu bot admin dengan kebenaran tukar maklumat kumpulan)
        rs["title_try"] = True
        resp = _tg(base, "setChatTitle", chat_id=chat, title="MEDIA APPROVAL")
        if resp is None or resp.status_code >= 300:
            _tg(base, "sendMessage", chat_id=owner, text="ℹ️ Bot tidak dapat tukar nama kumpulan secara automatik. Sila tukar sendiri kepada MEDIA APPROVAL (Edit nama kumpulan).")
    if not rs.get("pin_v3"):  # satu kali: hantar semula 3 pin di bahagian bawah chat supaya tekan pin terus lompat ke situ
        rs["pin_v3"] = True
        for key in ("dash", "dash2", "dash3"):
            d = rs.get(key) or {}
            if d.get("mid") and d.get("chat") == chat:
                _tg(base, "unpinChatMessage", chat_id=chat, message_id=d["mid"])
                _tg(base, "deleteMessage", chat_id=chat, message_id=d["mid"])
            rs[key] = {}
    if not rs.get("pin_dedupe"):  # satu kali: cari dan buang salinan pin kembar yang tertinggal (kenal pasti melalui tajuk)
        rs["pin_dedupe"] = True
        known = {rs.get(k, {}).get("mid") for k in ("dash", "dash2", "dash3")} - {None}
        if known:
            marks = ("ARAHAN CHAT", "VIDEO ULANGAN", "STATUS MEDIA POSTING", "STATUS POST MANUAL", "POSTING BERTAHAN")
            for c in range(min(known) - 2, max(known) + 8):
                if c in known:
                    continue
                f = _tg(base, "forwardMessage", chat_id=owner, from_chat_id=chat, message_id=c, disable_notification="true")
                try:
                    fm = f.json()["result"] if f is not None and f.status_code < 300 else None
                except Exception:
                    fm = None
                if not fm:
                    continue
                _tg(base, "deleteMessage", chat_id=owner, message_id=fm["message_id"])
                if any(x in (fm.get("text") or "") for x in marks):
                    _tg(base, "unpinChatMessage", chat_id=chat, message_id=c)
                    _tg(base, "deleteMessage", chat_id=chat, message_id=c)
    if not rs.get("fix_all453"):  # satu kali: buang ayat tersilap ("all 453 ...") yang jadi item post, lalu jalankan arahan itu dengan betul
        rs["fix_all453"] = True
        v = (rs.get("vids") or {}).get("463")
        if v and v.get("type") == "Ayat" and str(v.get("chat")) == str(chat):
            _tg(base, "deleteMessage", chat_id=chat, message_id=463)
            rs["vids"].pop("463", None)
            rs.get("pending", {}).pop("a463", None)
            _multi_cmd(rs, {"text": "all 453 11/12 08:00", "chat": {"id": chat}, "message_id": 460, "from": {"id": 0}}, base)
    if not rs.get("fix_old1040") and rs.get("fix_rep522b"):  # satu kali: laporan lama 10:40 PM ("Sudah dihantar ke...") ditukar ke templat; id tidak disimpan, jadi cari dengan forward-baca-padam
        rs["fix_old1040"] = True
        try:
            import post as _post
            hit = 0
            for mid_ in range(2050, 2095):
                f = _tg(base, "forwardMessage", chat_id=owner, from_chat_id=owner, message_id=mid_, disable_notification="true")
                try:
                    j = f.json()
                    if not j.get("ok"):
                        continue
                    fw = j["result"]
                    _tg(base, "deleteMessage", chat_id=owner, message_id=fw["message_id"])
                    tx = fw.get("text") or ""
                except Exception:
                    continue
                if tx.startswith("✅ Sudah dihantar ke") and "Instagram" in tx and "Facebook" in tx:
                    new = _post._report_tpl("pgitem", tx)
                    _tg(base, "editMessageText", chat_id=owner, message_id=mid_, text=new)
                    hit += 1
            print("Laporan lama ditukar:", hit)
        except Exception as e:
            print("Betulkan laporan lama gagal:", e)
    if base and not rs.get("fix_rep430"):  # satu kali: laporan video 430 silap tunjuk 3 gagal (sebenarnya sudah dihantar)
        rs["fix_rep430"] = True
        try:
            r430 = (rs.get("vids") or {}).get("222")
            cur = rs.get("rep", {}).get("222")
            if r430 and r430.get("rep5") and cur and rs.get("bot_group"):
                r430["rep5"].update(th="ok", ig="ok", dom="ok", dom_n="41/100")
                cur["chat"] = rs["bot_group"]
                _rep_push(rs, base, owner, r430)
        except Exception as e:
            print("Betulkan laporan 430 gagal:", e)
    if not rs.get("fix_rep522b"):  # satu kali: laporan video 522 yang terbaru dibetulkan ikut templat satu-mesej
        rs["fix_rep522b"] = True
        try:
            r522 = (rs.get("vids") or {}).get("522")
            if r522 and r522.get("delivered"):
                r522["rep5"] = {"tg": "ok", "wa": "ok", "fb": "ok", "th": "ok", "ig": "ok", "dom": "ok", "dom_n": ""}
                for k in ("tt", "yt"):
                    sc = (rs.get(ZN_KEYS[k][0]) or {}).get("a522")
                    if sc and sc.get("rep"):
                        rs.setdefault("zrep", {}).setdefault("522", {})[k] = {"st": "ok", "url": ""}
                _rep_push(rs, base, owner, r522)
        except Exception as e:
            print("Betulkan laporan 522 gagal:", e)
    if not rs.get("yt251_late") and zernio.enabled():  # satu kali: YouTube video 251 dibatalkan di Zernio, dihantar semula ikut giliran (3 hari sebelum)
        sc = (rs.get("zn_sched_yt") or {}).get("a251")
        if sc and sc.get("sent") and sc.get("zid"):
            try:
                zernio.delete_post(sc["zid"])
                sc["sent"], sc["zid"] = False, ""
                it = (rs.get("zn") or {}).get("a251")
                if it:
                    it.setdefault("plats", {})["yt"] = {"at": sc["at"]}
                    it["due"], it["tries"] = _now().isoformat(), 0
                rs["yt251_late"] = True
            except Exception as e:
                print("Batal 251 di Zernio gagal:", e)
        else:
            rs["yt251_late"] = True
    n_kb = 0
    for v_ in list((rs.get("vids") or {}).values()):  # satu kali setiap video: butang video yang sudah dijadual diringkaskan (Dijadual / Batal / Post sekarang)
        if n_kb >= 8:
            break
        if v_.get("kb4") or v_.get("status") != "Schedule" or v_.get("type", "Video") != "Video" or not v_.get("mid") or str(v_.get("chat")) != str(chat):
            continue
        if f"a{v_['mid']}" not in (rs.get("pending") or {}):
            continue
        v_["kb4"] = True
        n_kb += 1
        _tg(base, "editMessageReplyMarkup", chat_id=chat, message_id=v_["mid"], reply_markup=json.dumps(_after_keyboard(rs, v_, f"a{v_['mid']}")))
    n_vno = 0
    for v_ in sorted((rs.get("vids") or {}).values(), key=lambda x: -int(x.get("mid") or 0)):  # satu kali: nombor video pada butang video lama yang sudah disiar (terbaru dahulu)
        if n_vno >= 8:
            break
        if (v_.get("vno") or not (v_.get("delivered") or v_.get("fixed")) or v_.get("type", "Video") != "Video" or not v_.get("mid")
                or str(v_.get("chat")) != str(chat) or f"a{v_['mid']}" in (rs.get("pending") or {})):
            continue
        v_["vno"] = True
        n_vno += 1
        _tg(base, "editMessageReplyMarkup", chat_id=chat, message_id=v_["mid"], reply_markup=json.dumps(_after_keyboard(rs, v_, f"a{v_['mid']}")))
    if not rs.get("fix_buang495"):  # satu kali: mesej tersilap "Buang all 495 / All 496 ..." (jadi item post) dipadam, arahan dijalankan dengan betul (496 = status, video baharu ialah 497)
        for pk, pit in list((rs.get("pending") or {}).items()):
            if (pit.get("text") or "").lower().startswith("buang all 495") and str(pit.get("chat")) == str(chat):
                rs["fix_buang495"] = True
                _tg(base, "deleteMessage", chat_id=chat, message_id=pit["mid"])
                if pit.get("sid"):
                    _tg(base, "deleteMessage", chat_id=chat, message_id=pit["sid"])
                rs["pending"].pop(pk, None)
                rs.get("vids", {}).pop(str(pit["mid"]), None)
                _multi_cmd(rs, {"text": "buang all 495\nall 497 17/12 20:00", "chat": {"id": chat}, "message_id": None, "from": {"id": 0}}, base, owner)
                break
    if not rs.get("diag_link3"):  # satu kali: sahkan mesej wujud dengan teruskan (forward) ke bot chat lalu padam serta-merta
        rs["diag_link3"] = {}
        for k in ("140", "189", "271", "366"):
            v = (rs.get("vids") or {}).get(k)
            if not (v and v.get("mid")):
                continue
            __import__("time").sleep(2)
            r = _tg(base, "forwardMessage", chat_id=owner, from_chat_id=v["chat"], message_id=v["mid"], disable_notification="true")
            try:
                j = r.json()
            except Exception:
                j = {}
            res = j.get("result") or {}
            rs["diag_link3"][k] = [None if r is None else r.status_code, res.get("forward_date"), (j.get("description") or "")[:100], bool(res.get("video")), bool(res.get("caption"))]
            if res.get("message_id"):
                _tg(base, "deleteMessage", chat_id=owner, message_id=res["message_id"])
    if not rs.get("diag_link2"):  # satu kali: semak (tanpa kesan nampak) sama ada mesej video yang dipaut memang wujud
        rs["diag_link2"] = {}
        for k in ("132", "140", "142", "189", "271", "366"):
            v = (rs.get("vids") or {}).get(k)
            if v and v.get("mid"):
                __import__("time").sleep(1.5)
                r = _tg(base, "setMessageReaction", chat_id=v["chat"], message_id=v["mid"], reaction="[]")
                rs["diag_link2"][k] = [None if r is None else r.status_code, None if r is None else (r.text or "")[:160]]
    if not rs.get("pin_3"):  # satu kali: gabungkan kepada 3 pin (buang pin ulangan dan pin cukup-sampai yang berasingan)
        rs["pin_3"] = True
        for key in ("dash4", "dash5"):
            d = rs.get(key) or {}
            if d.get("mid") and d.get("chat") == chat:
                _tg(base, "unpinChatMessage", chat_id=chat, message_id=d["mid"])
                _tg(base, "deleteMessage", chat_id=chat, message_id=d["mid"])
            rs[key] = {}
    n = 0  # satu kali: salin video lama ke chat supaya pautan nombor boleh lompat (maks 6 sekali jalan)
    for k, v in sorted((rs.get("vids") or {}).items(), key=lambda z: int(z[0])):
        if n >= 6 or int(k) > 300 or v.get("lmid") or v.get("rc_arch") or str(v.get("chat")) != str(chat) or not v.get("mid"):
            continue
        r = _tg(base, "copyMessage", chat_id=chat, from_chat_id=v["chat"], message_id=v["mid"], disable_notification="true")
        try:
            v["lmid"] = r.json()["result"]["message_id"]
        except Exception:
            break
        n += 1
        __import__("time").sleep(1.5)
    _LMAP.clear()
    _LMAP.update({str(v["mid"]): v["lmid"] for v in (rs.get("vids") or {}).values() if v.get("lmid") and v.get("mid")})
    _dash_text(rs, len(((st or {}).get("testi") or {}).get("extra") or {}))  # kemas kini rekod (arkib, bersih jadual) dan senarai untuk pin
    dp = rs.get("diag_probe")
    if dp and dp.get("mid"):  # padam mesej ujian pautan selepas 25 minit
        if (datetime.now(MYT) - datetime.fromisoformat(dp["t"])).total_seconds() > 1500:
            _tg(base, "deleteMessage", chat_id=chat, message_id=dp["mid"])
            rs["diag_probe"] = {"done": True}
    elif not dp and _msg_link(chat, 1):
        ids = [("Pin RINGKASAN", (rs.get("dash") or {}).get("mid")), ("Video 366", 366), ("Video 271", 271), ("Video 189", 189), ("Video 140", 140), ("Video 132", 132)]
        lines = [f'{nm}: <a href="{_msg_link(chat, m)}">{m}</a>' for nm, m in ids if m]
        r = _tg(base, "sendMessage", chat_id=chat, parse_mode="HTML", disable_notification="true",
                text="🔎 UJI PAUTAN (sementara, hilang sendiri). Tekan satu-satu dan beritahu aku mana yang TAK jalan:\n" + "\n".join(lines))
        try:
            rs["diag_probe"] = {"mid": r.json()["result"]["message_id"], "t": datetime.now(MYT).isoformat()}
        except Exception:
            rs["diag_probe"] = {"done": True}
    kw = dict(parse_mode="HTML", disable_web_page_preview="true")
    for key, text in (("dash", _ringkas_text(rs)), ("dash2", _giliran_text(rs)), ("dash3", BANTUAN)):
        d = rs.setdefault(key, {})
        kbj = BANTUAN_KB if key == "dash3" else ""
        text = re.sub(r'<a href="([^"]+/(\d+))">\d+</a>', r'<a href="\1">\2</a>', text)
        mk = {"reply_markup": kbj} if kbj else {}
        sig = text + kbj
        if d.get("text") == sig and d.get("chat") == chat:
            continue
        if d.get("mid") and d.get("chat") == chat:
            resp = _tg(base, "editMessageText", chat_id=chat, message_id=d["mid"], text=text, **kw, **mk)
            if resp is not None and (resp.status_code < 300 or "not modified" in (resp.text or "")):
                d["text"] = sig
                continue
            # gagal sunting: buang mesej lama supaya tidak ada dua salinan
            _tg(base, "unpinChatMessage", chat_id=chat, message_id=d["mid"])
            _tg(base, "deleteMessage", chat_id=chat, message_id=d["mid"])
        resp = _tg(base, "sendMessage", chat_id=chat, text=text, disable_notification="true", **kw, **mk)
        try:
            mid = resp.json()["result"]["message_id"]
        except Exception:
            continue
        rs[key] = {"chat": chat, "mid": mid, "text": sig}
        _tg(base, "pinChatMessage", chat_id=chat, message_id=mid, disable_notification="true")


def _mark_done(base, rec):
    """Selepas media benar-benar disiar: tukar hashtag status kepada #DonePost dan gantikan butang (buang 'Batal jadual')."""
    chat, mid = rec.get("chat"), rec.get("mid")
    if not chat or not mid:
        return
    sid = rec.get("sid") or (int(mid) - 1)  # mesej status dihantar tepat sebelum media
    _tg(base, "editMessageText", chat_id=chat, message_id=sid, text="#DonePost")
    _tg(base, "editMessageReplyMarkup", chat_id=chat, message_id=mid,
        reply_markup=json.dumps(_after_keyboard({}, rec, "")))
    rec["fixed"] = True
    rec["status"] = "Approve"  # supaya _refresh_buttons tidak pasang semula butang lama


def _fix_delivered(rs, base):
    """Betulkan media yang sudah disiar tetapi masih tunjuk #Schedule / butang Batal jadual (maksimum 5 setiap larian)."""
    n = 0
    for v in list(rs.get("vids", {}).values()):
        if n >= 5:
            break
        if v.get("rc_only") or v.get("rc_arch"):  # video ulangan: tiada status / butang; jangan sunting mesej lain
            v["fixed"] = True
            continue
        if v.get("delivered") and not v.get("fixed"):
            _mark_done(base, v)
            n += 1


def _migrate_reminders(rs, base):
    """Satu kali: padam mesej peringatan lama (TikTok / YouTube / FB) dan pindahkan statusnya ke butang pada mesej media (maksimum 4 setiap larian)."""
    n = 0
    for v in list(rs.get("vids", {}).values()):
        if n >= 4:
            break
        if v.get("rem_mig") or not v.get("rem_ids") or not v.get("chat") or not v.get("mid"):
            continue
        for rid in v.get("rem_ids", []):
            _tg(base, "deleteMessage", chat_id=v["chat"], message_id=rid)
        v["rem_ids"] = []
        v["rem_mig"] = True
        _tg(base, "editMessageReplyMarkup", chat_id=v["chat"], message_id=v["mid"],
            reply_markup=json.dumps(_after_keyboard(rs, v, f"a{v['mid']}")))
        n += 1


def _fix_after_rows(rs, base):
    """Satu kali: video yang sudah disiar tetapi butang FB / TikTok / YouTube hilang (cth auto post): pasang semula (maksimum 4 setiap larian)."""
    n = 0
    for v in list(rs.get("vids", {}).values()):
        if n >= 4:
            break
        if v.get("kbrows") or not v.get("delivered") or not v.get("chat") or not v.get("mid"):
            continue
        if v.get("type", "Video") != "Video" or not any(v.get(k) == "Belum" for k in ("tt", "yt", "fb")):
            continue
        v["kbrows"] = True
        _tg(base, "editMessageReplyMarkup", chat_id=v["chat"], message_id=v["mid"],
            reply_markup=json.dumps(_after_keyboard(rs, v, f"a{v['mid']}")))
        n += 1


def _fix_sched_labels(rs, base):
    """Satu kali: buang '+ peringatan TikTok' daripada label butang media yang sudah dijadualkan."""
    for key, it in list(rs.get("pending", {}).items()):
        rec = rs.get("vids", {}).get(str(it.get("mid")))
        if not rec or rec.get("lblfix") or not it.get("chat") or not it.get("mid"):
            continue
        t = datetime.fromisoformat(it["due"]).astimezone(MYT)
        rows = [[{"text": _vlabel(rec, f"⏰ Dijadual {t:%d/%m %H:%M}"), "callback_data": "noop"}], [{"text": "❌ Batal jadual", "callback_data": "cx"}, {"text": "‼️ Post sekarang", "callback_data": "pn"}]]
        _tg(base, "editMessageReplyMarkup", chat_id=it["chat"], message_id=it["mid"], reply_markup=json.dumps({"inline_keyboard": rows}))
        rec["lblfix"] = True


_LEAK = re.compile(r"(?i)\b(?:wait|let me|let's|restate|carefully|hmm|actually|the title|title lines?|i think|i'll|i will|okay|looking at|note:|sure,|here is|here's|as an ai)\b")


def _leaky(t):
    """True jika teks mengandungi monolog / ayat Inggeris model yang tersasul (bukan caption atau tajuk sebenar)."""
    return bool(_LEAK.search(t or ""))


def _clean_title(t):
    """Buang ayat tambahan model yang tersasul (cth 'SIMPAN ANDA BERKABUS? Wait, let me ...')."""
    return re.split(r"(?i)\s*(?:\bwait\b|\blet me\b|\blet's\b|\bhmm\b|\bnote\b|\bactually\b|\bthe title\b|\bi think\b|\brestate\b)", t or "")[0].strip(" ,.-\"'")


def _caption_fallback(title):
    """Caption selamat tanpa AI: 'Amboi...' + tajuk bersih, perenggan pendek, akhir 'shukriee.com'."""
    t = _clean_title(title).strip()
    return (f"Amboi... {t.capitalize()}\n\n" if t else "Amboi... ada satu perkara ramai terlepas pandang.\n\n") + "Tengok video ini sampai habis, mungkin ada yang berguna untuk anda.\n\nshukriee.com"


def _safe_caption(text, title=""):
    """Caption yang akan disiar: jika ada monolog AI tersasul, ganti dengan caption selamat daripada tajuk bersih."""
    return _caption_fallback(title) if (_leaky(text) or not (text or "").strip()) else text


def _read_title(path):
    """Baca tajuk pada thumbnail video (0.1 saat pertama) guna Claude; kosong jika gagal."""
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return ""
    import base64
    import news
    data = base64.b64encode(open(path, "rb").read()).decode()
    mt = "image/png" if path.lower().endswith(".png") else "image/jpeg"
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=90,
                      headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                      json={"model": news.MODEL, "max_tokens": 120, "messages": [{"role": "user", "content": [
                          {"type": "image", "source": {"type": "base64", "media_type": mt, "data": data}},
                          {"type": "text", "text": "Ini bingkai pertama (thumbnail) sebuah video. Baca TAJUK besar yang tertulis di bahagian atas gambar. "
                                                   "Jika tajuk terdiri daripada beberapa baris, gabungkan jadi satu baris pendek mengikut susunan atas ke bawah (cth 'DUIT KITA BOCOR?'). "
                                                   "Abaikan 'shukriee.com' dan apa-apa teks kecil. Balas tajuk itu sahaja, tanpa tanda petik. Jika tiada tajuk tertulis, balas 'TIADA'."}]}]})
    import aiwatch
    aiwatch.check(r, "tajuk thumbnail")
    r.raise_for_status()
    t = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text").strip().splitlines()
    t = (t[0] if t else "").strip().strip('"')
    t = _clean_title(t)
    return "" if not t or _leaky(t) or t.upper().startswith("TIADA") else t[:80]


def _title_from_caption(cap):
    """Jalan terakhir: tajuk pendek huruf besar (maks 5 patah perkataan) daripada caption supaya tidak kosong."""
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key or not cap.strip():
        return ""
    import news
    import aiwatch
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=90,
                      headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                      json={"model": news.MODEL, "max_tokens": 60, "messages": [{"role": "user", "content":
                            "Berikan tajuk video yang sangat ringkas (3 hingga 5 patah perkataan, HURUF BESAR, tanpa tanda petik) berdasarkan caption ini. Balas tajuk sahaja.\n\n" + cap[:600]}]})
    aiwatch.check(r, "tajuk video")
    r.raise_for_status()
    t = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text").strip().splitlines()
    return (t[0].strip().strip('"') if t else "")[:60]


def _fill_titles(rs, base, token, owner):
    """Tambah tajuk (daripada thumbnail video) pada rekod yang akan dipaparkan dalam laporan pinned. Maksimum 3 setiap larian."""
    n = 0
    for v in list(rs.get("vids", {}).values()):
        if n >= 1:
            break
        if v.get("title_v") != 4:  # versi baharu: cuba semula hanya yang tajuknya masih kosong
            if not v.get("title"):
                v.pop("title", None)
                v.pop("title_tries", None)
            v["title_v"] = 4
        if v.get("title") is not None or v.get("type", "Video") != "Video" or not v.get("chat") or not v.get("mid"):
            continue
        if v.get("delivered") and v.get("tt") != "Belum" and v.get("yt") != "Belum" and v.get("fb") != "Belum":
            continue
        n += 1
        title = ""
        try:
            f = _tg(base, "forwardMessage", chat_id=owner, from_chat_id=v["chat"], message_id=v["mid"], disable_notification="true")
            m = f.json().get("result") if f is not None else None
            if not m:
                v["title_tries"] = v.get("title_tries", 0) + 1
                if v["title_tries"] >= 3:
                    v["title"] = ""
                continue
            _tg(base, "deleteMessage", chat_id=owner, message_id=m["message_id"])
            v["cap"] = (m.get("caption") or "")[:1000]
            vd = m.get("video") or m.get("animation") or {}
            import subprocess
            import shutil
            ff = shutil.which("ffmpeg")
            if not ff:
                import imageio_ffmpeg
                ff = imageio_ffmpeg.get_ffmpeg_exe()
            why = []
            if vd.get("file_id") and (vd.get("file_size") or 0) <= MAX_VIDEO:
                vpath = _fetch_file(base, token, vd["file_id"])
                for t in ("0.05", "0", "0.2", "0.4"):  # bingkai pertama ialah thumbnail bertajuk
                    frame = f"{vpath}.{t}.jpg"
                    subprocess.run([ff, "-y", "-v", "error", "-ss", t, "-i", vpath, "-frames:v", "1", "-vf", "scale=720:-2", frame], check=True, timeout=60)
                    title = _read_title(frame)
                    if title:
                        break
                    why.append(f"tiada tajuk @{t}s")
            else:
                why.append(f"video tiada/terlalu besar ({vd.get('file_size')})")
            th = vd.get("thumbnail") or vd.get("thumb") or {}
            if not title and th.get("file_id"):
                title = _read_title(_fetch_file(base, token, th["file_id"]))
                if not title:
                    why.append("thumbnail Telegram tiada tajuk")
            if not title:
                title = _title_from_caption(m.get("caption") or "")
                why.append("tajuk dijana daripada caption")
            if why:
                print(f"Tajuk mid={v['mid']}: " + "; ".join(why) + f" -> {title!r}")
        except Exception as e:
            print("Tajuk thumbnail gagal:", str(e)[:120])
            v["title_tries"] = v.get("title_tries", 0) + 1
            if v["title_tries"] < 3:
                continue
        v["title"] = title


YT_COPY_FROM = 232  # hanya video baharu (nombor mesej ini ke atas) dapat mesej salin YouTube


def _yt_fit(cap, title=""):
    """Caption YouTube tanpa AI: ayat sebenar daripada caption siaran, kurang 100 aksara (termasuk #Shorts jika muat)."""
    body = re.sub(r"(?im)^\s*shukriee\.com\s*$", "", (cap or "")).strip()
    body = re.sub(r"\s+", " ", body).replace("...", "\u2026")
    if not body:
        return (re.sub(r"\s+", " ", title or "").strip()[:84] + " #Shorts").strip()
    out = ""
    for sent in re.split(r'(?<=[.!?"])\s+', body):
        if out and len(out) + 1 + len(sent) > 90:
            break
        if not out and len(sent) > 90:
            cut = sent[:88]
            k = cut.rfind(",")
            cut = cut[:k] if k > 40 else cut[:cut.rfind(" ")]
            out = cut.rstrip(" ,.-\u2026") + "..."
            break
        out = (out + " " + sent).strip()
    out = out.replace("\u2026", "...")
    return out + (" #Shorts" if len(out) + 8 < 100 else "")


def _yt_caption(title, cap):
    """Satu caption YouTube Shorts kurang 100 aksara: ayat daripada caption siaran (Claude ringkaskan jika boleh, jika tidak potong ayat sebenar)."""
    fallback = _yt_fit(cap, title)
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key or not (cap or "").strip():
        return fallback
    try:
        import news
        import aiwatch
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=60,
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                          json={"model": news.MODEL, "max_tokens": 120, "messages": [{"role": "user", "content":
                                "Ringkaskan caption siaran ini jadi SATU atau DUA ayat caption YouTube Shorts, bahasa Melayu santai, guna perkataan asal caption sebanyak mungkin. Guna bahasa sopan dan manis (anda, saya; jangan kau atau aku). "
                                "WAJIB kurang 90 aksara (termasuk ruang). Mula dengan 'Amboi...' jika caption asal begitu. Jangan letak hashtag. "
                                "Satu baris, tanpa tanda petik, balas ayat itu sahaja.\n\n" + cap[:700]}]})
        aiwatch.check(r, "caption YouTube")
        r.raise_for_status()
        t = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text").strip().splitlines()
        t = re.sub(r"\s+", " ", (t[0] if t else "")).strip().strip('"')
        if t and len(t) < 90 and len(t) >= 30:
            return t + (" #Shorts" if len(t) + 8 < 100 else "")
        return fallback
    except Exception as e:
        print("Caption YouTube gagal:", str(e)[:100])
        return fallback


def _yt_copy(rs, base, owner):
    """Satu mesej YouTube untuk video baharu: hanya satu caption (kurang 100 aksara) dalam blok salin. Dipadam bila YouTube ditanda DonePost."""
    n = 0
    for v in list(rs.get("vids", {}).values()):
        if n >= 1:
            break
        if v.get("yt_copy_v") == 3 or not v.get("title") or v.get("type", "Video") != "Video" or not v.get("chat") or not v.get("mid"):
            continue
        old = v.get("yt_copy")
        if int(v["mid"]) < YT_COPY_FROM or v.get("yt") == "Done" or v.get("yt_skip") or old == -1:
            continue
        cap = v.get("cap")
        if cap is None:
            f = _tg(base, "forwardMessage", chat_id=owner, from_chat_id=v["chat"], message_id=v["mid"], disable_notification="true")
            m = f.json().get("result") if f is not None and f.status_code < 300 else None
            if not m:
                v["yt_copy"] = -1
                continue
            _tg(base, "deleteMessage", chat_id=owner, message_id=m["message_id"])
            cap = v["cap"] = (m.get("caption") or "")[:1000]
        text = f"<code>{html.escape(_yt_caption(v['title'], cap))}</code>"
        if old and old > 0:  # mesej format lama: ganti kandungan
            _tg(base, "editMessageText", chat_id=v["chat"], message_id=old, text=text, parse_mode="HTML")
        else:
            r = _tg(base, "sendMessage", chat_id=v["chat"], reply_to_message_id=v["mid"], text=text, parse_mode="HTML", disable_notification="true")
            v["yt_copy"] = _sent_id(r) or -1
        v["yt_copy_v"] = 3
        n += 1


def _drop_yt_copy(base, rec):
    mid = rec.get("yt_copy")
    if mid and mid > 0 and rec.get("chat"):
        _tg(base, "deleteMessage", chat_id=rec["chat"], message_id=mid)
        rec["yt_copy"] = -1


PIN_WORDS = r"(?:buang|siap|done|belum)"
PIN_PLAT = r"(?:tiktok|tt|youtube|yt|fb|facebook|semua)"
PIN_CMD = re.compile(rf"^(?:({PIN_WORDS})\s+(?:({PIN_PLAT})\s+)?([\d\s,]+?)|({PIN_WORDS})\s+([\d\s,]+?)\s*({PIN_PLAT}))\s*$", re.I)


_MULTI = re.compile(r"^(?:jadual\s+)?(?:all|tiktok|tt|youtube|yt|5|lima|semua)\s+\d+\s+\d{1,2}/\d", re.I)


_BUANG = re.compile(r"^(?:buang\s+(?:all|semua|tt|tiktok|yt|youtube|5|lima)\s+\d+|(?:all|semua|tt|tiktok|yt|youtube|5|lima)\s+buang\s+\d+)(?:\s+\d+)*\s*$", re.I)


def _multi_cmd(rs, m, base, owner=None):
    """Beberapa arahan dalam satu mesej (satu baris satu arahan): jadual (tt/yt/5/all) dan buang (buang all 495). Jalankan satu-satu,
    balas SATU mesej ringkas. Hanya jika SEMUA baris ialah arahan yang dikenali."""
    lines = [x.strip() for x in (m.get("text") or "").split("\n") if x.strip()]
    raw = list(lines)
    if not lines or not all(_MULTI.match(x) or _BUANG.match(x) for x in lines):
        return False
    if len(raw) < 2 and (_BUANG.match(raw[0]) or not re.match(r"(?i)^(?:jadual\s+)?all\b", raw[0])):
        return False
    real = globals()["_tg"]
    outs = []

    def _cap_to(buf):
        def _cap(b_, meth, **kw):
            if meth == "sendMessage":
                buf.append(kw.get("text") or "")
                return type("R", (), {"status_code": 200, "text": "{}", "json": lambda self: {"result": {"message_id": 0}}})()
            return real(b_, meth, **kw)
        return _cap
    for x0 in raw:  # satu baris asal = satu keputusan; 'all' dipecah kepada 5 / tt / yt lalu dirumus semula kepada satu baris
        ma = None if _BUANG.match(x0) else re.match(r"(?i)^(?:jadual\s+)?all\s+(\d+)\s+(.*)$", x0)
        subs = [f"{p_} {ma.group(1)} {ma.group(2)}" for p_ in ("5", "tt", "yt")] if ma else [x0]
        got = []
        globals()["_tg"] = _cap_to(got)
        try:
            for x in subs:
                mm = dict(m)
                mm["text"] = x
                _alias_nums(rs, mm)
                if _BUANG.match(x):
                    _buang_cmd(rs, mm, base, owner)
                else:
                    _zn_cmd(rs, mm, base)
        finally:
            globals()["_tg"] = real
        if ma and got and len(got) == 3 and all(g.startswith("✅") for g in got):
            outs.append(f"✅ Video {ma.group(1)}: semua 7 platform ditukar ke {ma.group(2).strip()}.")
        else:
            outs.append("\n".join(got) or "⚠️ Tiada perubahan.")
    real(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m.get("message_id"), text="\n".join(outs))
    return True


def _alias_nums(rs, m):
    """Nombor salinan (yang tertera di pin) diterima sebagai nombor video asal dalam arahan."""
    lm = {str(v["lmid"]): k for k, v in (rs.get("vids") or {}).items() if v.get("lmid")}
    t = (m.get("text") or "").split(" ")
    if lm:
        m["text"] = " ".join(lm.get(x, x) if i < 4 and x.isdigit() else x for i, x in enumerate(t))


_BG_PL = {"all": "all", "semua": "all", "tt": "tt", "tiktok": "tt", "yt": "yt", "youtube": "yt", "5": "5", "lima": "5"}


def _zn_drop(rs, rec, k):
    """Buang jadual TikTok (tt) / YouTube (yt) satu video, termasuk yang sudah dihantar ke Zernio (dipadam di sana juga).
    Pulangkan None jika berjaya, atau teks ralat jika Zernio enggan."""
    key = f"a{rec['mid']}"
    sk, ukey, flag = ZN_KEYS[k][0], ZN_KEYS[k][1], ZN_KEYS[k][2]
    sc = rs.get(sk, {}).get(key)
    if sc and sc.get("sent") and sc.get("zid") and not sc.get("rep"):
        try:
            zernio.delete_post(sc["zid"])
        except Exception as e:
            return f"{ZN_KEYS[k][4]}: Zernio tak benarkan padam ({str(e)[:80]})"
    if sc:
        u = set(rs.get(ukey, []))
        try:
            u.discard(datetime.fromisoformat(sc["at"]).astimezone(MYT).date().isoformat())
        except Exception:
            pass
        rs[ukey] = sorted(u)
        rs[sk].pop(key, None)
        it = rs.get("zn", {}).get(key)
        if it:
            it.get("plats", {}).pop(k, None)
            if not it.get("plats"):
                rs["zn"].pop(key, None)
    rec["zn_" + k] = False
    rec[flag] = True
    if rec.get(k) in ("Belum", "Done") or rec.get("delivered"):
        rec[k] = "Done"
    return None


def _buang_cmd(rs, m, base, owner):
    """Taip dalam MEDIA APPROVAL: 'buang all 482' (semua platform, video dipadam), 'buang 5 482' (5 platform sahaja),
    'buang tt 482' (TikTok), 'buang yt 482' (YouTube). Susunan kata bebas ('all buang 482' pun boleh)."""
    toks = re.split(r"[\s,]+", (m.get("text") or "").strip().lower())
    if len(toks) < 3 or "buang" not in toks[:2]:
        return False
    toks = [t for t in toks if t != "buang"]
    digs = [t for t in toks if t.isdigit()]
    words = [t for t in toks if not t.isdigit()]
    if any(w not in _BG_PL for w in words) or len(words) > 1:
        return False
    if words:
        pl = _BG_PL[words[0]]
        mids = digs
    elif len(digs) >= 2 and digs[0] == "5":
        pl, mids = "5", digs[1:]
    else:
        return False
    if not mids:
        return False
    chat, vids = m["chat"]["id"], rs.setdefault("vids", {})
    if any((vids.get(n) or {}).get("rc_only") for n in mids):
        return False  # video lama tambahan: guna arahan sedia ada (ulang buang)
    pend, done = rs.setdefault("pending", {}), rs.setdefault("cbdone", [])
    out = []
    for n in mids:
        v = vids.get(n)
        if not v or not v.get("mid") or str(v.get("chat")) != str(chat):
            out.append(f"⚠️ Video {n} tak jumpa.")
            continue
        mid, key = v["mid"], f"a{v['mid']}"
        shown = v.get("lmid") or n
        errs = []
        if pl in ("all", "tt") and v.get("type", "Video") == "Video":
            errs.append(_zn_drop(rs, v, "tt"))
        if pl in ("all", "yt") and v.get("type", "Video") == "Video":
            _drop_yt_copy(base, v)
            errs.append(_zn_drop(rs, v, "yt"))
        errs = [e for e in errs if e]
        if errs:
            out.append(f"⚠️ Video {shown} tak dibuang: " + "; ".join(errs))
            continue
        if pl in ("all", "5"):
            if mid in done:
                done.remove(mid)
            had = pend.pop(key, None)
            for rid in v.pop("rem_ids", []):
                _tg(base, "deleteMessage", chat_id=chat, message_id=rid)
            _unreport(base, owner, v)
        if pl == "all":
            _zn_purge(rs, mid)
            if v.get("sid"):
                _tg(base, "deleteMessage", chat_id=chat, message_id=v["sid"])
            _tg(base, "deleteMessage", chat_id=chat, message_id=mid)
            vids.pop(n, None)
            out.append(f"✅ Video {shown} dibuang: semua jadual (5 platform, TikTok, YouTube) dibatalkan dan video dipadam.")
            continue
        if pl == "5":
            v["status"] = "BelumPost"
            v.pop("due", None)
            v["noauto"] = True
            for f_ in ("rem_sent",):
                v.pop(f_, None)
            if v.get("sid"):
                _tg(base, "editMessageText", chat_id=chat, message_id=v["sid"], text="#BelumPost")
            taken = {datetime.fromisoformat(p["due"]).astimezone(MYT).strftime("%Y-%m-%d %H:%M") for k_, p in pend.items() if k_ != key}
            kind = "video" if v.get("type", "Video") == "Video" else "other"
            _tg(base, "editMessageReplyMarkup", chat_id=chat, message_id=mid, reply_markup=json.dumps(approval_keyboard("main", kind, taken, rs, key)))
            out.append(f"✅ Video {shown}: jadual 5 platform dibatalkan (video kekal, tak akan dijadual semula)." if had else f"ℹ️ Video {shown}: tiada jadual 5 platform untuk dibatalkan.")
            continue
        kb = _after_keyboard(rs, v, key) if any(v.get(k_) in ("Belum", "Done") for k_ in ("tt", "yt", "fb")) \
            else approval_keyboard("main", "video", (), rs, key)
        _tg(base, "editMessageReplyMarkup", chat_id=chat, message_id=mid, reply_markup=json.dumps(kb))
        out.append(f"✅ Video {shown}: dibuang daripada {'TikTok' if pl == 'tt' else 'YouTube'} (jadual dibatalkan, termasuk di Zernio).")
    _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text="\n".join(out))
    return True


def _pin_cmd(rs, m, base):
    """Arahan taip dalam MEDIA APPROVAL untuk edit senarai pin: 'buang 150 tiktok' (tanda sudah post), 'belum 150 youtube' (kembali belum). Nombor = hujung link video dalam pin. Mesej arahan dipadam."""
    toks = re.split(r"[\s,]+", (m.get("text") or "").strip().lower())
    if len(toks) < 2 or not re.fullmatch(PIN_WORDS, toks[0]):
        return False
    pm = {"tiktok": "tt", "tt": "tt", "youtube": "yt", "yt": "yt", "fb": "fb", "facebook": "fb", "semua": "all"}
    nums, kk = [], []
    for t in toks[1:]:
        if t.isdigit():
            nums.append(t)
        elif t in pm:
            kk += ["tt", "yt", "fb"] if pm[t] == "all" else [pm[t]]
        else:
            return False
    if not nums:
        return False
    cmd = toks[0]
    keys = [k for k in ("tt", "yt", "fb") if k in kk] or ["tt", "yt", "fb"]
    plat = " + ".join({"tt": "TikTok", "yt": "YouTube", "fb": "FB"}[k] for k in keys)
    chat, vids, bad = m["chat"]["id"], rs.setdefault("vids", {}), []
    nd = cmd != "belum"
    removed = []
    for n in nums:
        v = vids.get(n)
        if not v or v.get("type", "Video") != "Video":
            bad.append(n)
            continue
        if v.get("rc_only") and nd:  # video lama tambahan (🆕): tiada dalam pin, 'buang' = keluarkan terus daripada senarai ulangan
            _rc_remove(rs, n)
            removed.append(n)
            continue
        if "yt" in keys and nd:
            _drop_yt_copy(base, v)
        if nd:
            _zn_unset(rs, v, tuple(k for k in keys if k in ("tt", "yt")), restore=False)
        for k in keys:
            flag = {"tt": "tt_skip", "yt": "yt_skip", "fb": "fb_skip"}[k]
            v[flag] = nd
            if v.get(k) in ("Belum", "Done") or v.get("delivered"):
                v[k] = "Done" if nd else "Belum"
        if nd:
            v["done_at"] = _now().isoformat()
        if v.get("chat") and v.get("mid"):
            key = f"a{v['mid']}"
            kb = _after_keyboard(rs, v, key) if any(v.get(k) in ("Belum", "Done") for k in ("tt", "yt", "fb")) \
                else approval_keyboard("main", "video", (), rs, key)
            _tg(base, "editMessageReplyMarkup", chat_id=v["chat"], message_id=v["mid"], reply_markup=json.dumps(kb))
    if removed:
        _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"],
            text=f"✅ Video {', '.join(removed)} (video lama tambahan) dibuang daripada senarai ulangan. Tak akan diulang lagi. Boleh hantar semula (taip: ulang mula).")
    good = [n for n in nums if n not in bad and n not in removed]
    if good:
        _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"],
            text=f"✅ Video {', '.join(str(((rs.get('vids') or {}).get(g) or {}).get('lmid') or g) for g in good)}: {plat} ditanda " + ("sudah siap (keluar daripada senarai)." if nd else "belum siap (masuk semula senarai)."))
    if bad:
        _tg(base, "sendMessage", chat_id=chat, reply_to_message_id=m["message_id"], text="⚠️ Nombor video tak jumpa: " + ", ".join(bad))
    return True


def _refresh_buttons(rs, base):
    """Butang Schedule pada media yang belum diputuskan mesti sentiasa tunjuk slot terkini (bukan tarikh lama semasa media dihantar).
    Semak setiap larian; hanya edit mesej bila label berubah (maksimum 8 sehari-larian)."""
    pend, cbdone, n = rs.get("pending", {}), set(rs.get("cbdone", [])), 0
    for v in list(rs.get("vids", {}).values()):
        if n >= 8:
            break
        if v.get("status") != "BelumPost" or v.get("delivered") or not v.get("chat") or not v.get("mid"):
            continue
        key = f"a{v['mid']}"
        if key in pend or v["mid"] in cbdone:
            continue
        try:
            lbl = sched_label(rs, key)
        except Exception:
            continue
        if v.get("lbl") == lbl:
            continue
        v["lbl"] = lbl
        kind = "video" if v.get("type", "Video") == "Video" else "other"
        taken = {datetime.fromisoformat(p["due"]).astimezone(MYT).strftime("%Y-%m-%d %H:%M") for k, p in pend.items() if k != key}
        _tg(base, "editMessageReplyMarkup", chat_id=v["chat"], message_id=v["mid"],
            reply_markup=json.dumps(approval_keyboard("main", kind, taken, rs, key)))
        n += 1


def run(st, notify=print, poll=0):
    token, owner = os.getenv("TELEGRAM_BOT_TOKEN"), str(os.getenv("TELEGRAM_CHAT_ID", ""))
    if not token or not owner or not whapi.enabled():
        return 0
    base = f"https://api.telegram.org/bot{token}"
    first = "relay" not in st
    rs = st.setdefault("relay", {"offset": 0})
    r = _retry(lambda: requests.get(f"{base}/getUpdates", params={"offset": rs["offset"], "timeout": poll,
                     "allowed_updates": '["message","channel_post","callback_query"]'}, timeout=(10, 60 + poll)))
    r.raise_for_status()
    if first:  # larian pertama: abaikan mesej lama, mula dari sekarang (elak siar mesej lama ke saluran awam)
        ups = r.json().get("result", [])
        rs["offset"] = (ups[-1]["update_id"] + 1) if ups else 0
        print("Relay: titik mula ditetapkan.")
        return 0
    done = 0
    clicked = False
    tg_channel = os.getenv("TELEGRAM_CHANNEL", "").strip()
    for u in r.json().get("result", []):
        uid = u["update_id"]
        for x in (u.get("message"), u.get("channel_post"), (u.get("callback_query") or {}).get("message")):
            for k in ("caption", "text"):
                if x and x.get(k):
                    x[k] = _bare(x[k])
        if "callback_query" in u:  # butang kelulusan video
            clicked = True
            try:
                _handle_callback(rs, u["callback_query"], owner, base, notify)
            except Exception as e:
                notify(f"⚠️ Gagal proses butang kelulusan: {e}")
            rs["offset"] = uid + 1
            continue
        m = u.get("channel_post") or u.get("message")
        if not m:
            rs["offset"] = uid + 1
            continue
        from_channel = "channel_post" in u
        # Daftar chat khas video: pemilik taip /video dalam kumpulan peribadi yang ada bot; video kelulusan dihantar ke situ
        # Kumpulan BOT SHUKRI (laporan sosmed, alert komen, jadual, ralat): pemilik taip /bot dalam kumpulan itu
        if not from_channel and m.get("migrate_to_chat_id") and m["chat"]["id"] == rs.get("bot_group"):
            rs["bot_group"] = m["migrate_to_chat_id"]  # kumpulan dinaik taraf oleh Telegram: ID bertukar
        if not from_channel and (m.get("text") or "").strip().lower().split("@")[0] in ("/bot", "/botshukri") \
                and str(m.get("from", {}).get("id")) == owner and str(m["chat"]["id"]) != owner and m["chat"]["id"] != rs.get("video_chat"):
            rs["offset"] = uid + 1
            kumpulan.daftar(st, rs, m["chat"]["id"], base, owner)
            continue
        if not from_channel and m["chat"]["id"] == rs.get("bot_group") and str(m.get("from", {}).get("id")) == owner:
            import stok_semak  # BOT SHUKRI: 'buang 3 7' / 'pulih 3' untuk gambar stok overlay
            balas = stok_semak.arahan(m.get("text"))
            if balas:
                rs["offset"] = uid + 1
                _tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"], text=balas)
                continue
        if not from_channel and (m.get("text") or "").strip().lower().split("@")[0] in ("/video", "/video_chat") \
                and str(m.get("from", {}).get("id")) == owner and str(m["chat"]["id"]) != owner:
            rs["video_chat"] = m["chat"]["id"]
            rs["offset"] = uid + 1
            _tg(base, "sendMessage", chat_id=m["chat"]["id"], text="✅ Chat ini didaftarkan untuk video kelulusan. Video siap edit akan sampai di sini dengan butang; hanya selepas tekan butang baru masuk ke channel dan platform lain.")
            continue
        if not from_channel and rs.get("video_chat") and m["chat"]["id"] == rs["video_chat"]:  # kumpulan MEDIA APPROVAL
            rs["offset"] = uid + 1
            import pratonton  # arahan pratonton carousel / mesej bergambar: jangan sesekali jadi posting baharu
            if str(m.get("from", {}).get("id")) == owner and pratonton.mesej(rs, m, base, _tg):
                continue
            if str(m.get("from", {}).get("id")) == owner and m.get("photo") and "#testimoni" in (m.get("caption") or "").lower():
                # testimoni baharu: simpan untuk kitaran testimoni (tiada butang kelulusan)
                cap = re.sub(r"(?i)#testimoni\w*", "", m.get("caption") or "").strip()
                ex = st.setdefault("testi", {"used": []}).setdefault("extra", {})[str(m["message_id"])] = {"file_id": m["photo"][-1]["file_id"], "text": cap, "chat": m["chat"]["id"]}
                resp = _tg(base, "sendMessage", chat_id=m["chat"]["id"], reply_to_message_id=m["message_id"], text="✅ Testimoni disimpan. Akan masuk kitaran testimoni (tarikh dibuang automatik).")
                try:
                    ex["rep"] = resp.json()["result"]["message_id"]
                except Exception:
                    pass
            elif str(m.get("from", {}).get("id")) == owner and _vid_obj(m) and _rc_wanted(rs, m):
                try:
                    _rc_intake(rs, m, base, notify)
                except Exception as e:
                    notify(f"⚠️ Gagal masukkan video ke ulangan: {str(e)[:200]}")
            elif str(m.get("from", {}).get("id")) == owner and _ov_terus(m) and _ov_mesej(rs, m, base, notify):
                pass
            elif str(m.get("from", {}).get("id")) == owner and _multi_cmd(rs, m, base, owner):
                pass
            elif str(m.get("from", {}).get("id")) == owner and (_alias_nums(rs, m) or True) and (_buang_cmd(rs, m, base, owner) or _pin_cmd(rs, m, base) or _depan_cmd(rs, m, base) or _zn_cmd(rs, m, base) or _rc_cmd(rs, m, base, owner)):
                pass  # arahan kemas kini pin (cth "buang 150 tiktok")
            elif str(m.get("from", {}).get("id")) == owner and _ov_mesej(rs, m, base, notify):
                pass  # ayat ringkas selepas tekan "Ubah ayat" overlay
            elif str(m.get("from", {}).get("id")) == owner and pratonton.lain(rs, m, base, _tg):
                pass  # balasan pada gambar pratonton, atau "caption:"/"ayat:" tanpa REPLY
            elif str(m.get("from", {}).get("id")) == owner:
                try:
                    _media_to_approval(rs, m, base, notify)
                except Exception as e:
                    notify(f"⚠️ Gagal proses video dalam kumpulan kelulusan: {e}")
            continue
        if from_channel:
            uname = "@" + (m["chat"].get("username") or "")
            if tg_channel and uname.lower() != tg_channel.lower():
                rs["offset"] = uid + 1
                continue
        elif str(m["chat"]["id"]) != owner:  # hanya pemilik boleh guna chat peribadi
            rs["offset"] = uid + 1
            continue
        if not from_channel:  # balasan "ubah ayat" video overlay: jangan sesekali disiarkan
            try:
                import overlay_cmd, pratonton
                if pratonton.mesej(rs, m, base, _tg) or overlay_cmd.mesej(rs, m, base, _tg) or pratonton.lain(rs, m, base, _tg):
                    rs["offset"] = uid + 1
                    continue
            except Exception as e:
                notify(f"⚠️ Gagal proses ubah video overlay: {str(e)[:150]}")
                rs["offset"] = uid + 1
                continue
        text = (m.get("caption") or m.get("text") or "").strip()
        vid = m.get("video")
        if text.startswith("/") or (not text and not m.get("photo") and not vid):  # arahan / jenis tidak disokong
            rs["offset"] = uid + 1
            continue
        if vid and (vid.get("file_size") or 0) > MAX_VIDEO:  # terlalu besar untuk bot: beritahu, jangan senyap
            rs["offset"], rs["tries"] = uid + 1, 0
            notify(f"⚠️ Video {vid['file_size'] / 1048576:.0f} MB melebihi had 20 MB bot Telegram, tidak disalin. Sila post manual di WhatsApp dan Facebook.")
            continue
        gid = m.get("media_group_id")
        if gid and m.get("photo"):  # album: kumpul semua gambar, hantar sebagai satu hantaran
            a = rs.setdefault("albums", {}).setdefault(str(gid), {"photos": [], "text": "", "from_channel": from_channel, "last": _now().isoformat()})
            a["photos"].append(m["photo"][-1]["file_id"])
            if text and not a["text"]:
                a["text"] = text
            a["last"] = _now().isoformat()
            rs["offset"], rs["tries"] = uid + 1, 0
            continue
        try:
            dest = _deliver(st, rs, uid, text, vid, m.get("photo"), from_channel, notify, base, token, tg_channel)
            rs["offset"], rs["tries"] = uid + 1, 0
            try:
                _tg_html(base, os.getenv("TELEGRAM_CHAT_ID", ""), _tpl_post(rs, "POSTING MANUAL SUDAH DISIAR", (dest + ", Telegram Channel (kau post sendiri)") if from_channel else dest, tg_channel, uid))
            except Exception:
                notify(f"✅ Posting manual disalin ke {dest}.")
            done += 1
        except Exception as e:
            # JANGAN majukan offset: cuba lagi pada larian seterusnya (maksimum 5 kali, lalu dilangkau)
            rs["tries"] = rs.get("tries", 0) + 1
            if rs["tries"] >= 5:
                rs["offset"], rs["tries"] = uid + 1, 0
                notify(f"⚠️ Posting manual gagal disalin selepas 5 percubaan, dilangkau: {e}")
            elif rs["tries"] == 1:
                notify(f"⚠️ Gagal salin posting manual (akan dicuba lagi): {e}")
            break
    try:
        done += _flush_albums(st, rs, notify, base, token, tg_channel)
    except Exception as e:
        notify(f"⚠️ Gagal proses album: {e}")
    done += _process_pending(st, rs, base, token, tg_channel, notify)
    try:
        if not rs.get("fix_wa694"):  # satu kali (diminta Shukri 1 Jan 2027): video 694 tidak sampai ke WhatsApp
            rs["fix_wa694"] = True
            r694 = (rs.get("vids") or {}).get("694") or {}
            if r694.get("fid") and (r694.get("rep5") or {}).get("wa") == "fail":
                rs.setdefault("redo", {})["wa694"] = {"vid": {"file_id": r694["fid"], "file_size": int(r694.get("fsize") or 0)}, "mid": "694",
                                                      "text": strip_tag(r694.get("capf") or ""), "plats": ["wa"], "tries": 0, "due": _now().isoformat()}
        _process_redo(st, rs, base, token, notify)
    except Exception as e:
        notify(f"⚠️ Gagal cuba semula Threads/Instagram: {e}")
    try:
        _process_zn(rs, base, token, notify)
    except Exception as e:
        notify(f"⚠️ Zernio: ralat tidak dijangka: {str(e)[:200]}")
    try:
        _sanitize_vids(rs, notify)
    except Exception as e:
        print("Bersih caption gagal:", e)
    try:
        _process_rc7(st, rs, base, token, owner, notify)
    except Exception as e:
        notify(f"⚠️ Ulangan harian gagal: {str(e)[:200]}")
    try:
        _process_rc7(st, rs, base, token, owner, notify, tag="rc8", hour=_rc8_hm()[0], minute=_rc8_hm()[1], gate=False, plats_all=RC8_PLATS, start_default="2026-12-22", start_fixed="2026-12-22")
    except Exception as e:
        notify(f"⚠️ Ulangan 19:39 gagal: {str(e)[:200]}")
    try:
        _isi_slot(st, rs, base, token, owner, notify)
    except Exception as e:
        notify(f"⚠️ Isi slot kosong gagal: {str(e)[:200]}")
    try:
        import siri  # siri video berjadual 20:45 (data/siri.json)
        siri.run(st, rs, base, token, owner, notify)
    except Exception as e:
        notify(f"⚠️ Siri video gagal: {str(e)[:200]}")
    try:
        _sweep_deleted(rs, base, owner, notify, st)
    except Exception as e:
        print("Sweep padam gagal:", e)
    if clicked:  # klik butang: kemas kini pin serta-merta, sebelum kerja lain
        try:
            _sync_schedule(rs, base, owner, st)
        except Exception as e:
            print("Laporan jadual gagal:", e)
    last_m = rs.get("maint_at")
    if not clicked and last_m and (_now() - datetime.fromisoformat(last_m)).total_seconds() < 20:
        return done  # kerja kemas-kini berat cukup setiap 20 saat (pin sudah disegerakkan selepas klik)
    rs["maint_at"] = _now().isoformat()
    try:  # kerja kemas-kini diletak selepas butang dijawab supaya klik tidak menunggu
        for fn in (_auto_schedule, _tema_anjak, _pindah_manual, lambda a, b, c, d: _zn_compact(a, d), _zn_sync, _zn_recycle, lambda a, b, c, d: _zn_report(a, d, b), lambda a, b, c, d: _zn_fixthumb(a, b, d)):  # video baharu terus dijadual; masuk giliran Zernio
            try:
                fn(rs, base, owner, notify)
            except Exception as e:
                notify(f"⚠️ {fn.__name__} gagal: {str(e)[:200]}")
        _fix_delivered(rs, base)
        _refresh_buttons(rs, base)
        _fix_sched_labels(rs, base)
        _migrate_reminders(rs, base)
        _fix_after_rows(rs, base)
        _fill_titles(rs, base, token, owner)
        _yt_copy(rs, base, owner)
        try:
            import jenis_tanya
            jenis_tanya.tanya(rs, base, _tg)
        except Exception as e:
            notify(f"⚠️ Soalan jenis video gagal: {str(e)[:150]}")
    except Exception as e:
        print("Kemas kini butang gagal:", e)
    try:
        _sync_schedule(rs, base, owner, st)
    except Exception as e:
        print("Laporan jadual gagal:", e)
    return done
