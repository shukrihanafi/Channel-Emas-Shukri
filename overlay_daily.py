"""Video overlay automatik 2 kali sehari (07:39 dan 22:09 MYT): bina -> tunggu -> siar ke semua platform melalui laluan auto-push sedia ada.
Mod:  test = bina dan hantar ke DM Shukri sahaja (tiada siaran).   live = bina dan siar (hanya jika data/overlay_state.json "live": true).
"""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import os, sys, json, time, random, subprocess, datetime, requests
import overlay_auto as OA
import overlay_cmd as OC

MYT = datetime.timezone(datetime.timedelta(hours=8)); SF = "data/overlay_state.json"
AWAL = False  # True semasa pratonton awal (kegagalannya bukan kegagalan siaran)
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", ""); CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")


def now(): return datetime.datetime.now(MYT)


def tg(method, files=None, **kw):
    return requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", data={"chat_id": CHAT, **kw}, files=files, timeout=(10, 300))


def chat_video():
    """Pratonton, caption dan notis overlay ke kumpulan MEDIA APPROVAL (Shukri 31/12); chat bot jika belum didaftar."""
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "main"])
        r = subprocess.run(["git", "show", "origin/main:data/state.json"], capture_output=True, text=True)
        return str(json.loads(r.stdout).get("relay", {}).get("video_chat") or CHAT)
    except Exception:
        return CHAT


def alert(msg):
    print(msg, flush=True)
    try: tg("sendMessage", text="⚠️ Video overlay harian: " + msg)
    except Exception as e: print("alert gagal", e)
    if not AWAL and "tetap akan disiar" not in msg:  # tandakan slot ini pernah gagal, supaya kejayaan cubaan semula dimaklumkan
        try:
            t = datetime.datetime.now(MYT); st = load_state()
            st.setdefault("gagal", {})["pagi" if t.hour < 12 else "malam"] = t.date().isoformat(); save_state(st)
        except Exception as e: print("tanda gagal tak disimpan", type(e).__name__)


def load_state():
    return json.load(open(SF)) if os.path.exists(SF) else {"live": False}


def save_state(st):
    json.dump(st, open(SF, "w"), ensure_ascii=False, indent=2)
    for _ in range(6):
        subprocess.run(["git", "add", SF]); subprocess.run(["git", "-c", "user.name=channel-bot", "-c", "user.email=bot@users.noreply.github.com", "commit", "-q", "-m", "overlay: kemas kini keadaan"])
        subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"])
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


def arahan(key):
    """Arahan Batal/Ubah dari Telegram (ditulis oleh relay ke main)."""
    subprocess.run(["git", "fetch", "-q", "origin", "main"])
    r = subprocess.run(["git", "show", f"origin/main:{OC.FAIL}"], capture_output=True, text=True)
    try: return json.loads(r.stdout).get(key, {})
    except ValueError: return {}


MESEJ = {}  # key -> mesej pratonton; mesej yang sama dipakai untuk siaran (Shukri 1/1/2027: satu video sahaja)


def pratonton(od, v, key, jam, nota=""):
    texts = json.load(open(f"{od}/teks.json"))
    cap = (f"🎬 Video overlay (AUTO POST) {nota}akan disiar {jam}.\nTak tekan apa-apa = auto post.\n\n"
           + "\n".join(f"{i}. {t.replace('*', '')}" for i, t in enumerate(texts, 1)) + f"\n\nKod: {key}")[:1024]
    chat = chat_video()
    lama = MESEJ.get(key) or (load_state().get("siap", {}).get(key) or {}).get("msg")
    for i in range(3):  # pratonton gagal TIDAK boleh menghentikan siaran
        try:
            with open(v, "rb") as f:
                if lama:  # ayat diubah: ganti video dalam mesej yang sama
                    media = {"type": "video", "media": "attach://v", "caption": cap, "supports_streaming": True}
                    r = tg("editMessageMedia", files={"v": f}, chat_id=lama["chat"], message_id=lama["mid"], media=json.dumps(media), reply_markup=json.dumps(OC.keyboard(key)))
                    if 400 <= r.status_code < 500:
                        lama = None; continue  # mesej lama tiada: hantar yang baharu
                else:
                    r = tg("sendVideo", files={"video": f}, chat_id=chat, caption=cap, supports_streaming="true", reply_markup=json.dumps(OC.keyboard(key)))
            if r.status_code == 200:
                res = r.json().get("result", {}); vd = res.get("video") or {}
                MESEJ[key] = {"chat": (res.get("chat") or {}).get("id"), "mid": res.get("message_id"), "fid": vd.get("file_id"), "size": vd.get("file_size") or 0}
                tunjuk_caption(od, key, jam, res.get("message_id"), MESEJ[key]["chat"])
                return vd.get("file_id")
            if 400 <= r.status_code < 500: chat = CHAT  # kumpulan ditolak Telegram: jatuh balik ke chat bot
        except requests.RequestException as e:
            print("pratonton cubaan", i + 1, "gagal:", type(e).__name__, flush=True)
        time.sleep(10)
    alert("pratonton tak dapat dihantar (video tetap akan disiar).")


