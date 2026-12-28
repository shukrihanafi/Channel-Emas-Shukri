"""Siri video berjadual (cth 'Di Sebalik Emas'): satu episod sehari jam 20:45 ke Facebook Page, Threads, Instagram, TikTok, YouTube.
Sengaja TIDAK ke Telegram Channel atau WhatsApp Channel (Shukri 29 Dis 2026).
Dalam MEDIA APPROVAL setiap episod ada butang seperti video biasa (rekod rs['vids'], siri=<ep>): Batal jadual, Post sekarang,
dan FB Personal / TikTok / YouTube. TikTok/YouTube yang ditanda DonePost TIDAK dipost bot (tiada post dua kali).
data/siri.json: [{ep, date, title, caption, file_id}]; diisi oleh siri_masuk.py. Kemajuan disimpan dalam state relay['siri'].
Berhenti/tangguh: buang item dari data/siri.json."""
import json, os
from datetime import datetime, timedelta, timezone

import relay
import tag
import fb
import zernio

FAIL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "siri.json")
JAM, MINIT = 20, 45
PLATS = (("fb", "Facebook Page"), ("th", "Threads"), ("ig", "Instagram"), ("tt", "TikTok"), ("yt", "YouTube"))


def _siar(st, p, item, path):
    text = item["caption"]
    if p == "fb":
        if not fb.enabled():
            raise RuntimeError("Facebook tidak diaktifkan")
        fb.post(text, video_path=path)
    elif p in ("th", "ig"):
        import threads, instagram
        if not (threads if p == "th" else instagram).enabled():
            raise RuntimeError("tidak diaktifkan")
        relay._post_social(st, p, text, path, True)
    else:
        if not zernio.enabled():
            raise RuntimeError("Zernio tidak diaktifkan")
        acc = zernio.accounts()
        cover = zernio.cover_retry(path)
        url = zernio.upload(path)
        at = (relay._now() + timedelta(minutes=3)).isoformat()
        if p == "tt":
            if not cover:  # kulit TikTok tidak boleh ditukar selepas siar
                raise RuntimeError("gambar thumbnail tak dapat diambil")
            zernio.tiktok_schedule(acc["tiktok"], url, text, at, cover_url=cover)
        else:
            zernio.youtube_schedule(acc["youtube"], url, item["title"], text, at, cover_url=cover)


def _due(item):
    d = datetime.fromisoformat(item["date"])
    return d.replace(hour=JAM, minute=MINIT, tzinfo=relay.MYT)


def papan(rec):
    """Butang pada video siri dalam MEDIA APPROVAL."""
    t = datetime.fromisoformat(rec["due"]).astimezone(relay.MYT)
    b = lambda text, cb: {"text": text, "callback_data": cb}
    if rec.get("delivered"):
        rows = [[b(relay._vlabel(rec, "✅ " + (rec.get("siri_siap") or "Sudah disiar")), "noop")]]
    elif rec["status"] == "Batal":
        rows = [[b("❌ Jadual dibatalkan", "noop")], [b(f"⏰ Jadualkan semula {t:%d/%m %H:%M}", "sn"), b("‼️ Post sekarang", "pn")]]
    elif rec.get("sekarang"):
        rows = [[b(relay._vlabel(rec, "✅ Post sekarang: sedang dihantar"), "noop")]]
    else:
        rows = [[b(relay._vlabel(rec, f"⏰ Dijadual {t:%d/%m %H:%M}"), "noop")], [b("❌ Batal jadual", "cx"), b("‼️ Post sekarang", "pn")]]
    for k, _, cb, name, ic in relay.PLATS:
        if rec.get(k) == "Done":
            txt = f"✅ {name}: DonePost"
        elif k == "fb" or rec.get("delivered"):
            txt = f"⏳ {name}: Belum post"
        else:
            txt = f"{ic} {name}: auto 8:45 malam"
        rows.append([b(txt, cb)])
    return {"inline_keyboard": rows}


def tekan(rs, cb, rec, base):
    data, msg = cb.get("data", ""), "Sudah diproses."
    k = {"fbp": "fb", "tkp": "tt", "ytp": "yt"}.get(data)
    if k:
        done = rec.get(k) != "Done"
        rec[k] = "Done" if done else ("Belum" if k == "fb" or rec.get("delivered") else None)
        rec["done_at"] = relay._now().isoformat() if done else None
        msg = "Ditanda: sudah post ✅" if done else "Tanda dibuang"
    elif not rec.get("delivered") and data == "cx":
        rec["status"], msg = "Batal", "Jadual dibatalkan."
        rec["norecycle"] = True
        rec.pop("sekarang", None)
    elif not rec.get("delivered") and data == "sn":
        if datetime.fromisoformat(rec["due"]) > relay._now():
            rec["status"], msg = "Schedule", "Dijadualkan semula."
            rec.pop("norecycle", None)
        else:
            msg = "Masa itu sudah lalu. Tekan Post sekarang."
    elif not rec.get("delivered") and data == "pn":
        rec["status"], rec["sekarang"], msg = "Schedule", True, "Akan dihantar sekarang."
        rec.pop("norecycle", None)
    relay._tg(base, "answerCallbackQuery", callback_query_id=cb["id"], text=msg)
    relay._tg(base, "editMessageReplyMarkup", chat_id=rec["chat"], message_id=rec["mid"], reply_markup=json.dumps(papan(rec)))
    relay.CHECKPOINT()


