"""Bot Channel Emas - jana post & hantar ke Telegram (mod separa-auto).

Guna:  python post.py <mod>
Mod:   gap | jewel | alert | ilmu | item | pgitem | berita | berita-test | wa-channels   (item-jewel / item-mall = ujian paksa)
Env:   TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID   (DRY_RUN=1 -> simpan dalam out/ sahaja)
       ALERT_THRESHOLD (RM, lalai 3) - alert + kad GAP apabila harga berubah sekurang-kurangnya nilai ini
"""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import json, os, random, sys, time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
import netretry  # noqa: F401  cuba semula bila sambungan putus sebelum data dihantar
import pgfetch, pgitems, card, items, whapi, relay, fb, threads, instagram

TZ = ZoneInfo("Asia/Kuala_Lumpur")
STATE = "data/state.json"
OUT = "out"
SITE = "shukriee.com"
CLOSING = ""  # tiada ayat penutup lalai; setiap skrip ada ajakan sendiri
BULAN = ["Jan", "Feb", "Mac", "Apr", "Mei", "Jun", "Jul", "Ogos", "Sep", "Okt", "Nov", "Dis"]


def now_my():
    return datetime.now(TZ)


def fmt_dt(dt):
    h = dt.hour % 12 or 12
    return f"{dt.day:02d} {BULAN[dt.month-1]} {dt.year} @ {h}:{dt.minute:02d} {'am' if dt.hour < 12 else 'pm'}"


def dpath(name):
    """data/<name> jika ada, kalau tidak <name> di akar repositori."""
    return f"data/{name}" if os.path.exists(f"data/{name}") or not os.path.exists(name) else name


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    json.dump(data, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)


# ---------- Telegram ----------
CURRENT_MODE = ""


def tg_plain(msg):
    """Mesej ringkas ke Telegram (tanpa penutup & tanpa WhatsApp)."""
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if os.getenv("DRY_RUN") or not (token and chat):
        print(msg)
        return
    requests.post(f"https://api.telegram.org/bot{token}/sendMessage", data={"chat_id": chat, "text": msg}, timeout=60)


def wa_auto_for(mode):
    modes = [m.strip() for m in os.getenv("WA_AUTO_MODES", "").split(",") if m.strip()]
    return os.getenv("WA_ENABLED") == "1" and whapi.enabled() and mode.split("-")[0] in modes


def wa_notify(msg):
    """Alert masalah WhatsApp/Whapi: Telegram bot + e-mel (shukripublicgold@gmail.com)."""
    try:
        tg_plain(msg)
    except Exception as e:
        print("Alert Telegram gagal:", e)
    try:
        send_email("⚠️ Alert WhatsApp Channel (Whapi)", msg)
    except Exception as e:
        print("Alert e-mel gagal:", e)


def wa_fail_alert(err):
    """Hantaran ke WhatsApp gagal: alert (paling kerap sekali setiap 60 minit)."""
    st = globals().get("_ST")
    try:
        h = st.setdefault("wa_health", {}) if isinstance(st, dict) else {}
        last = h.get("last_fail_alert")
        if last and (now_my() - datetime.fromisoformat(last)).total_seconds() < 3600:
            return
        h["last_fail_alert"] = now_my().isoformat()
    except Exception:
        pass
    wa_notify(f"⚠️ Gagal hantar ke WhatsApp Channel (mod {CURRENT_MODE}).\n{str(err)[:300]}\nSila semak Whapi (nombor WhatsApp Business mungkin terputus). Telegram & Facebook tidak terjejas.")


def wa_presence_reset(st):
    """sekali sehari (10 malam): tetapkan status Whapi offline supaya telefon terus berbunyi. Jimat kuota (~30 request/bulan)."""
    if os.getenv("WA_ENABLED") != "1" or not whapi.enabled():
        return
    dt = now_my()
    if dt.hour != 22:
        return
    h = st.setdefault("wa_health", {})
    key = f"{dt.strftime('%Y-%m-%d')}-{dt.hour}"
    if h.get("pres_done") == key:
        return
    h["pres_done"] = key
    try:
        whapi.set_presence_offline()
    except Exception as e:
        print("Reset presence gagal:", e)


def wa_health_check(st):
    """Semak sambungan Whapi setiap larian alert (20 minit). Alert bila terputus; ingatan semula setiap 3 jam; mesej bila pulih."""
    if os.getenv("WA_ENABLED") != "1" or not whapi.enabled():
        return
    h = st.setdefault("wa_health", {})
    dt = now_my()
    # jimat kuota Whapi Sandbox: semak sekali sehari, jam 1 petang sahaja
    if dt.hour != 13 or (h.get("last_check") or "")[:10] == dt.strftime("%Y-%m-%d"):
        return
    h["last_check"] = dt.isoformat()
    try:
        ok, txt = whapi.health()
        err = None
    except Exception as e:
        ok, txt, err = None, "", str(e)[:150]
    if ok is None:  # tidak dapat hubungi Whapi: alert selepas 2 kali gagal berturut-turut
        h["fails"] = int(h.get("fails", 0)) + 1
        if h["fails"] < 2:
            return
        reason = f"Tidak dapat hubungi Whapi: {err}"
    elif ok:
        h["fails"] = 0
        try:  # pastikan notifikasi telefon sentiasa berbunyi: offline_mode mesti kekal hidup
            cur = whapi.get_offline_mode()
            if cur is not True:
                b, a = whapi.set_offline_mode(True)
                tg_plain(f"🔧 Whapi: pilihan notifikasi telefon (offline_mode) telah terpadam sendiri ({b}). Bot dah hidupkan semula ({a}).")
        except Exception as e:
            print("Semak offline_mode gagal:", e)
        if h.get("bad"):
            h["bad"] = False
            wa_notify("✅ WhatsApp Channel (Whapi) sudah bersambung semula.")
        return
    else:
        h["fails"] = 0
        reason = f"Status Whapi: {txt} (nombor WhatsApp terputus / perlu sambung semula)"
    last = h.get("last_alert")
    due = True
    if h.get("bad") and last:
        due = (dt - datetime.fromisoformat(last)).total_seconds() >= 3 * 3600
    h["bad"] = True
    if due:
        h["last_alert"] = dt.isoformat()
        wa_notify(f"⚠️ WhatsApp Channel bermasalah.\n{reason}\nPost auto ke WhatsApp tidak akan sampai. Sila buka dashboard Whapi dan sambung semula. Telegram & Facebook masih berjalan.")


WA_MONTH_CAP = 900   # Whapi Sandbox 1000 request/bulan: simpan ~250 untuk posting manual, semakan dan relay
WA_ALERT_DAY_CAP = 14  # maksimum post alert ke WhatsApp sehari
WA_SIDE_ALERT_CAP = 8  # alert PG Buy/Non-PG/emas fizikal ke WhatsApp hanya jika alert hari ini < 8 (baki untuk alert GAP) (Telegram/FB/IG tidak terhad)


def _wa_u():
    st = globals().get("_ST")
    if st is None:
        return None
    dt = now_my()
    u = st.setdefault("wa_usage", {})
    if u.get("month") != dt.strftime("%Y-%m"):
        u.clear(); u["month"] = dt.strftime("%Y-%m"); u["n"] = 0
    if u.get("day") != dt.strftime("%Y-%m-%d"):
        u["day"] = dt.strftime("%Y-%m-%d"); u["alerts"] = 0
    return u


def wa_budget(label):
    u = _wa_u()
    if u is None:
        return True, ""
    try:  # mesej carousel dikira berasingan (workflow lain)
        lain = json.load(open("data/carousel_state.json")).get("wa", {}).get(u.get("month"), 0)
    except Exception:
        lain = 0
    try:  # mesej bergambar (workflow lain)
        lain += json.load(open("data/mesej_state.json")).get("wa", {}).get(u.get("month"), 0)
    except Exception:
        pass
    if u.get("n", 0) + lain >= WA_MONTH_CAP:
        if not u.get("warned"):
            u["warned"] = True
            try:
                wa_notify(f"⚠️ Kuota Whapi bulan ini hampir habis ({u['n']} post auto). Auto push WhatsApp dihentikan; post manual ke WhatsApp.")
            except Exception:
                pass
        return False, "kuota bulanan hampir habis"
    if label in ("alert-buyback", "alert-fizikal") and u.get("alerts", 0) >= WA_SIDE_ALERT_CAP:
        return False, "had alert sampingan harian"
    if label in ("price-alert", "alert-buyback", "alert-fizikal") and u.get("alerts", 0) >= WA_ALERT_DAY_CAP:
        return False, "had alert harian"
    return True, ""


def wa_count(label):
    u = _wa_u()
    if u is not None:
        u["n"] = u.get("n", 0) + 1
        if label in ("price-alert", "alert-buyback", "alert-fizikal"):
            u["alerts"] = u.get("alerts", 0) + 1