def tunjuk_caption(od, key, jam, mid, chat):
    """Caption siaran penuh di bawah video pratonton (balas mesej ini untuk menukarnya)."""
    try:
        cap = arahan(key).get("caption") or open(f"{od}/caption.txt", encoding="utf-8").read()
        tg("sendMessage", chat_id=chat, reply_to_message_id=mid,
           text=f"📝 CAPTION VIDEO OVERLAY ({jam}), akan disiar begini:\n\n{cap}\n\nNak tukar? REPLY mesej ini dengan caption baru.\nKod: {key}")
    except Exception as e:
        print("caption pratonton tak dapat dihantar:", type(e).__name__)


def simpan_siap(key, fid, od, cap, teks, aids, theme_i, style, cta_i, seed):
    """Ingat video yang sudah dipratonton (rujukan fail Telegram), supaya yang disiar SAMA tepat."""
    if not fid: return False
    subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"]); st = load_state()
    siap = st.get("siap", {})
    siap[key] = {"fid": fid, "cap": cap, "teks": teks, "aids": aids, "theme_i": theme_i, "style": style, "cta_i": cta_i, "seed": seed,
                 "baris": json.load(open(f"{od}/teks.json")), "msg": MESEJ.get(key)}
    st["siap"] = {k: siap[k] for k in sorted(siap)[-6:]}
    return save_state(st)


def ambil_siap(st, key, dulu):
    """Muat turun video yang sudah dipratonton. None jika tiada, ayat sudah diubah, atau gagal dimuat turun."""
    s = st.get("siap", {}).get(key)
    if not s or s.get("teks") != dulu: return None
    try:
        r = requests.get(f"https://api.telegram.org/bot{TOKEN}/getFile", params={"file_id": s["fid"]}, timeout=(10, 60)).json()
        data = requests.get(f"https://api.telegram.org/file/bot{TOKEN}/{r['result']['file_path']}", timeout=(10, 300))
        data.raise_for_status()
        od = "out/d"; os.makedirs(od, exist_ok=True)
        with open(f"{od}/video.mp4", "wb") as f: f.write(data.content)
        with open(f"{od}/caption.txt", "w", encoding="utf-8") as f: f.write(s["cap"])
        with open(f"{od}/teks.json", "w", encoding="utf-8") as f: json.dump(s["baris"], f, ensure_ascii=False)
        return od, s
    except Exception as e:
        print("video pratonton tak dapat dimuat turun:", type(e).__name__)
        return None


def semak(v, cap):
    size = os.path.getsize(v) / 1048576; dur, kinds, vs = probe(v)
    if not (18 <= dur <= 25) or "audio" not in kinds or size > 19.5 or (vs.get("width"), vs.get("height")) != (1080, 1920) or len(cap) > 1024 or not cap.startswith("Amboi"):
        return f"tempoh {dur:.0f}s, {size:.1f}MB, audio={'audio' in kinds}"


def bina(st, today, slot, mode):
    """Bina video untuk satu slot. Pratonton awal dan siaran sebenar guna pilihan yang sama."""
    n = OA.prep_pool(); lines = json.load(open("overlay_lines.json")); print("item album bersama analisis:", n)
    day = datetime.date.fromisoformat(today).toordinal(); rnd = random.Random(day * 2 + (slot == "malam"))
    theme_i = int(st.get("theme_n", 0)) % len(lines)
    try:  # tema ikut laporan (kebanyakan evergreen); jika tiada berat, kekal turutan lama
        import tema_minggu
        ti = tema_minggu.pilih(lines, st, json.load(open("laporan_state.json", encoding="utf-8")), f"{today}-{slot}")
        if ti is not None and mode == "live": theme_i = ti
    except Exception as e: print("tema minggu tak dipakai:", str(e)[:80])
    od = "out/d"; os.makedirs(od, exist_ok=True)
    cta_i = int(st.get("theme_n", 0)); seed = f"{today}-{slot}"
    if mode == "test":  # setiap ujian: tema, visual dan CTA lain
        k = int(os.environ.get("GITHUB_RUN_NUMBER", "1")); theme_i = (theme_i + k) % len(lines); cta_i = k; seed = f"{today}-{k}"
    style = theme_i % len(OA.R.STYLES)  # 10 gaya font dipusing ikut turutan (satu video satu font)
    aids = None
    dulu = (arahan(f"{today}-{slot}").get("teks") or {}) if mode == "live" else {}  # ayat yang ditulis awal di Telegram
    for days in (21, 14, 10, 6, 3, 1, -1):  # Shukri: boleh ulang selepas 3 minggu; longgarkan jika visual tak cukup
        cut = (datetime.datetime.fromisoformat(today) - datetime.timedelta(days=days)).date().isoformat()
        used = {a: d for a, d in st.get("used", {}).items() if days >= 0 and d >= cut}
        try: aids = OA.compose(seed, theme_i, style, set(), od, excl_aid=set(used), cta_i=cta_i, teks=dulu); break
        except SystemExit as e:
            if "visual" not in str(e): raise
    if aids is None: return None
    return aids, dulu, od, theme_i, style, cta_i, seed, used


