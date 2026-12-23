"""Rekod views video ulangan (rc8) ujian jam, TEPAT sekali apabila siaran berumur 48 jam (dijalankan setiap jam).
Setiap platform direkod sendiri. Simpan di ujian_state.json. Tiada apa dihantar ke Telegram."""
import json, os
from datetime import datetime, timedelta, timezone
import jam_ujian

MYT = timezone(timedelta(hours=8))
F = os.path.join(os.path.dirname(os.path.abspath(__file__)), jam_ujian.STATE_FILE)


# 23/12: siaran 10:39 ialah video pagi yang berganda; video ulangan sebenar keluar 11:15 (dikira sebagai slot 10:39)
MASA_SEBENAR = {"2026-12-23": (11, 15)}


def main():
    st = json.load(open(F)) if os.path.exists(F) else {}
    now = datetime.now(timezone.utc)
    if not jam_ujian.START <= now.astimezone(MYT).date() < jam_ujian.END + timedelta(days=5):
        print("Di luar tempoh ujian."); return
    if not jam_ujian.need_collect(now, st):
        print("Tiada siaran dalam tetingkap 48-96 jam yang belum direkod."); return
    import laporan
    fol, posts = laporan.collect()
    changed = 0
    for p in posts:
        if not p.get("vid") or not p.get("when") or p.get("views") is None:
            continue
        w = p["when"].astimezone(MYT); d = w.date()
        if not jam_ujian.active(d):
            continue
        sl = jam_ujian.slot_for(d)
        at = MASA_SEBENAR.get(d.isoformat(), sl)
        diff = w.hour * 60 + w.minute - (at[0] * 60 + at[1])
        age = (now - p["when"]).total_seconds() / 3600
        if not (-5 <= diff <= 25 and jam_ujian.MIN_H <= age <= jam_ujian.MAX_H):
            continue
        day = st.setdefault("posts", {}).setdefault(d.isoformat(), {})
        if p["plat"] in day:
            continue
        day[p["plat"]] = p["views"]
        st.setdefault("slots", {})[d.isoformat()] = jam_ujian.hhmm(sl)
        st.setdefault("umur", {}).setdefault(d.isoformat(), {})[p["plat"]] = round(age, 1)
        changed += 1
        print("rekod", d, p["plat"], p["views"], f"umur {age:.1f}j")
    if changed:
        json.dump(st, open(F, "w"), indent=1, sort_keys=True)
    print("rekod baru:", changed)


if __name__ == "__main__":
    main()