def _daftar(rs, base, items, cur_all):
    """Sekali sahaja setiap episod: jadikan mesej MEDIA APPROVAL seperti video biasa."""
    chat, vids = rs.get("video_chat"), rs.setdefault("vids", {})
    for x in items:
        cur = cur_all.setdefault(str(x["ep"]), {"done": [], "tries": 0})
        if cur.get("reg") or not chat or not x.get("mid"):
            continue
        cap = tag.kapsyen_fb(x["caption"])
        rec = {"chat": chat, "mid": x["mid"], "sid": x["sid"], "type": "Video", "status": "Schedule",
               "due": _due(x).astimezone(timezone.utc).isoformat(), "title": x["title"].upper(), "title_v": 4,
               "fid": x["file_id"], "capf": x["caption"], "siri": x["ep"], "fb": "Belum", "tt": None, "yt": None,
               # kekang automasi lain supaya tidak post kali kedua
               "tt_skip": True, "yt_skip": True, "zn_tt": "siri", "zn_yt": "siri", "noauto": True, "fixed": True}
        relay._tg(base, "editMessageText", chat_id=chat, message_id=x["sid"], text="#Schedule")
        r = relay._tg(base, "editMessageCaption", chat_id=chat, message_id=x["mid"], caption=cap, reply_markup=json.dumps(papan(rec)))
        if r is not None and r.status_code == 200:
            vids[str(x["mid"])] = rec
            cur["reg"] = True
            relay.CHECKPOINT()


def run(st, rs, base, token, owner, notify):
    if not os.path.exists(FAIL):
        return
    items = json.load(open(FAIL, encoding="utf-8"))
    cur_all = rs.setdefault("siri", {})
    _daftar(rs, base, items, cur_all)
    for x in items:  # Shukri 29 Dis: semua episod masuk kitaran ulangan (rekod lama sekali sahaja)
        rec, cur = rs.get("vids", {}).get(str(x.get("mid"))), cur_all.get(str(x["ep"]), {})
        if rec and rec.get("siri") and not cur.get("rc"):
            if rec.get("status") != "Batal":
                rec.pop("norecycle", None)
            cur["rc"] = True
    for item in items:
        _satu(st, rs, base, token, owner, notify, item, cur_all.setdefault(str(item["ep"]), {"done": [], "tries": 0}))


def _satu(st, rs, base, token, owner, notify, item, cur):
    now = relay._now().astimezone(relay.MYT)
    slot = _due(item)
    rec = rs.get("vids", {}).get(str(item.get("mid")))
    if cur.get("reg") and not rec:  # Shukri padam video dalam MEDIA APPROVAL = batal
        return
    mula = bool(rec and rec.get("sekarang"))
    if not mula and (now < slot or (rec and rec.get("status") == "Batal")):
        return
    if not mula and not cur["tries"] and not cur["done"] and now > slot + timedelta(hours=3):
        if not cur.get("giveup") and now < slot + timedelta(days=1):
            cur["giveup"] = True
            notify(f"⚠️ Siri: episod {item['ep']} terlepas masa 8:45 malam, tidak disiar. Sila beritahu Claude.")
        return
    skip = [p for p in ("tt", "yt") if rec and rec.get(p) == "Done" and p not in cur["done"]]
    todo = [(p, n) for p, n in PLATS if p not in cur["done"] and p not in skip]
    if cur.get("giveup") or cur.get("siap") or (cur.get("next") and now < datetime.fromisoformat(cur["next"])):
        return
    errs = []
    try:
        path = relay._fetch_file(base, token, item["file_id"]) if todo else None
    except Exception as e:
        path, errs = None, [f"video tak dapat diambil: {str(e)[:120]}"]
    for p, nm in todo if path else []:
        try:
            _siar(st, p, item, path)
            cur["done"].append(p)
            relay.CHECKPOINT()
        except Exception as e:
            errs.append(f"{nm}: {str(e)[:120]}")
    siap = [n for p, n in PLATS if p in cur["done"]]
    if errs:
        cur["tries"] += 1
        cur["next"] = (relay._now() + timedelta(minutes=10)).isoformat()
        if cur["tries"] == 1:
            notify(f"⚠️ Siri episod {item['ep']}: ada yang gagal, bot cuba lagi dalam 10 minit. " + " | ".join(errs))
        if cur["tries"] < 3:
            return
        cur["giveup"] = True
        notify(f"⚠️ Siri episod {item['ep']} gagal selepas 3 percubaan (siap: {', '.join(siap) or 'tiada'}). " + " | ".join(errs))
    else:
        cur["siap"] = True
        L = [f"🎬 <b>EPISOD {item['ep']} SUDAH DISIAR</b>", item["title"], "━━━━━━━━━━━━━━"]
        L += [f"{i}. ✅ {n}" for i, n in enumerate(siap, 1)] + ["━━━━━━━━━━━━━━", "FB Personal: post sendiri (caption /fbs dalam MEDIA APPROVAL)"]
        try:
            relay._tg_html(base, owner, "\n".join(L))
        except Exception:
            notify(f"✅ Siri episod {item['ep']} sudah disiar.")
    if rec:
        short = {"fb": "FB", "th": "Threads", "ig": "IG", "tt": "TikTok", "yt": "YouTube"}
        rec["delivered"], rec["status"] = True, "Approve"
        rec.pop("sekarang", None)
        rec["siri_siap"] = "Disiar: " + (" · ".join(short[p] for p, _ in PLATS if p in cur["done"]) or "tiada")
        for p in ("tt", "yt"):
            rec[p] = "Done" if p in cur["done"] or rec.get(p) == "Done" else "Belum"
        relay._tg(base, "editMessageText", chat_id=rec["chat"], message_id=rec["sid"], text="#DonePost")
        relay._tg(base, "editMessageReplyMarkup", chat_id=rec["chat"], message_id=rec["mid"], reply_markup=json.dumps(papan(rec)))
    relay.CHECKPOINT()