def pratonton_awal(key):
    """Bina pratonton serta-merta selepas Shukri tulis ayat (tidak menyiar, tidak mengubah keadaan)."""
    global AWAL
    AWAL = True
    today, slot = key.rsplit("-", 1)
    (h, m), dahulu = SLOTS[slot][0], {"pagi": "malam", "malam": "pagi"}[slot]
    d0 = datetime.date.fromisoformat(today) - datetime.timedelta(days=slot == "pagi")
    t0 = datetime.datetime(d0.year, d0.month, d0.day, *SLOTS[dahulu][0], tzinfo=MYT)
    # video sebelumnya mesti disiar dulu supaya tema/visual pratonton sama dengan siaran sebenar
    while True:
        subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"]); st = load_state()
        if st.get("done", {}).get(dahulu) == d0.isoformat() or now() > t0 + datetime.timedelta(minutes=3) or now() < t0 - datetime.timedelta(hours=1): break
        time.sleep(30)
    if st.get("done", {}).get(slot) == today or arahan(key).get("batal"): return
    ada = st.get("siap", {}).get(key)
    if ada and ada.get("teks") == (arahan(key).get("teks") or {}): print("pratonton sudah dihantar"); return
    if st.get("done", {}).get(dahulu) != d0.isoformat() and now() < t0: st["theme_n"] = int(st.get("theme_n", 0)) + 1  # video sebelum ini akan guna satu tema dulu
    if not os.path.exists("out/poolraw.json"): alert("senarai analisis album belum ada."); return
    B = bina(st, today, slot, "live")
    if B is None: alert("visual tak cukup untuk pratonton."); return
    aids, dulu, od, theme_i, style, cta_i, seed, _ = B
    v = f"{od}/video.mp4"; cap = open(f"{od}/caption.txt", encoding="utf-8").read()
    salah = semak(v, cap)
    if salah: alert(f"pratonton gagal semakan ({salah})."); return
    fid = pratonton(od, v, key, f"{'7:39 pagi' if slot == 'pagi' else '10:09 malam'}, {int(today[8:])}/{int(today[5:7])}", "(pratonton awal) ")
    simpan_siap(key, fid, od, cap, dulu, aids, theme_i, style, cta_i, seed)


