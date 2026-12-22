"""Video overlay harian automatik: bina -> tunggu 19:38 MYT -> siar ke semua platform melalui laluan auto-push sedia ada.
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


def main(mode):
    st = load_state(); today = now().date().isoformat()
    if mode == "live":
        if not st.get("live"): print("belum dihidupkan (menunggu persetujuan bingkai/video ujian)"); return
        if st.get("last_date") == today: print("hari ini sudah disiar"); return
    if not os.path.exists("out/poolraw.json"): alert("senarai analisis album belum ada, hari ini dilangkau."); return
    n = OA.prep_pool(); lines = json.load(open("overlay_lines.json")); print("item album bersama analisis:", n)
    day = datetime.date.fromisoformat(today).toordinal(); rnd = random.Random(day)
    theme_i = int(st.get("theme_n", 0)) % len(lines)
    recent = st.get("styles", [])[-6:]; style = rnd.choice([s for s in range(len(OA.R.STYLES)) if s not in recent] or list(range(len(OA.R.STYLES))))
    cut = (now() - datetime.timedelta(days=20)).date().isoformat(); used = {a: d for a, d in st.get("used", {}).items() if d >= cut}
    od = "out/d"; os.makedirs(od, exist_ok=True)
    cta_i = int(st.get("theme_n", 0)); seed = today
    if mode == "test":  # setiap ujian: tema, visual dan CTA lain
        k = int(os.environ.get("GITHUB_RUN_NUMBER", "1")); theme_i = (theme_i + k) % len(lines); cta_i = k; seed = f"{today}-{k}"
    aids = OA.compose(seed, theme_i, style, set(), od, excl_aid=set(used), cta_i=cta_i)
    v = f"{od}/video.mp4"; cap = open(f"{od}/caption.txt", encoding="utf-8").read(); size = os.path.getsize(v) / 1048576; dur, kinds, vs = probe(v)
    if not (20 <= dur <= 45) or "audio" not in kinds or size > 19.5 or (vs.get("width"), vs.get("height")) != (1080, 1920) or len(cap) > 1024 or not cap.startswith("Amboi"):
        alert(f"video gagal semakan (tempoh {dur:.0f}s, {size:.1f}MB, audio={'audio' in kinds}). Tidak disiar."); return
    # ringkasan bingkai ke DM peribadi (bukan ke channel)
    try:
        fr = sorted(f for f in os.listdir(od) if f.startswith("f") and f.endswith(".jpg"))
        import cv2, numpy as np
        im = np.hstack([cv2.imread(f"{od}/{f}") for f in fr]); cv2.imwrite(f"{od}/sheet.jpg", im)
        tg("sendPhoto", files={"photo": open(f"{od}/sheet.jpg", "rb")}, caption=f"Bingkai video overlay {today} ({'UJIAN' if mode == 'test' else 'akan disiar 19:39'}), tema {lines[theme_i]['id']}, gaya {style}")
    except Exception as e: print("bingkai gagal", e)
    if mode == "test":
        r = tg("sendVideo", files={"video": open(v, "rb")}, caption=cap, supports_streaming="true"); print("video ujian dihantar", r.status_code); return
    # tunggu masa siar
    t = now(); target = t.replace(hour=19, minute=38, second=0, microsecond=0)
    if t > t.replace(hour=21, minute=0): alert("terlalu lewat (selepas 9 malam), hari ini dilangkau."); return
    if t < target: time.sleep((target - t).total_seconds())
    st["last_date"] = today; st["theme_n"] = int(st.get("theme_n", 0)) + 1; st["styles"] = (st.get("styles", []) + [style])[-12:]
    for a in aids: used[a] = today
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