def send(text, image=None, label="post", closing=True):
    if image is None and label == "berita":  # berita tiada gambar: guna gambar sandaran repo
        try:
            image = instagram.fallback_image()
        except Exception:
            image = None
    text = f"{text.rstrip()}\n\n{CLOSING}" if (closing and CLOSING) else text.rstrip()
    os.makedirs(OUT, exist_ok=True)
    stamp = now_my().strftime("%Y%m%d-%H%M%S")
    open(f"{OUT}/{stamp}-{label}.txt", "w", encoding="utf-8").write(text)
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if os.getenv("DRY_RUN") or not (token and chat):
        print(f"--- [{label}] (DRY RUN) ---\n{text}\n[imej: {image}]\n")
        return
    base = f"https://api.telegram.org/bot{token}"
    wa_note = ""
    test_only = CURRENT_MODE.endswith("-test")  # mod ujian: hantar ke Telegram peribadi sahaja
    wa_ok_budget, wa_why = wa_budget(label)
    if not test_only and wa_auto_for(CURRENT_MODE) and not wa_ok_budget:
        wa_note = f"ℹ️ WhatsApp Channel dilangkau ({wa_why}). Post manual jika perlu." if wa_why else ""
    elif not test_only and wa_auto_for(CURRENT_MODE):
        try:
            whapi.post_channel(text, image)
            wa_count(label)
            wa_note = "✅ Sudah dihantar ke WhatsApp Channel (auto)."
        except Exception as e:  # WhatsApp gagal -> Telegram tetap ada untuk hantar manual
            wa_note = f"⚠️ Gagal hantar ke WhatsApp Channel: {e}\nSila hantar manual."
            wa_fail_alert(e)
    def push(target):
        from tag import tag as _tg_tag
        text_ = _tg_tag(text, "fbs" if str(target) == str(chat) else "tl")  # chat bot: /fbs untuk disalin ke FB peribadi; Kenali Emas: /tl
        # Gambar + caption dalam SATU mesej (supaya IFTTT -> FB Page bawa ayat sekali). Had caption Telegram 1024 aksara.
        if image and len(text_) <= 1024:
            with open(image, "rb") as f:
                r = requests.post(f"{base}/sendPhoto", data={"chat_id": target, "caption": text_}, files={"photo": f}, timeout=60)
            r.raise_for_status()
            return
        if image:
            with open(image, "rb") as f:
                r = requests.post(f"{base}/sendPhoto", data={"chat_id": target}, files={"photo": f}, timeout=60)
            r.raise_for_status()
        r = requests.post(f"{base}/sendMessage", data={"chat_id": target, "text": text_}, timeout=60)
        r.raise_for_status()

    try:
        push(chat)  # salinan semakan untuk Shukri (chat peribadi dengan bot)
    except Exception as e:  # gagal di sini tidak patut hentikan hantaran ke channel dan platform lain
        wa_note = (wa_note + "\n" if wa_note else "") + f"⚠️ Salinan semakan ke chat peribadi gagal: {str(e)[:120]}"
    # Telegram Channel awam (auto) - bot mesti admin channel
    tg_channel = os.getenv("TELEGRAM_CHANNEL", "").strip()
    if tg_channel and os.getenv("TG_CHANNEL_ENABLED", "1") == "1" and not test_only:
        try:
            for _try in range(3):  # sambungan putus sekejap (Connection reset): cuba semula, jeda 4 saat
                try:
                    push(tg_channel)
                    break
                except requests.exceptions.ConnectionError:
                    if _try == 2:
                        raise
                    time.sleep(4)
            wa_note = (wa_note + "\n" if wa_note else "") + f"✅ Sudah dihantar ke Telegram Channel {tg_channel} (auto)."
        except Exception as e:
            wa_note = (wa_note + "\n" if wa_note else "") + f"⚠️ Gagal hantar ke Telegram Channel {tg_channel}: {e}"
    if fb.enabled() and not test_only:  # Facebook Page (ganti IFTTT)
        try:
            fb.post(text, image)
            wa_note = (wa_note + "\n" if wa_note else "") + "✅ Sudah dihantar ke Facebook Page (auto)."
        except Exception as e:
            wa_note = (wa_note + "\n" if wa_note else "") + f"⚠️ Gagal hantar ke Facebook Page: {e}"
    if threads.enabled() and not test_only and ((label in ("berita", "testimoni", "semangat", "ilmu-emas") or (label == "harga-GAP" and now_my().hour < 12)) or (CURRENT_MODE == "pgitem-all" or (CURRENT_MODE == "pgitem" and now_my().hour >= 20))):  # Threads: harga GAP harian & berita emas sahaja
        try:
            st_ = globals().get("_ST") or {}
            ttext = threads.gap_text(text) if label == "harga-GAP" else ((threads.PRESET or threads.casual(text) or "") if label == "berita" else text)
            if ttext:
                threads.post(st_, ttext, image)
                wa_note = (wa_note + "\n" if wa_note else "") + "✅ Sudah dihantar ke Threads (auto)."
            else:
                wa_note = (wa_note + "\n" if wa_note else "") + "⚠️ Threads: teks santai kosong (kunci Anthropic / penulisan semula gagal), tidak dihantar."
        except Exception as e:
            wa_note = (wa_note + "\n" if wa_note else "") + f"⚠️ Gagal hantar ke Threads: {e}"
            try:
                send_email("⚠️ Alert Threads", f"Gagal hantar ke Threads (mod {CURRENT_MODE}): {str(e)[:300]}")
            except Exception:
                pass
    if instagram.enabled() and not test_only and ((label in ("berita", "testimoni", "semangat", "ilmu-emas") or (label == "harga-GAP" and now_my().hour < 12)) or (CURRENT_MODE == "pgitem-all" or (CURRENT_MODE == "pgitem" and now_my().hour >= 20))):  # Instagram: sama seperti Threads
        try:
            image = image or instagram.fallback_image()
            if not image:
                wa_note = (wa_note + "\n" if wa_note else "") + "⚠️ Instagram: tiada gambar untuk post ini, tidak dihantar."
            else:
                itext = text  # Instagram: teks penuh sama seperti Telegram/WhatsApp/Facebook (had 2200 aksara)
                if itext:
                    instagram.post(itext, image)
                    wa_note = (wa_note + "\n" if wa_note else "") + "✅ Sudah dihantar ke Instagram (auto)."
                else:
                    wa_note = (wa_note + "\n" if wa_note else "") + "⚠️ Instagram: teks kosong, tidak dihantar."
        except Exception as e:
            wa_note = (wa_note + "\n" if wa_note else "") + f"⚠️ Gagal hantar ke Instagram: {e}"
            try:
                send_email("⚠️ Alert Instagram", f"Gagal hantar ke Instagram (mod {CURRENT_MODE}): {str(e)[:300]}")
            except Exception:
                pass
    if wa_note:
        _lapor_auto(label, wa_note)


def _lapor_auto(label, note):
    """Laporan berjaya tidak dihantar ke Telegram (diminta Shukri 1 Jan 2027); hanya gagal, WhatsApp dilangkau atau pulih."""
    teks = _report_tpl(label, note)
    if any(t in note or t in teks for t in ("⚠️", "❌", "ℹ️")) or kumpulan.PULIH:
        tg_plain(teks)
    else:
        print("Laporan posting: semua berjaya, tidak dihantar")


def _report_tpl(label, note):
    """Laporan posting automatik dalam templat bernombor yang sama seperti laporan video (satu mesej)."""
    names = [("WhatsApp", "WhatsApp Channel"), ("Telegram", "Telegram Channel"), ("Facebook", "Facebook Page"),
             ("Threads", "Threads"), ("Instagram", "Instagram")]
    res = {}
    for ln in note.split("\n"):
        for key, nm in names:
            if key in ln:
                if ln.startswith("✅"):
                    res[nm] = ("✅", "")
                elif ln.startswith("⚠️"):
                    why = ln.split(":", 1)[1].strip()[:70] if ":" in ln else "gagal"
                    res[nm] = ("❌", why or "gagal")
                else:
                    res[nm] = ("➖", "dilangkau")
                break
    order = ["Telegram Channel", "WhatsApp Channel", "Facebook Page", "Threads", "Instagram"]
    L = [f"✅ POSTING {str(label).replace('-', ' ').upper()} SUDAH DISIAR", "━━━━━━━━━━━━━━"]
    for i, nm in enumerate(order, 1):
        ic, why = res.get(nm, ("➖", "tidak digunakan"))
        L.append(f"{i}. {ic} {nm}" + (f" · {why}" if why else ""))
    on = [v for v in res.values() if v[0] != "➖"]
    ok = [v for v in on if v[0] == "✅"]
    bad = [v for v in on if v[0] == "❌"]
    L += ["━━━━━━━━━━━━━━", f"📊 {len(ok)} / {len(on)} siap" + (f" · {len(bad)} gagal" if bad else "")]
    if not on:
        return note
    return "\n".join(L)


# ---------- Mod ----------
def trend_text(diff):
    if diff > 0:
        return f"▲ Naik RM{diff:,.0f}"
    if diff < 0:
        return f"▼ Turun RM{abs(diff):,.0f}"
    return "Harga GAP Tidak Berubah"


def update_range(st, price, date_iso):
    g = st["gap"]
    if price < g["low"]["price"]:
        g["low"] = {"price": price, "date": date_iso}
    if price > g["high"]["price"]:
        g["high"] = {"price": price, "date": date_iso}


def d_my(iso):  # 2026-06-30 -> 30 Jun 2026
    y, m, d = iso.split("-")
    return f"{int(d)} {BULAN[int(m)-1]} {y}"