def main(mode):
    st = load_state(); today = now().date().isoformat(); slot = slot_now(now())
    if mode == "live":
        if not st.get("live"): print("belum dihidupkan (menunggu persetujuan bingkai/video ujian)"); return
        if not slot: print("di luar waktu slot"); return
        if st.get("done", {}).get(slot) == today: print("slot", slot, "hari ini sudah disiar"); return
    lama = None
    if mode == "live":
        lama = ambil_siap(st, f"{today}-{slot}", arahan(f"{today}-{slot}").get("teks") or {})
    if lama:  # sudah dipratonton: siar video yang SAMA, tak perlu bina atau hantar semula
        od, s = lama
        aids, dulu, theme_i, style, cta_i, seed = s["aids"], s["teks"], s["theme_i"], s["style"], s["cta_i"], s["seed"]
        cut = (datetime.date.fromisoformat(today) - datetime.timedelta(days=21)).isoformat()
        used = {a: d for a, d in st.get("used", {}).items() if d >= cut}
    else:
        if not os.path.exists("out/poolraw.json"): alert("senarai analisis album belum ada, hari ini dilangkau."); return
        B = bina(st, today, slot, mode)
        if B is None: alert("visual lulus tak cukup, tidak disiar."); return
        aids, dulu, od, theme_i, style, cta_i, seed, used = B
    v = f"{od}/video.mp4"; cap = open(f"{od}/caption.txt", encoding="utf-8").read()
    salah = semak(v, cap)
    if salah: alert(f"video gagal semakan ({salah}). Tidak disiar."); return
    if mode == "test":
        r = tg("sendVideo", files={"video": open(v, "rb")}, caption=cap, supports_streaming="true"); print("video ujian dihantar", r.status_code); return
    # tunggu masa siar sambil dengar arahan Telegram; lalai = siar
    h, m = SLOTS[slot][0]; t = now(); target = t.replace(hour=h, minute=m, second=0, microsecond=0)
    key = f"{today}-{slot}"; jam = "07:39" if slot == "pagi" else "22:09"; dipakai = dict(dulu)
    if not lama:
        simpan_siap(key, pratonton(od, v, key, jam), od, cap, dulu, aids, theme_i, style, cta_i, seed)
    while True:
        c = arahan(key); teks = c.get("teks") or {}
        if teks != dipakai and not c.get("batal"):
            dipakai = dict(teks)
            try:
                if lama:
                    OA.prep_pool()
                baru = OA.compose(seed, theme_i, style, set(), od, excl_aid=set(used), cta_i=cta_i, teks=teks)
                ncap = open(f"{od}/caption.txt", encoding="utf-8").read(); salah = semak(v, ncap)
                if salah: raise RuntimeError(salah)
                aids, cap = baru, ncap
                simpan_siap(key, pratonton(od, v, key, jam, "(ayat baharu) "), od, cap, dipakai, aids, theme_i, style, cta_i, seed)
                target = max(target, now() + datetime.timedelta(minutes=3))
            except (Exception, SystemExit) as e:
                alert(f"ayat baharu tak dapat dibina ({str(e)[:80]}), video ini TIDAK disiar."); c = {"batal": True}
                st = load_state(); st.setdefault("done", {})[slot] = today; save_state(st); return
            continue
        if now() >= target: break
        time.sleep(min(30, max(1, (target - now()).total_seconds())))
    if c.get("caption"): cap = c["caption"]  # caption yang Shukri ubah di Telegram
    if c.get("batal"):
        subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"]); st = load_state()
        st.setdefault("done", {})[slot] = today; st["theme_n"] = int(st.get("theme_n", 0)) + 1; save_state(st)
        tg("sendMessage", chat_id=chat_video(), text=f"❌ Video overlay {jam} dibatalkan, tidak disiar."); return
    subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"]); st = load_state()
    if not st.get("live") or st.get("done", {}).get(slot) == today: print("dimatikan atau sudah disiar"); return
    st.setdefault("done", {})[slot] = today; st["theme_n"] = int(st.get("theme_n", 0)) + 1; st["styles"] = (st.get("styles", []) + [style])[-12:]
    used = st.get("used", {})
    for x in aids: used[x] = today
    st["used"] = used
    try: st["tema_lalu"] = (st.get("tema_lalu", []) + [json.load(open("overlay_lines.json"))[theme_i]["id"]])[-60:]
    except Exception as e: print("tema_lalu tak disimpan", e)
    if slot == "pagi":  # ayat disimpan untuk carousel dua hari kemudian
        try:
            ay = st.get("ayat", {}); ay[today] = json.load(open(f"{od}/teks.json")); st["ayat"] = {k: ay[k] for k in sorted(ay)[-10:]}
            tm = json.load(open("overlay_lines.json"))[theme_i]; tj = st.get("tajuk", {})
            if ay[today][0] == tm["hook"]: tj[today] = [tm["t1"], tm["t2"]]  # ayat tema: guna tajuk tema untuk kulit
            st["tajuk"] = {k: tj[k] for k in sorted(tj)[-10:]}
        except Exception as e: print("ayat tak disimpan", e)
    if not save_state(st): alert("tak dapat simpan keadaan, tidak disiar supaya tak berganda."); return
    m = MESEJ.get(key) or (st.get("siap", {}).get(key) or {}).get("msg")
    guna = ["--msg", f"{m['chat']},{m['mid']},{m['fid']},{m['size']}"] if m and m.get("fid") and m.get("size") == os.path.getsize(v) else []  # saiz sama = video yang sama
    rc = subprocess.run([sys.executable, "send_for_approval.py", v, cap, "--auto", "--overlay", *guna]).returncode
    if rc != 0: alert("hantar ke giliran siaran gagal. Sila semak GitHub Actions.")
    else:
        print("dihantar ke giliran siaran")
        if st.get("gagal", {}).get(slot) == today:
            tg("sendMessage", text=f"✅ Video overlay {jam} berjaya selepas dicuba semula. Disiar pada jamnya.")


if __name__ == "__main__":
    try: pratonton_awal(sys.argv[2]) if sys.argv[1] == "pratonton" else main(sys.argv[1])
    except SystemExit: raise
    except Exception as e:
        alert(f"ralat tak dijangka: {str(e)[:200]}"); raise
