"""Siri video berjadual (cth 'Di Sebalik Emas'): satu episod sehari jam 20:45 ke Facebook Page, Threads, Instagram, TikTok, YouTube.
Sengaja TIDAK ke Telegram Channel, WhatsApp Channel atau MEDIA APPROVAL (Shukri 29 Dis 2026).
data/siri.json: [{ep, date, title, caption, file_id}]; diisi oleh siri_masuk.py. Kemajuan disimpan dalam state relay['siri'].
Berhenti/tangguh: buang item dari data/siri.json."""
import json, os
from datetime import datetime, timedelta

import relay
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


def run(st, rs, base, token, owner, notify):
    now = relay._now().astimezone(relay.MYT)
    slot = now.replace(hour=JAM, minute=MINIT, second=0, microsecond=0)
    if now < slot or not os.path.exists(FAIL):
        return
    today = now.date().isoformat()
    item = next((x for x in json.load(open(FAIL, encoding="utf-8")) if x.get("date") == today), None)
    if not item:
        return
    cur = rs.setdefault("siri", {}).setdefault(today, {"done": [], "tries": 0})
    todo = [(p, n) for p, n in PLATS if p not in cur["done"]]
    if not todo or cur.get("giveup") or (cur.get("next") and now < datetime.fromisoformat(cur["next"])):
        return
    if now > slot + timedelta(hours=3) and not cur["done"] and not cur["tries"]:
        cur["giveup"] = True
        notify(f"⚠️ Siri: episod {item['ep']} terlepas masa 8:45 malam, tidak disiar. Sila beritahu Claude.")
        return
    errs = []
    try:
        path = relay._fetch_file(base, token, item["file_id"])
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
        if cur["tries"] >= 3:
            cur["giveup"] = True
            notify(f"⚠️ Siri episod {item['ep']} gagal selepas 3 percubaan (siap: {', '.join(siap) or 'tiada'}). " + " | ".join(errs))
        elif cur["tries"] == 1:
            notify(f"⚠️ Siri episod {item['ep']}: ada yang gagal, bot cuba lagi dalam 10 minit. " + " | ".join(errs))
    else:
        L = [f"🎬 <b>EPISOD {item['ep']} SUDAH DISIAR</b>", item["title"], "━━━━━━━━━━━━━━"]
        L += [f"{i}. ✅ {n}" for i, n in enumerate(siap, 1)] + ["━━━━━━━━━━━━━━", f"📊 {len(siap)} / {len(PLATS)} siap"]
        try:
            relay._tg_html(base, owner, "\n".join(L))
        except Exception:
            notify(f"✅ Siri episod {item['ep']} sudah disiar.")