def gap_text_and_card(p, st, diff, ts, base=None):
    """Teks kad GAP + imej kad (kongsi antara mode gap dan alert)."""
    g, price = st["gap"], p["gap_rm_per_gram"]
    text = (
        f"Harga GAP {'Tidak Berubah 🔄' if diff == 0 else ('Naik RM%d 🟢' % diff if diff > 0 else 'Turun RM%d 🔴' % abs(diff))}\n\n"
        f"HARGA GAP PUBLIC GOLD\n"
        f"RM 100 = {p['gap_gram_per_rm100']} gram\n"
        f"RM {price:,.0f} = 1.0000 gram\n\n"
        f"Terendah: RM {g['low']['price']:,.0f} ({d_my(g['low']['date'])})\n"
        f"Tertinggi: RM {g['high']['price']:,.0f} ({d_my(g['high']['date'])})\n\n"
        f"Jom simpan emas sekarang!\nWhatsApp saya di shukriee.com\n\n"
        f"Dikemaskini: {ts}"
    )
    os.makedirs(OUT, exist_ok=True)
    img = f"{OUT}/gap.png"
    try:
        card.gap_card(img, price, p["gap_gram_per_rm100"], trend_text(diff),
                      f"{g['low']['price']:,.0f} ({d_my(g['low']['date'])})", f"{g['high']['price']:,.0f} ({d_my(g['high']['date'])})", ts, series_30(st, base, price))
    except Exception as e:  # imej gagal -> teks tetap dihantar
        print("Imej gagal:", e)
        img = None
    return text, img


def mode_gap(p, st):
    g, dt = st["gap"], now_my()
    price = p["gap_rm_per_gram"]
    update_range(st, price, dt.strftime("%Y-%m-%d"))
    g.setdefault("history", {})[dt.strftime("%Y-%m-%d")] = price
    seed_history(st)
    prev = g.get("last_post")
    if prev is None:  # guna harga semalam daripada sejarah
        ks = sorted(k for k in g["history"] if k < dt.strftime("%Y-%m-%d"))
        prev = g["history"][ks[-1]] if ks else price
    diff = price - prev
    text, img = gap_text_and_card(p, st, diff, fmt_dt(dt), base=prev)
    send(text, img, "harga-GAP")
    g["last_post"] = price
    g["last_alert"] = price     # asas Price Alert sentiasa harga terakhir yang diumumkan


def mode_jewel(p, st):
    j, nonpg, ts = p["jewel"], p.get("nonpg") or {}, fmt_dt(now_my())
    text = (
        "HARGA BARANG KEMAS PG JEWEL & NON-PG GOLD BUYBACK\n\n"
        f"🟡 HARGA PG JUAL\nEmas 999 = RM {j['999']['sell']:,.0f}\nEmas 916 = RM {j['916']['sell']:,.0f}\n\n"
        f"🟡 HARGA PG BELI\nEmas 999 = RM {j['999']['buy']:,.0f}\nEmas 916 = RM {j['916']['buy']:,.0f}\n\n"
    )
    if nonpg:
        text += (
            f"🟡 NON-PG GOLD BUYBACK\nEmas 999 = RM {nonpg.get('999', 0):,.0f}\nEmas 916 = RM {nonpg.get('916', 0):,.0f}\n\n"
            "Nota: Non-PG Gold Buyback ialah harga yang Public Gold tawarkan untuk membeli emas jenama lain.\n\n"
        )
    text += (
        "Anda nak BELI barang kemas dengan harga murah?\n\n"
        "atau...\n\n"
        "Anda nak JUAL barang kemas lama/rosak/patah dengan harga tinggi?\n\n"
        "Semua nya ada di PG Jewel!\n\n"
        "WhatsApp saya sekarang di\nhttps://shukriee.com/pgjewel\n\n"
        f"Dikemaskini: {ts}"
    )
    os.makedirs(OUT, exist_ok=True)
    img = f"{OUT}/jewel.png"
    try:
        card.jewel_card(img, j, ts, nonpg)
    except Exception as e:
        print("Imej gagal:", e)
        img = None
    send(text, img, "harga-PG-Jewel")


ALERT_UP = [
    "🟢 HARGA GAP NAIK! 🟢\n\n"
    "Harga GAP sekarang RM{p} segram. Sebelum ini RM{b}, naik sebanyak RM{d}.\n\n"
    "Sentiasa ON notification channel ini untuk pantau harga emas terkini.\n\n"
    "Klik link di bawah panduan simpan emas\n"
    "https://shukriee.com/beliemas",
    "🟢 UPDATE TERKINI HARGA GAP 🟢\n\n"
    "Harga GAP naik RM{d} segram. Daripada RM{b} kepada RM{p}.\n\n"
    "Tahniah kepada anda yang menyimpan emas kerana nilai simpanan anda kini turut meningkat mengikut harga emas semasa.\n\n"
    "Nak konsisten simpan emas? Klik link di bawah\n"
    "https://shukriee.com/beliemas",
    "🟢 HARGA EMAS BERUBAH LAGI! 🟢\n\n"
    "Harga GAP kini RM{p} segram.\n\n"
    "Ada kenaikan sebanyak RM{d} berbanding harga sebelum ini.\n\n"
    "Kongsikan link channel ini kepada circle anda untuk mereka tahu harga emas terkini.\n"
    "http://shukriee.com/channel",
]
ALERT_DOWN = [
    "🔴 HARGA GAP TURUN! 🔴\n\n"
    "Harga GAP sekarang RM{p} segram. Sebelum ini RM{b}, turun sebanyak RM{d}.\n\n"
    "Ini lah peluang untuk anda topup simpanan emas!\n\n"
    "Klik link di bawah panduan simpan emas\n"
    "https://shukriee.com/beliemas",
    "🔴 PELUANG TOPUP SIMPANAN EMAS 🔴\n\n"
    "Harga GAP turun RM{d} segram. Daripada RM{b} kepada RM{p}.\n\n"
    "Sekarang RM{p} segram, berbanding RM{b} sebelum ini.\n\n"
    "Anda ada bajet lebih? Jom simpan emas sekarang!\n"
    "Panduan di https://shukriee.com/beliemas",
    "🔴 YEAY! HARGA EMAS TURUN! 🔴\n\n"
    "Harga GAP kini RM{p} segram.\n\n"
    "Ada penurunan sebanyak RM{d} berbanding harga sebelum ini.\n\n"
    "Jom topup simpanan emas anda!\n\n"
    "Klik link di bawah panduan simpan emas\n"
    "https://shukriee.com/beliemas",
]


BB_COMMON = (
    "Anda boleh KUNCI (LOCK) harga PG Buy terus melalui aplikasi Public Gold. Selepas lock harga, anda perlu hadir ke cawangan "
    "Public Gold berdekatan dalam tempoh 24 jam untuk menyelesaikan urusan jualan.\n\n"
)
BB_LINKS = (
    "📲 Whatsapp saya :\nhttps://shukriee.com/buyback\n\n"
    "🏢 Lokasi cawangan Public Gold :\nhttps://publicgold.com.my/index.php?route=information/information&information_id=branch\n\n"
    "Dikemaskini: {ts}"
)
BB_UP = [
    "😍 PELUANG JUAL EMAS DENGAN HARGA TINGGI! \n\n"
    "Harga emas naik kan? Ini peluang, anda jual emas di Public Gold dengan harga tinggi!\n\n"
    + BB_COMMON +
    "Jika gagal hadir dalam tempoh tersebut, nama anda akan disenarai hitam (blacklist) oleh Public Gold. Pastikan anda jual emas dengan MATLAMAT ok!\n\n"
    + BB_LINKS,
    "💰EMAS LAMA BOLEH JADI DUIT TUNAI! \n\n"
    "Anda ada barang kemas 916 atau 999 yang dah lama tersimpan?\n\n"
    "Jangan biarkan begitu sahaja. Jom jual emas dengan harga belian tinggi di Public Gold sekarang!\n\n"
    + BB_COMMON +
    "Jika gagal hadir dalam tempoh tersebut, nama anda akan disenarai hitam (blacklist) oleh Public Gold.\n\n"
    "Pastikan anda benar-benar bersedia sebelum LOCK harga. Jangan lepaskan peluang untuk manfaatkan nilai emas anda!\n\n"
    + BB_LINKS,
    "🚀 HARGA JUAL EMAS NAIK..!\n\n"
    "Tahu tak, emas yang anda beli beberapa tahun lalu mungkin mempunyai nilai yang jauh tinggi pada hari ini!\n\n"
    "Kalau anda bercadang nak jual emas, boleh jual harga tinggi di Public Gold.\n\n"
    + BB_COMMON +
    "Jika gagal hadir dalam tempoh tersebut, nama anda akan disenarai hitam (blacklist) oleh Public Gold. Pastikan anda jual emas dengan MATLAMAT ok!\n\n"
    + BB_LINKS,
]


def mode_buyback_alert(p, st, ts):
    """Alert Harga PG BELI + NON-PG BUYBACK: dihantar bersama alert GAP NAIK sahaja. Skrip dipilih rawak (elak ulang yang sama)."""
    j, nonpg = p["jewel"], p.get("nonpg") or {}
    last = st.get("bb_last", -1)
    i = random.choice([k for k in range(len(BB_UP)) if k != last] or list(range(len(BB_UP))))
    st["bb_last"] = i
    text = BB_UP[i].replace("{ts}", ts)
    os.makedirs(OUT, exist_ok=True)
    img = f"{OUT}/buyback.png"
    try:
        card.buy_card(img, j, nonpg, ts)
    except Exception as e:
        print("Imej gagal:", e)
        img = None
    send(text, img, "alert-buyback", closing=False)


