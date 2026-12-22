"""Video overlay automatik 2 kali sehari (07:39 dan 22:09 MYT): bina -> tunggu -> siar ke semua platform melalui laluan auto-push sedia ada.
Mod:  test = bina dan hantar ke DM Shukri sahaja (tiada siaran).   live = bina dan siar (hanya jika data/overlay_state.json "live": true).
"""
import os, sys, json, time, random, subprocess, datetime, requests
import overlay_auto as OA

MYT = datetime.timezone(datetime.timedelta(hours=8)); SF = "data/overlay_state.json"
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", ""); CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")


def now(): return datetime.datetime.now(MYT)


def tg(method, files=None, **kw):
    return requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", data={"chat_id": CHAT, **kw}, files=files, timeout=(10, 300))


def alert(msg):
    print(msg, flush=True)
    try: tg("sendMessage", text="⚠️ Video overlay harian: " + msg)
    except Exception as e: print("alert gagal", e)


def load_state():
    return json.load(open(SF)) if os.path.exists(SF) else {"live": False}


def save_state(st):
    json.dump(st, open(SF, "w"), ensure_ascii=False, indent=2)
    for _ in range(6):
        subprocess.run(["git", "add", SF]); subprocess.run(["git", "-c", "user.name=channel-bot", "-c", "user.email=bot@users.noreply.github.com", "commit", "-q", "-m", "overlay: kemas kini keadaan"])
        subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"])
        if subprocess.run(["git", "push", "-q", "origin", "HEAD:main"]).returncode == 0: return True
        time.sleep(5)
    return False


def probe(p):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration", "-of", "json", p], capture_output=True, text=True).stdout)
    return float(j["format"]["duration"]), [s["codec_type"] for s in j["streams"]], j["streams"][0]


# slot: (masa siar, awal tetingkap, akhir tetingkap). Siar seminit awal supaya relay menyiarkan tepat pada xx:09/xx:39.
SLOTS = {"pagi": ((7, 38), (4, 0), (10, 0)), "malam": ((22, 8), (20, 0), (23, 50))}


def slot_now(t):
    for name, (_, a, b) in SLOTS.items():
        if datetime.time(*a) <= t.time() <= datetime.time(*b): return name
    return None


def main(mode):
    st = load_state(); today = now().date().isoformat(); slot = slot_now(now())
    if mode == "live":
        if not st.get("live"): print("belum dihidupkan (menunggu persetujuan bingkai/video ujian)"); return
        if not slot: print("di luar waktu slot"); return
        if st.get("done", {}).get(slot) == today: print("slot", slot, "hari ini sudah disiar"); return
    if not os.path.exists("out/poolraw.json"): alert("senarai analisis album belum ada, hari ini dilangkau."); return
    n = OA.prep_pool(); lines = json.load(open("overlay_lines.json")); print("item album bersama analisis:", n)
    day = datetime.date.fromisoformat(today).toordinal(); rnd = random.Random(day * 2 + (slot == "malam"))
    theme_i = int(st.get("theme_n", 0)) % len(lines)
    recent = st.get("styles", [])[-6:]; style = rnd.choice([s for s in range(len(OA.R.STYLES)) if s not in recent] or list(range(len(OA.R.STYLES))))
    od = "out/d"; os.makedirs(od, exist_ok=True)
    cta_i = int(st.get("theme_n", 0)); seed = f"{today}-{slot}"
    if mode == "test":  # setiap ujian: tema, visual dan CTA lain
        k = int(os.environ.get("GITHUB_RUN_NUMBER", "1")); theme_i = (theme_i + k) % len(lines); cta_i = k; seed = f"{today}-{k}"
    aids = None
    for days in (21, 14, 10, 6, 3, 1, -1):  # Shukri: boleh ulang selepas 3 minggu; longgarkan jika visual tak cukup
        cut = (now() - datetime.timedelta(days=days)).date().isoformat()
        used = {a: d for a, d in st.get("used", {}).items() if days >= 0 and d >= cut}
        try: aids = OA.compose(seed, theme_i, style, set(), od, excl_aid=set(used), cta_i=cta_i); break
        except SystemExit as e:
            if "visual" not in str(e): raise
    if aids is None: alert("visual lulus tak cukup, tidak disiar."); return
    v = f"{od}/video.mp4"; cap = open(f"{od}/caption.txt", encoding="utf-8").read(); size = os.path.getsize(v) / 1048576; dur, kinds, vs = probe(v)
    if not (18 <= dur <= 25) or "audio" not in kinds or size > 19.5 or (vs.get("width"), vs.get("height")) != (1080, 1920) or len(cap) > 1024 or not cap.startswith("Amboi"):
        alert(f"video gagal semakan (tempoh {dur:.0f}s, {size:.1f}MB, audio={'audio' in kinds}). Tidak disiar."); return
    # ringkasan bingkai ke DM peribadi (bukan ke channel)
    try:
        fr = sorted(f for f in os.listdir(od) if f.startswith("f") and f.endswith(".jpg"))
        import cv2, numpy as np
        im = np.hstack([cv2.imread(f"{od}/{f}") for f in fr]); cv2.imwrite(f"{od}/sheet.jpg", im)
        tg("sendPhoto", files={"photo": open(f"{od}/sheet.jpg", "rb")}, caption=f"Bingkai video overlay {today} ({'UJIAN' if mode == 'test' else 'akan disiar ' + ('07:39' if slot == 'pagi' else '22:09')}), tema {lines[theme_i]['id']}, gaya {style}")
    except Exception as e: print("bingkai gagal", e)
    if mode == "test":
        r = tg("sendVideo", files={"video": open(v, "rb")}, caption=cap, supports_streaming="true"); print("video ujian dihantar", r.status_code); return
    # tunggu masa siar
    h, m = SLOTS[slot][0]; t = now(); target = t.replace(hour=h, minute=m, second=0, microsecond=0)
    if t < target: time.sleep((target - t).total_seconds())
    subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"]); st = load_state()
    if not st.get("live") or st.get("done", {}).get(slot) == today: print("dimatikan atau sudah disiar"); return
    st.setdefault("done", {})[slot] = today; st["theme_n"] = int(st.get("theme_n", 0)) + 1; st["styles"] = (st.get("styles", []) + [style])[-12:]
    used = st.get("used", {})
    for x in aids: used[x] = today
    st["used"] = used
    if not save_state(st): alert("tak dapat simpan keadaan, tidak disiar supaya tak berganda."); return
    rc = subprocess.run([sys.executable, "send_for_approval.py", v, cap, "--auto"]).returncode
    if rc != 0: alert("hantar ke giliran siaran gagal. Sila semak GitHub Actions.")
    else: print("dihantar ke giliran siaran")


if __name__ == "__main__":
    try: main(sys.argv[1])
    except SystemExit: raise
    except Exception as e:
        alert(f"ralat tak dijangka: {str(e)[:200]}"); raise