def mode_alert(p, st):
    """Jalan 24 jam (setiap 30 minit). Jika harga GAP berubah >= ALERT_THRESHOLD (lalai RM3)
    daripada harga terakhir yang diumumkan -> hantar skrip alert + kad GAP sebagai satu hantaran.
    Tiada ayat penutup tambahan (skrip alert ada pautan sendiri)."""
    g, dt = st["gap"], now_my()
    fb_expiry_reminder(st, dt)
    try:
        wa_health_check(st)
    except Exception as e:
        print("Semak Whapi gagal:", e)
    try:
        wa_presence_reset(st)
    except Exception as e:
        print("Reset presence gagal:", e)
    if not p:  # harga tidak dapat dibaca: langkau alert harga, pengawas tetap jalan
        return
    price = p["gap_rm_per_gram"]
    thr = float(os.getenv("ALERT_THRESHOLD", "3"))
    update_range(st, price, dt.strftime("%Y-%m-%d"))
    if dt.hour * 60 + dt.minute < 8 * 60 + 30:  # alert hanya 8:30 pagi - 12 malam
        print(f"Di luar waktu alert ({dt:%H:%M}); harga GAP RM{price:.0f}")
        return
    base = g.get("last_alert") or g.get("last_post") or price
    diff = price - base
    if abs(diff) < thr:
        g["last_alert"] = base
        print(f"Tiada hantaran: GAP RM{price:.0f}, harga diumumkan terakhir RM{base:.0f}, beza RM{diff:+.0f} (< RM{thr:.0f})")
        return
    n = int(st.get("alert_n", 0))
    st["alert_n"] = n + 1
    pool = ALERT_UP if diff > 0 else ALERT_DOWN
    text = pool[n % len(pool)].format(d=f"{abs(diff):,.0f}", b=f"{base:,.0f}", p=f"{price:,.0f}")
    g.setdefault("history", {})[dt.strftime("%Y-%m-%d")] = price
    seed_history(st)
    _, img = gap_text_and_card(p, st, diff, fmt_dt(dt), base=base)
    if diff > 0:  # GAP NAIK -> hantar alert PG Buy + Non-PG Buyback DAHULU, kemudian alert GAP
        try:
            mode_buyback_alert(p, st, fmt_dt(dt))
        except Exception as e:
            print("Alert PG Buy/Non-PG gagal:", e)
    if diff < 0:  # GAP TURUN -> hantar alert emas fizikal DAHULU, kemudian alert GAP
        try:
            mode_fizikal_alert(p, st)
        except Exception as e:
            print("Alert emas fizikal gagal:", e)
    send(text, img, "price-alert", closing=False)
    g["last_alert"] = price
    g["last_post"] = price


SEED = {  # graf 30 hari GAP (05/10 - 03/11/2026) daripada graf rujukan Shukri
    "2026-10-05": 589, "2026-10-06": 594, "2026-10-07": 581, "2026-10-08": 589, "2026-10-09": 596,
    "2026-10-10": 597, "2026-10-11": 597, "2026-10-12": 592, "2026-10-13": 594, "2026-10-14": 583,
    "2026-10-15": 588, "2026-10-16": 597, "2026-10-17": 594, "2026-10-18": 592, "2026-10-19": 592,
    "2026-10-20": 588, "2026-10-21": 587, "2026-10-22": 577, "2026-10-23": 571, "2026-10-24": 570,
    "2026-10-25": 569, "2026-10-26": 569, "2026-10-27": 577, "2026-10-28": 573, "2026-10-29": 569,
    "2026-10-30": 552, "2026-10-31": 551, "2026-11-01": 548, "2026-11-02": 560, "2026-11-03": 561,
}


def seed_history(st):
    h = st["gap"].setdefault("history", {})
    for k, v in SEED.items():
        h.setdefault(k, v)
    for k, v in sorted(h.items()):  # betulkan terendah/tertinggi jika sejarah lebih ekstrem
        update_range(st, v, k)


def series_30(st, base=None, price=None):
    """Siri graf 30 titik. Hari ini diganti dengan 'Tadi' (harga diumumkan terakhir) -> 'Kini'
    supaya arah hujung graf SELARI dengan teks Naik/Turun."""
    h = st["gap"]["history"]
    today = now_my().strftime("%Y-%m-%d")
    if base is None or price is None:
        return [(k, h[k]) for k in sorted(h)[-30:]]
    pts = [(k, h[k]) for k in sorted(h) if k < today][-28:]
    if not pts or pts[-1][1] != base:
        pts.append(("Tadi", base))
    pts.append(("Kini", price))
    return pts


def rotate(st, key, items):
    i = st.get(key, 0) % len(items)
    st[key] = i + 1
    return items[i]


def mode_ilmu(p, st):
    items = load(dpath("ilmu.json"), [])
    if not items:
        print("data/ilmu.json kosong")
        return
    n = int(st.get("ilmu_n", 0)) + 1          # nombor siaran: 1,2,...365,366,...
    t = items[(n - 1) % len(items)]            # lepas 365 pusing balik ke entri 1
    st["ilmu_n"] = n
    # skrip sudah ada ayat ajakan sendiri di hujung, jadi tak tambah CLOSING
    log = st.setdefault("ilmu_gambar", {})  # log gambar yang sudah disiar, supaya tidak berulang
    img, cap, ulang = instagram.ilmu_pilih((n - 1) % len(items) + 1, n, log)
    send(f"💡 ILMU #{n} - {t['tajuk']}\n\n{t['isi']}", img, "ilmu-emas", closing=False)
    if cap:
        log[str(n)] = {"fail": os.path.relpath(img, os.path.dirname(os.path.abspath(__file__))), "cap": cap, "tarikh": now_my().date().isoformat()}
    if ulang and not st.get("ilmu_habis"):
        tg_plain("⚠️ Semua gambar Ilmu Emas sudah pernah disiar. Mulai sekarang gambar paling lama diguna semula. Tambah gambar baru supaya tak berulang.")
    st["ilmu_habis"] = ulang


USE_MALL = False  # PG Mall menyekat GitHub (403). Tukar kepada True jika akses PG Mall sudah ada.


def source_for(dt):
    """Sumber item. Kini PG Jewel sahaja; jika USE_MALL=True, siang & malam bertukar ganti setiap hari."""
    if not USE_MALL:
        return "jewel"
    siang = dt.hour < 18
    genap = dt.toordinal() % 2 == 0
    return "jewel" if (genap != siang) else "mall"


def _download_jpg(url, dest):
    try:
        from io import BytesIO
        from PIL import Image
        r = requests.get(url, headers=items.UA, timeout=30)
        r.raise_for_status()
        Image.open(BytesIO(r.content)).convert("RGB").save(dest, "JPEG", quality=92)
        return dest
    except Exception as e:
        print("Gambar item gagal dimuat turun:", e)
        return None


def item_sandaran(st):
    """Bila senarai produk laman tak dapat dibaca: produk standard Gold Bar / Dinar, harga sumber sandaran."""
    import harga_ganti
    senarai = harga_ganti.senarai_item(harga_ganti.ambil())
    ts = fmt_dt(now_my())
    n = int(st.get("item_sandaran_n", 0))
    it = senarai[n % len(senarai)]
    os.makedirs(OUT, exist_ok=True)
    img = f"{OUT}/pgitem.png"
    weight, purity = pgitems.specs(it["name"])
    card.item_card(img, it["img"], {"bar": "GOLD BAR PUBLIC GOLD", "dinar": "DINAR EMAS PUBLIC GOLD"}[it["kind"]],
                   it["name"], it["price"], weight, purity or "999.9", ts)
    send(pgitems.pg_text(it, ts), img, f"item-{it['kind']}")
    st["item_sandaran_n"] = n + 1


def jewel_lama_item(st):
    """Barang PG Jewel daripada siaran lama sendiri (bila senarai PG Jewel tak dapat dibaca). Harga dan berat tidak ditulis (tidak dapat disahkan)."""
    senarai = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "jewel_lama.json"), encoding="utf-8"))
    n = int(st.get("jewel_lama_n", 0))
    it = senarai[n % len(senarai)]
    lines = ["💎 BARANG KEMAS PG JEWEL", "", f"Produk : {it['name']}"]
    lines += ["", "Harga terkini: klik link di bawah", "", f"Link: {items.JEWEL_SITE}/{it['id']}?rpc={items.JEWEL_RPC}", "",
              "Cantik kan? Klik link di atas atau", "", "WhatsApp saya sekarang di", "https://shukriee.com/pgjewel"]
    send("\n".join(lines), os.path.join(os.path.dirname(os.path.abspath(__file__)), "item_img", "jewel", f"{it['id']}.jpg"), "item-jewel")
    st["jewel_lama_n"] = n + 1


def mode_jewellama(p, st):
    jewel_lama_item(st)


def mode_item(p, st, source=None):
    source = source or source_for(now_my())
    try:
        try:
            text, img_url = (items.jewel_item if source == "jewel" else items.mall_item)(st)
        except Exception as e:
            if source != "mall":
                raise
            print(f"PG Mall tidak dapat dicapai ({e}); guna item PG Jewel sebagai ganti")
            source = "jewel"
            text, img_url = items.jewel_item(st)
    except Exception as e:
        print(f"Item {source} tidak dapat dibaca ({str(e)[:100]}); guna barang PG Jewel daripada siaran lama")
        return jewel_lama_item(st)
    os.makedirs(OUT, exist_ok=True)
    img = _download_jpg(img_url, f"{OUT}/item.jpg") if img_url else None
    send(text, img, f"item-{source}")


def mode_pgitem(p, st):
    """Item Gold Bar / Dinar / Perak daripada website Public Gold (putar kategori, elak ulang)."""
    ts = fmt_dt(now_my())
    try:
        catalog = pgitems.fetch_catalog()
    except Exception as e:
        print("Senarai produk tak dapat dibaca:", str(e)[:100])
        return item_sandaran(st)
    it = pgitems.pick(st, catalog)
    text = pgitems.pg_text(it, ts)
    os.makedirs(OUT, exist_ok=True)
    img = None
    try:
        from io import BytesIO
        from PIL import Image
        r = requests.get(it["img"], headers=pgitems.UA, timeout=30)
        r.raise_for_status()
        pimg = f"{OUT}/pgitem_src.png"
        Image.open(BytesIO(r.content)).convert("RGBA").save(pimg)
        if CURRENT_MODE.endswith("-test"):  # ujian: hantar juga gambar asal (fail) ke Telegram peribadi
            try:
                with open(pimg, "rb") as fh:
                    requests.post(f"https://api.telegram.org/bot{os.getenv('TELEGRAM_BOT_TOKEN')}/sendDocument",
                                  data={"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "caption": f"Gambar asal: {it['name']} ({Image.open(pimg).size})"},
                                  files={"document": ("asal.png", fh)}, timeout=60)
            except Exception as e:
                print("Hantar asal gagal:", e)
        weight, purity = pgitems.specs(it["name"])
        img = f"{OUT}/pgitem.png"
        card.item_card(img, pimg, {"bar": "GOLD BAR PUBLIC GOLD", "dinar": "DINAR EMAS PUBLIC GOLD",
                                   "silver": "PERAK PUBLIC GOLD"}[it["kind"]], it["name"], it["price"], weight, purity, ts)
    except Exception as e:
        print("Imej item gagal:", e)
        img = None
    send(text, img, f"item-{it['kind']}")


# Slot 8:09 malam: post info. Harga GAP malam ditahan (tidak dibuang); tukar ke False untuk hidupkan semula.
INFO_MALAM = True


def mode_info(p, st):
    """Post info (shukriee.com/p) ke 5 platform, link ikut platform. 'info-test' = chat peribadi sahaja."""
    import time
    import info_post
    test = CURRENT_MODE.endswith("-test")
    today = now_my().strftime("%Y-%m-%d")
    if not test and st.get("info_hari") == today:
        print("Post info hari ini sudah dihantar.")
        return
    nombor = os.getenv("NEWS_URL", "").strip() if test else ""  # ujian: nombor posting dalam medan url
    post_ = info_post.pilih(st, int(nombor) if nombor.isdigit() else None)
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if os.getenv("DRY_RUN") or not (token and chat):
        print(info_post.caption(post_, "wa"))
        return
    img = info_post.gambar(post_, OUT)

    def tg(target, platform="tg"):
        for cuba in range(3):
            try:
                with open(img, "rb") as f:
                    r = requests.post(f"https://api.telegram.org/bot{token}/sendPhoto",
                                      data={"chat_id": target, "caption": info_post.caption(post_, platform)}, files={"photo": f}, timeout=60)
                r.raise_for_status()
                return
            except requests.exceptions.ConnectionError:
                if cuba == 2:
                    raise
                time.sleep(4)

    try:
        tg(chat, "salin")  # salinan untuk disalin ke FB peribadi
    except Exception as e:
        print("Salinan semakan gagal:", str(e)[:120])
        if test:
            raise
    if test:
        return
    note, ok = [], []

    def hantar(nama, fn):
        try:
            fn()
            ok.append(nama)
            note.append(f"✅ Sudah dihantar ke {nama} (auto).")
        except Exception as e:
            note.append(f"⚠️ Gagal hantar ke {nama}: {str(e)[:150]}")

    channel = os.getenv("TELEGRAM_CHANNEL", "").strip()
    if channel and os.getenv("TG_CHANNEL_ENABLED", "1") == "1":
        hantar("Telegram Channel", lambda: tg(channel))
    if os.getenv("WA_ENABLED") == "1" and whapi.enabled():
        boleh, sebab = wa_budget("info")
        if boleh:
            def wa():
                whapi.post_channel(info_post.caption(post_, "wa"), img)
                wa_count("info")
            hantar("WhatsApp Channel", wa)
        else:
            note.append(f"ℹ️ WhatsApp Channel dilangkau ({sebab}).")
    if fb.enabled():
        hantar("Facebook Page", lambda: fb.post(info_post.caption(post_, "fb"), img))
    if threads.enabled():
        hantar("Threads", lambda: threads.post(st, info_post.caption(post_, "threads"), img, siap=True))
    if instagram.enabled():
        hantar("Instagram", lambda: instagram.post(info_post.caption(post_, "ig"), img))
    if note:
        _lapor_auto("info", "\n".join(note))
    if not ok:
        raise RuntimeError("Post info gagal di semua platform")
    st["info_hari"] = today
    st["info_n"] = st.get("info_n", 0) + 1


JADUAL_TEXT = """📌 JADUAL AUTO PUSH (waktu Malaysia, setiap hari)

🌅 PAGI
07:09  Kata Semangat
08:09  Harga GAP
08:39  Harga Emas Fizikal
10:09  Item PG (Bar/Dinar/Perak)

☀️ TENGAH HARI - PETANG
13:09  Berita Emas
15:09  Testimoni
16:09  Harga PG Jewel + Non-PG
18:09  Item PG Jewel

🌙 MALAM
20:09  Post Info (shukriee.com/p)
21:09  Ilmu Emas
22:39  Item PG (Bar/Dinar/Perak)

⚡ ALERT HARGA: bila GAP berubah RM3 atau lebih (08:30 - 24:00)
📤 MANUAL: media di MEDIA APPROVAL ikut butang Post 5 (Now) / Schedule (11:15 dan 23:15)

Platform: Telegram, WhatsApp Channel, Facebook, Threads, Instagram. TikTok manual."""


def mode_pinjadual(p, st):
    """Hantar (atau kemas kini) satu mesej jadual auto push di bot chat dan pin."""
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    base = f"https://api.telegram.org/bot{token}"
    rec = st.setdefault("pin_jadual", {})
    mid = rec.get("mid")
    if rec.get("gambar"):  # pin ialah gambar (data/jadual_1.png, jadual_2.png): ganti gambar pada mesej yang sama supaya kekal dipin
        grp = st.get("relay", {}).get("bot_group") or chat
        for n, m in enumerate((rec.get("mid"), rec.get("mid2")), 1):
            media = {"type": "photo", "media": "attach://p", "caption": f"📌 JADUAL AUTO PUSH {n}/2"}
            with open(f"data/jadual_{n}.png", "rb") as fh:
                r = requests.post(f"{base}/editMessageMedia", data={"chat_id": grp, "message_id": m, "media": json.dumps(media)}, files={"p": fh}, timeout=90)
            if r.status_code >= 300 and "not modified" not in r.text:
                raise RuntimeError(f"Gambar jadual {n} gagal: {r.status_code} {r.json().get('description', '')[:120]}")
            q = requests.post(f"{base}/pinChatMessage", data={"chat_id": grp, "message_id": m, "disable_notification": "true"}, timeout=30)
            print(f"Gambar jadual {n} diganti, pin: {q.status_code}")
        return
    if mid:
        r = requests.post(f"{base}/editMessageText", data={"chat_id": chat, "message_id": mid, "text": JADUAL_TEXT}, timeout=30)
        if r.status_code < 300 or "not modified" in r.text:
            requests.post(f"{base}/pinChatMessage", data={"chat_id": chat, "message_id": mid, "disable_notification": "true"}, timeout=30)
            print("Jadual dikemas kini.")
            return
    r = requests.post(f"{base}/sendMessage", data={"chat_id": chat, "text": JADUAL_TEXT}, timeout=30)
    r.raise_for_status()
    mid = r.json()["result"]["message_id"]
    rec["mid"] = mid
    q = requests.post(f"{base}/pinChatMessage", data={"chat_id": chat, "message_id": mid, "disable_notification": "true"}, timeout=30)
    print("Jadual dihantar dan dipin." if q.status_code < 300 else f"Pin gagal: {q.text[:200]}")


def mode_wa_channels(p, st):
    """Papar senarai Channel WhatsApp (untuk salin ID Channel) ke Telegram."""
    rows = whapi.list_channels()
    if not rows:
        tg_plain("Tiada Channel ditemui. Pastikan nombor bot sudah jadi admin Channel dan sudah dipautkan di Whapi.")
        return
    tg_plain("Senarai Channel WhatsApp:\n\n" + "\n\n".join(f"{n}\nID: {i}\nPeranan: {r}" for i, n, r in rows))


def mode_wa_offline(p, st):
    """Hidupkan offline_mode di Whapi supaya notifikasi telefon berbunyi semula."""
    before, after = whapi.set_offline_mode(True)
    try:
        pres = whapi.set_presence_offline()
    except Exception as e:
        pres = f"gagal: {str(e)[:100]}"
    tg_plain(f"Tetapan Whapi: offline_mode sebelum={before}, selepas={after}. Reset status offline: {pres}.")


def mode_tg_cleanup(p, st):
    """Padam mesej 'salin caption' TikTok/YouTube lama dalam MEDIA APPROVAL (mesej kod yang bot hantar). Tidak sentuh video atau status."""
    import time
    token, owner = os.environ["TELEGRAM_BOT_TOKEN"], str(os.environ["TELEGRAM_CHAT_ID"])
    base = f"https://api.telegram.org/bot{token}"
    rs = st.get("relay", {})
    chat = rs.get("video_chat")
    ids = [int(k) for k in rs.get("vids", {})]
    if not chat or not ids:
        return tg_plain("Cleanup: kumpulan MEDIA APPROVAL tidak dijumpai.")
    n = scanned = 0
    for mid in range(max(1, min(ids) - 3), max(ids) + 40):
        scanned += 1
        try:
            r = requests.post(f"{base}/forwardMessage", data={"chat_id": owner, "from_chat_id": chat, "message_id": mid, "disable_notification": "true"}, timeout=30).json()
        except Exception:
            continue
        if r.get("error_code") == 429:
            time.sleep(r.get("parameters", {}).get("retry_after", 5) + 1)
            continue
        if not r.get("ok"):
            if scanned < 4 or mid % 25 == 0:
                print("forward", mid, r.get("error_code"), r.get("description"))
            continue
        m = r["result"]
        requests.post(f"{base}/deleteMessage", data={"chat_id": owner, "message_id": m["message_id"]}, timeout=30)
        ents = m.get("entities") or []
        origin = m.get("forward_origin", {}).get("sender_user", {})
        if m.get("text") and ents and ents[0].get("type") == "pre" and ents[0].get("offset") == 0 and origin.get("is_bot"):
            d = requests.post(f"{base}/deleteMessage", data={"chat_id": chat, "message_id": mid}, timeout=30).json()
            n += 1 if d.get("ok") else 0
        time.sleep(0.4)
    tg_plain(f"Kemas MEDIA APPROVAL: {n} mesej salin caption TikTok/YouTube lama dipadam ({scanned} mesej disemak).")


def mode_tg_simplify(p, st):
    """Buang langkah 1) 2) 3) daripada mesej peringatan TikTok/YouTube/FB lama dalam MEDIA APPROVAL (kekalkan status dan butang)."""
    import time
    token, owner = os.environ["TELEGRAM_BOT_TOKEN"], str(os.environ["TELEGRAM_CHAT_ID"])
    base = f"https://api.telegram.org/bot{token}"
    rs = st.get("relay", {})
    chat = rs.get("video_chat")
    ids = [int(k) for k in rs.get("vids", {})]
    if not chat or not ids:
        return tg_plain("Kemas peringatan: kumpulan MEDIA APPROVAL tidak dijumpai.")
    kb = {"TikTok": ("ttd", "ttu"), "YouTube": ("ytd", "ytu"), "FB Personal": ("fbd", "fbu")}
    n = 0
    for mid in range(max(1, min(ids) - 3), max(ids) + 60):
        try:
            r = requests.post(f"{base}/forwardMessage", data={"chat_id": owner, "from_chat_id": chat, "message_id": mid, "disable_notification": "true"}, timeout=30).json()
        except Exception:
            continue
        if r.get("error_code") == 429:
            time.sleep(r.get("parameters", {}).get("retry_after", 5) + 1)
            continue
        if not r.get("ok"):
            continue
        m = r["result"]
        requests.post(f"{base}/deleteMessage", data={"chat_id": owner, "message_id": m["message_id"]}, timeout=30)
        t = m.get("text") or ""
        if "\n\n1) " not in t or "BELUM POST" not in t.split("\n")[0] + t.split("\n")[0] and "SUDAH POST" not in t.split("\n")[0]:
            continue
        head = t.split("\n\n", 1)[0]
        line0 = head.split("\n")[0]
        plat = next((k for k in kb if f"{k}:" in line0), None)
        if not plat:
            continue
        done = "SUDAH POST" in line0
        d, u = kb[plat]
        markup = {"inline_keyboard": [[{"text": "↩️ Batal (belum post)", "callback_data": u}] if done else
                                      [{"text": f"✅ Dah post di {plat}", "callback_data": d}]]}
        e = requests.post(f"{base}/editMessageText", data={"chat_id": chat, "message_id": mid, "text": head, "reply_markup": json.dumps(markup)}, timeout=30).json()
        n += 1 if e.get("ok") else 0
        time.sleep(0.4)
    tg_plain(f"Kemas peringatan MEDIA APPROVAL: {n} mesej dipermudahkan (langkah dibuang).")


def mode_tg_frame(p, st):
    """Diagnostik: hantar bingkai pertama video (mid 197 dan 160) ke Telegram untuk semak bacaan tajuk."""
    import subprocess, shutil
    token, owner = os.environ["TELEGRAM_BOT_TOKEN"], str(os.environ["TELEGRAM_CHAT_ID"])
    base = f"https://api.telegram.org/bot{token}"
    rs = st.get("relay", {})
    chat = rs.get("video_chat")
    ff = shutil.which("ffmpeg")
    if not ff:
        import imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
    for mid in (197, 160):
        f = requests.post(f"{base}/forwardMessage", data={"chat_id": owner, "from_chat_id": chat, "message_id": mid, "disable_notification": "true"}, timeout=30).json()
        m = f.get("result") or {}
        if not m:
            tg_plain(f"Bingkai {mid}: forward gagal {f}")
            continue
        requests.post(f"{base}/deleteMessage", data={"chat_id": owner, "message_id": m["message_id"]}, timeout=30)
        vd = m.get("video") or {}
        info = requests.get(f"{base}/getFile", params={"file_id": vd.get("file_id")}, timeout=30).json()
        path = f"/tmp/v{mid}.mp4"
        open(path, "wb").write(requests.get(f"https://api.telegram.org/file/bot{token}/{info['result']['file_path']}", timeout=120).content)
        for t in ("0", "0.1", "0.5"):
            out = f"/tmp/f{mid}_{t}.jpg"
            subprocess.run([ff, "-y", "-v", "error", "-ss", t, "-i", path, "-frames:v", "1", "-vf", "scale=540:-2", out], timeout=60)
            import base64
            key = os.getenv("ANTHROPIC_API_KEY")
            img = base64.b64encode(open(out, "rb").read()).decode()
            rr = requests.post("https://api.anthropic.com/v1/messages", timeout=90, headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                               json={"model": "claude-haiku-5-5", "max_tokens": 200, "messages": [{"role": "user", "content": [
                                   {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img}},
                                   {"type": "text", "text": "Huraikan gambar ini ringkas: apa teks yang tertulis (semua) dan apa yang ada."}]}]})
            print(f"FRAME mid={mid} t={t}s dur={vd.get('duration')} size={vd.get('file_size')} status={rr.status_code} ->", rr.text[:400].replace(chr(10), " "))


def mode_fbcheck(p, st):
    """Semak token Facebook tanpa membuat hantaran awam; keputusan ke Telegram peribadi."""
    if not fb.enabled():
        tg_plain("⚠️ Facebook belum dikonfigurasi (FB_PAGE_TOKEN / FB_PAGE_ID tiada).")
        return
    try:
        name, exp = fb.check()
        print(f"FBCHECK OK page={name} tamat={exp}")
        tg_plain(f"✅ Token Facebook OK. Page: {name}. Tamat: {exp}.")
    except Exception as e:
        print(f"FBCHECK GAGAL {str(e)[:200]}")
        tg_plain(f"⚠️ Token Facebook bermasalah: {e}")


def send_email(subject, body):
    """E-mel ke diri sendiri melalui Gmail SMTP (perlu GMAIL_USER + GMAIL_APP_PASSWORD); senyap jika tiada."""
    user, pw = os.getenv("GMAIL_USER"), os.getenv("GMAIL_APP_PASSWORD")
    if not (user and pw) or os.getenv("DRY_RUN"):
        return
    import smtplib
    from email.message import EmailMessage
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = user, user, subject
    m.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        s.login(user, pw)
        s.send_message(m)


def fb_expiry_reminder(st, dt):
    """Peringatan Telegram harian (selepas 9 pagi) bila token Facebook tinggal <= 14 hari."""
    if not fb.TOKEN_EXPIRES:  # token tidak tamat: tiada peringatan
        return
    try:
        from datetime import date
        left = (date.fromisoformat(fb.TOKEN_EXPIRES) - dt.date()).days
        today = dt.strftime("%Y-%m-%d")
        if left <= 14 and dt.hour >= 9 and st.get("fb_remind") != today:
            st["fb_remind"] = today
            msg = (f"Token Facebook Page tamat {fb.TOKEN_EXPIRES} ({left} hari lagi). "
                   "Sila jana token baharu dan kemas kini FB_PAGE_TOKEN di GitHub.")
            tg_plain("⏰ Peringatan: " + msg)
            try:
                send_email(f"[Peringatan] Token Facebook Page tamat {fb.TOKEN_EXPIRES}", msg)
            except Exception as e:
                print("E-mel peringatan gagal:", e)
    except Exception as e:
        print("Peringatan token FB gagal:", e)


def mode_berita(p, st):
    import news
    news.run(st, send, now_my(), notify=tg_plain)


def mode_fizikal(p, st):
    """Harga emas fizikal (Gold Bar + Dinar) daripada website Public Gold: gambar + caption."""
    import fizikal
    if CURRENT_MODE == "fizikal":  # langkau jika alert fizikal baru dihantar (elak jadual berganda)
        try:
            last = st.get("fz_alert_at")
            if last and (now_my() - datetime.fromisoformat(last)).total_seconds() < 3600:
                print("Dilangkau: alert fizikal dihantar kurang 60 minit lalu")
                return
        except Exception as e:
            print("Semak alert fizikal gagal:", e)
    data = fizikal.get_prices()
    ts = fmt_dt(now_my())
    os.makedirs(OUT, exist_ok=True)
    img = f"{OUT}/fizikal.png"
    fizikal.make_card(img, data, ts)
    send(fizikal.caption(ts), img, "fizikal", closing=False)


def mode_fizikal_alert(p, st):
    """Alert emas fizikal TURUN: jadual harga terkini + skrip (2 skrip berputar). Dipanggil sebelum alert GAP turun."""
    import fizikal
    data = fizikal.get_prices()
    ts = fmt_dt(now_my())
    n = int(st.get("fz_alert_n", 0))
    if CURRENT_MODE.endswith("-test"):
        n = 1  # ujian: papar skrip 2 (tidak ubah putaran sebenar)
    else:
        st["fz_alert_n"] = n + 1
    text = fizikal.ALERT_DOWN[n % len(fizikal.ALERT_DOWN)]
    os.makedirs(OUT, exist_ok=True)
    img = f"{OUT}/fizikal_alert.png"
    fizikal.make_card(img, data, ts)
    send(text, img, "alert-fizikal", closing=False)
    if not CURRENT_MODE.endswith("-test"):
        st["fz_alert_at"] = now_my().isoformat()


def mode_semangat(p, st):
    """Kata semangat harian 7:09 pagi: skrip 1-100 berputar + pose Shukri (tiada AI)."""
    import semangat
    os.makedirs(OUT, exist_ok=True)
    semangat.run(st, send, OUT, test=CURRENT_MODE.endswith("-test"))


def mode_testimoni(p, st):
    import testimoni
    testimoni.run(st, send, now_my(), notify=tg_plain)


# Jadual tetap (waktu Malaysia). Alert 20-minit juga menjadi "pengawas": jika hantaran tertinggal (run tersekat di GitHub),
# ia dijalankan semula sendiri dalam tempoh 150 minit selepas masa asal.
SLOTS = [("07:09", "semangat"), ("08:09", "gap"), ("08:39", "fizikal"), ("10:09", "pgitem"), ("13:09", "berita"), ("15:09", "testimoni"), ("16:09", "jewel"),
         ("18:09", "item"), ("20:09", "info"), ("21:09", "ilmu"), ("22:39", "pgitem")]


def _since(slot, dt):
    h, m = map(int, slot.split(":"))
    return dt.hour * 60 + dt.minute - (h * 60 + m)


def mark_slot(st, mode, dt):
    done = st.setdefault("slots", {})
    today = dt.strftime("%Y-%m-%d")
    for k in [k for k in done if not k.startswith(today)]:
        del done[k]
    for slot, m in SLOTS:
        if m == mode and f"{today}|{slot}" not in done and 0 <= _since(slot, dt) <= 150:
            done[f"{today}|{slot}"] = dt.strftime("%H:%M")
            return


NAMA_SLOT = {"semangat": "Kata Semangat", "gap": "Harga GAP", "fizikal": "Harga Emas Fizikal", "pgitem": "Item PG", "berita": "Berita Emas",
             "testimoni": "Testimoni", "info": "Post Info", "jewel": "Harga PG Jewel", "item": "Item", "ilmu": "Ilmu Emas"}


def sebab_gagal(e):
    t = str(e)
    if "403" in t and "publicgold.com.my" in t:
        return "laman Public Gold menolak akses bot."
    return t[:200]


def lapor(msg):
    try:
        tg_plain(msg)
    except Exception as e:
        print("Laporan gagal tidak dapat dihantar:", e)


def semak_sumber(st):
    """Alert ke BOT SHUKRI bila sumber harga bertukar: website Public Gold boleh dibaca semula, atau website dealer (sandaran) rosak."""
    sb = st.setdefault("sumber", {"pg": "sandaran", "gagal": 0, "jewel": "sekat"})

    def maklum(teks):  # berita pulih: ikut peraturan "berjaya selepas gagal"
        kumpulan.PULIH = True
        try: tg_plain(teks)
        finally: kumpulan.PULIH = False

    now = pgfetch.SUMBER
    if now == "tiada":
        sb["gagal"] = sb.get("gagal", 0) + 1
        if sb["gagal"] == 2:  # dua semakan berturut-turut (40 minit), elak amaran palsu
            tg_plain("⚠️ Harga tak dapat dibaca: website Public Gold disekat DAN website dealer (sandaran) pun gagal. Siaran harga mungkin tidak keluar.")
    elif now:
        if sb.get("gagal", 0) >= 2:
            maklum("✅ Harga berjaya selepas dicuba semula. Siaran harga berjalan seperti biasa.")
        sb["gagal"] = 0
        if now == "rasmi" and sb.get("pg") != "rasmi":
            maklum("✅ Website Public Gold berjaya selepas dicuba semula. Harga sekarang diambil terus dari website rasmi.")
        elif now == "sandaran" and sb.get("pg") == "rasmi":
            tg_plain("⚠️ Website Public Gold tak dapat dibaca lagi. Harga sekarang diambil dari website dealer (sandaran).")
        sb["pg"] = now

    hari = now_my().strftime("%Y-%m-%d")
    if sb.get("jewel") != "ok" and sb.get("jewel_semak") != hari:  # PG Jewel: semak sekali sehari
        sb["jewel_semak"] = hari
        try:
            items.jewel_item(json.loads(json.dumps(st)))
        except Exception as e:
            print("PG Jewel masih tak boleh dibaca:", str(e)[:100])
        else:
            sb["jewel"] = "ok"
            maklum("✅ PG Jewel berjaya selepas dicuba semula. Siaran barang kemas kembali dengan maklumat penuh.")


def watchdog(p, st):
    global CURRENT_MODE
    dt = now_my()
    done = st.setdefault("slots", {})
    today = dt.strftime("%Y-%m-%d")
    for slot, m in SLOTS:
        if f"{today}|{slot}" in done or not (12 <= _since(slot, dt) <= 150):
            continue
        print(f"Pengawas: slot {slot} ({m}) belum dijalankan, jalankan sekarang")
        nama = NAMA_SLOT.get(m, m)
        if st.get("gagal_slot", {}).get(m) != today:  # sudah dilaporkan gagal: tak perlu mesej kedua sebelum cuba semula
            lapor(f"⚠️ Auto push {nama} ({slot}) tidak berjalan pada masanya. Dicuba semula sekarang.")
        done[f"{today}|{slot}"] = dt.strftime("%H:%M") + " (pengawas)"
        CURRENT_MODE = m
        kumpulan.PULIH = True  # slot ini sudah dilaporkan gagal / lewat: kejayaan pun dimaklumkan ke BOT SHUKRI
        try:
            if m in ("gap", "jewel") and not p:
                p = pgfetch.get_prices()
            MODES[m](p, st)
        except Exception as e:
            print(f"Pengawas: {m} gagal: {e}")
            lapor(f"❌ {nama} ({slot}) TIDAK DIHANTAR. Sebab: {sebab_gagal(e)}")
        finally:
            kumpulan.PULIH = False
            CURRENT_MODE = "alert"


def mode_relay(p, st):
    """Relay menunggu aktif (long-poll) supaya butang kelulusan dijawab dalam beberapa saat. RELAY_SECS ditetapkan dalam relay.yml (kumpulan sendiri); lalai 10 saat jika dijalankan dalam channel.yml."""
    import time
    secs = int(os.getenv("RELAY_SECS", "10"))
    relay.CHECKPOINT = lambda: save(STATE, st)
    t0, n = time.time(), 0
    while True:
        left = secs - (time.time() - t0)
        n += relay.run(st, tg_plain, poll=max(1, min(2, int(left))))
        if time.time() - t0 >= secs:
            break
    print(f"Relay: {n} posting disalin.")


def mode_threadscheck(p, st):
    """Semak token Threads tanpa menghantar apa-apa; sambung token."""
    if not threads.enabled():
        tg_plain("⚠️ Threads belum dikonfigurasi (THREADS_TOKEN tiada).")
        return
    try:
        who = threads.me(threads.token(st))
        info = threads.refresh(st, force=True)
        tg_plain(f"✅ Threads bersambung: @{who.get('username')} ({info}). Tiada apa dihantar.")
    except Exception as e:
        tg_plain(f"⚠️ Token Threads bermasalah: {e}")


def mode_threadstest(p, st):
    """Satu post ujian sebenar ke Threads (teks sahaja)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        os.makedirs(OUT, exist_ok=True)
        ip = f"{OUT}/threads-test.png"
        im = Image.new("RGB", (1080, 1080), (120, 10, 20))
        d = ImageDraw.Draw(im)
        d.rectangle([30, 30, 1050, 1050], outline=(212, 175, 55), width=8)
        try:
            f = ImageFont.truetype("Poppins-Bold.ttf", 70)
        except Exception:
            f = ImageFont.load_default()
        d.text((540, 540), "UJIAN GAMBAR THREADS\nshukriee.com", fill=(240, 210, 120), font=f, anchor="mm", align="center")
        im.save(ip)
        r = threads.post(st, "Ujian post bergambar dari bot Public Gold ✅ (akan dipadam)", ip)
        tg_plain(f"✅ Post ujian Threads berjaya dihantar. ID: {r.get('id')}")
    except Exception as e:
        tg_plain(f"⚠️ Post ujian Threads gagal: {e}")


def mode_threadscasual(p, st):
    """Ujian: tulis semula satu contoh berita jadi teks Threads santai; hasil ke Telegram peribadi sahaja (tiada post awam)."""
    sample = ("[BERITA EMAS]\n\nKENAPA HARGA EMAS JATUH DI BAWAH $4,000?\n\nHarga emas jatuh di bawah $4,000 setiap auns pada Jumaat lalu, "
              "paras terendah dalam 12 bulan. Ahli pasaran kata pelabur jual emas untuk dapatkan tunai, selepas saham teknologi merudum.\n\n"
              "Kadar faedah tinggi juga menekan emas kerana emas tidak membayar faedah. Pasaran kini menunggu keputusan Bank Pusat AS (Fed) pada Disember.")
    try:
        t = threads.casual(sample)
        tg_plain("Contoh teks Threads (ujian, tidak dipost):\n\n" + (t or "(KOSONG - ANTHROPIC_API_KEY tiada?)"))
    except Exception as e:
        tg_plain(f"⚠️ Ujian penulisan semula gagal: {str(e)[:400]}")


def mode_beritathreads(p, st):
    """Berita ke Threads SAHAJA (tiada WhatsApp / Telegram Channel / Facebook). Boleh beri url artikel."""
    import news

    def only_threads(text, image=None, label="post", closing=True):
        t = threads.PRESET or threads.casual(text) or ""
        if not t:
            tg_plain("⚠️ Threads: teks santai kosong, tidak dihantar.")
            return
        try:
            threads.post(st, t, image)
            tg_plain("✅ Berita sudah dihantar ke Threads sahaja.\n\n" + t)
        except Exception as e:
            tg_plain(f"⚠️ Gagal hantar ke Threads: {e}")
            raise

    news.run(st, only_threads, now_my(), notify=tg_plain)


def mode_gapthreads(p, st):
    """Ujian: harga GAP ke Threads SAHAJA (tiada perubahan state, tiada hantaran lain)."""
    price = p["gap_rm_per_gram"]
    prev = st["gap"].get("last_post") or price
    text, img = gap_text_and_card(p, st, price - prev, fmt_dt(now_my()), base=prev)
    try:
        threads.post(st, threads.gap_text(text), img)
        tg_plain("✅ Harga GAP sudah dihantar ke Threads sahaja.")
    except Exception as e:
        tg_plain(f"⚠️ Gagal hantar harga GAP ke Threads: {e}")


def mode_igcheck(p, st):
    """Semak token Instagram tanpa menghantar apa-apa."""
    if not instagram.enabled():
        tg_plain("⚠️ Instagram belum dikonfigurasi (IG_TOKEN tiada).")
        return
    try:
        who = instagram.me()
        tg_plain(f"✅ Instagram bersambung: @{who.get('username')} (id {who.get('id')}). Tiada apa dihantar.")
    except Exception as e:
        tg_plain(f"⚠️ Token Instagram bermasalah: {e}")


def mode_gapig(p, st):
    """Ujian: harga GAP ke Instagram SAHAJA (tiada perubahan state, tiada hantaran lain)."""
    price = p["gap_rm_per_gram"]
    prev = st["gap"].get("last_post") or price
    text, img = gap_text_and_card(p, st, price - prev, fmt_dt(now_my()), base=prev)
    try:
        instagram.post(text, img)
        tg_plain("✅ Harga GAP sudah dihantar ke Instagram sahaja.")
    except Exception as e:
        tg_plain(f"⚠️ Gagal hantar harga GAP ke Instagram: {e}")


def mode_beritaig(p, st):
    """Berita ke Instagram SAHAJA. Boleh beri url artikel."""
    import news

    def only_ig(text, image=None, label="post", closing=True):
        t = text
        if not t or not image:
            tg_plain("⚠️ Instagram: teks atau gambar tiada, tidak dihantar.")
            return
        try:
            instagram.post(t, image)
            tg_plain("✅ Berita sudah dihantar ke Instagram sahaja.\n\n" + t)
        except Exception as e:
            tg_plain(f"⚠️ Gagal hantar ke Instagram: {e}")
            raise

    news.run(st, only_ig, now_my(), notify=tg_plain)


def mode_igdiag(p, st):
    """Diagnosis token Instagram (tiada post)."""
    try:
        tg_plain("🔎 Diagnosis Instagram:\n\n" + instagram.diag())
    except Exception as e:
        tg_plain(f"⚠️ Diagnosis gagal: {e}")


MODES = {"info": mode_info, "info-test": mode_info, "ig-diag": mode_igdiag, "gapig-test": mode_gapig, "berita-ig": mode_beritaig, "ig-check": mode_igcheck, "gapthreads-test": mode_gapthreads, "berita-threads": mode_beritathreads, "threads-casual-test": mode_threadscasual, "threads-test": mode_threadstest, "threads-check": mode_threadscheck, "fb-check": mode_fbcheck, "relay": mode_relay, "pinjadual": mode_pinjadual, "wa-channels": mode_wa_channels, "wa-offline": mode_wa_offline, "tg-cleanup": mode_tg_cleanup, "tg-simplify": mode_tg_simplify, "tg-frame": mode_tg_frame, "berita": mode_berita, "berita-test": mode_berita, "fizikal": mode_fizikal, "fizikal-test": mode_fizikal, "fizikal-alert-test": mode_fizikal_alert, "semangat": mode_semangat, "semangat-test": mode_semangat, "testimoni": mode_testimoni, "testimoni-test": mode_testimoni, "testimoni-check": mode_testimoni, "gap": mode_gap, "jewel": mode_jewel, "alert": mode_alert, "ilmu": mode_ilmu, "item": mode_item, "pgitem": mode_pgitem, "pgitem-test": mode_pgitem, "jewel-lama-test": mode_jewellama, "pgitem-all": mode_pgitem,
         "item-jewel": lambda p, st: mode_item(p, st, "jewel"),
         "item-mall": lambda p, st: mode_item(p, st, "mall")}

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    # cron luar masih memanggil "gap" pada 8:09 malam: alihkan ke post info
    if mode == "gap" and INFO_MALAM and now_my().hour == 20 and now_my().minute < 40:
        mode = "info"
    if mode not in MODES:
        sys.exit(f"Mod mesti salah satu: {', '.join(MODES)}")
    st = load(STATE, {})
    st.setdefault("gap", {"last_post": None, "last_alert": None,
                          "low": {"price": 548, "date": "2026-11-01"},
                          "high": {"price": 764, "date": "2026-01-29"}})
    seed_history(st)
    CURRENT_MODE = mode
    _ST = st
    try:
        try:
            prices = pgfetch.get_prices() if mode in ("gap", "jewel", "alert", "gapthreads-test", "gapig-test") else {}
        except Exception as e:
            if mode != "alert":
                raise
            prices = {}
            hari = now_my().strftime("%Y-%m-%d")
            if st.get("laman_err") != hari:  # sekali sehari sahaja (semakan ini berjalan setiap 20 minit)
                st["laman_err"] = hari
                lapor(f"⚠️ Alert harga tergendala hari ini. Sebab: {sebab_gagal(e)}")
        kumpulan.PULIH = st.get("gagal_slot", {}).get(mode) == now_my().strftime("%Y-%m-%d")
        try:
            MODES[mode](prices, st)
        finally:
            kumpulan.PULIH = False
        st.get("gagal_slot", {}).pop(mode, None)
    except Exception as e:
        if mode in NAMA_SLOT:
            st.setdefault("gagal_slot", {})[mode] = now_my().strftime("%Y-%m-%d")
            lapor(f"❌ {NAMA_SLOT[mode]} ({now_my():%H:%M}) TIDAK DIHANTAR. Sebab: {sebab_gagal(e)}\nAkan dicuba semula sekali lagi.")
        save(STATE, st)
        raise
    if mode == "alert":
        try:
            semak_sumber(st)
        except Exception as e:
            print("Semak sumber gagal:", str(e)[:150])
        watchdog(prices, st)
        if threads.enabled():
            try:
                threads.refresh(st)
            except Exception as e:
                if st.get("threads_err") != now_my().strftime("%Y-%m-%d"):
                    st["threads_err"] = now_my().strftime("%Y-%m-%d")
                    wa_notify(f"⚠️ Token Threads gagal disambung: {e}\nJika berterusan, jana token baharu dan kemas kini THREADS_TOKEN di GitHub.")
    elif not mode.endswith("-test") and mode != "wa-channels":
        mark_slot(st, mode, now_my())
    save(STATE, st)
