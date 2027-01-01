"""Hantar video siap ke chat KHAS video Shukri (kumpulan peribadi didaftar dengan /video; jika belum didaftar, ke DM). Bukan ke channel.

Guna:  TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... python send_for_approval.py video.mp4 "caption" [--auto] [--tiktok none]
  (tanpa --auto)  video ada butang Approve / Jadual / Tolak; tiada apa disiar sehingga butang ditekan.
  --auto          Shukri minta 'auto post / terus post / approve': video dihantar ke DM tanpa butang (ditanda
                  'Auto-push'), dimasukkan terus ke giliran siaran 5 platform (data/state.json, push ke GitHub).
  --tiktok none   (dengan --auto) langkau peringatan TikTok. Lalai: selepas siar ke 5 platform, bot hantar peringatan TikTok manual
                  + caption siap salin ke DM (Shukri upload sendiri di telefon; tiada Claude terlibat).
Mesej dihantar oleh bot (bukan Shukri), jadi relay.py tidak menyiarkannya sendiri. Had: video <= 20 MB, caption <= 1024 aksara.
"""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import os, sys, json, subprocess, time
import requests
import relay
from tag import kapsyen_fb


def _ffmpeg():
    import shutil
    p = shutil.which("ffmpeg")
    if p:
        return p
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _probe(video):
    """Lebar, tinggi, tempoh. ffprobe tiada di runner GitHub, jadi jatuh balik ke ffmpeg (imageio-ffmpeg) supaya Telegram tidak tunjuk 0:00 dan skrin kosong."""
    try:
        o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                            "-of", "json", video], capture_output=True, text=True, check=True).stdout
        j = json.loads(o)
        s = j["streams"][0]
        return {"width": s["width"], "height": s["height"], "duration": int(float(j["format"]["duration"]))}
    except Exception:
        pass
    try:
        import re
        err = subprocess.run([_ffmpeg(), "-hide_banner", "-i", video], capture_output=True, text=True).stderr
        d = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
        wh = re.search(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})", err)
        out = {}
        if d:
            out["duration"] = int(int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)))
        if wh:
            w, h = int(wh.group(1)), int(wh.group(2))
            rot = re.search(r"rotate\s*:\s*(90|270)", err)
            out["width"], out["height"] = (h, w) if rot else (w, h)
        return out
    except Exception as e:
        print("Probe gagal:", e)
        return {}


def _thumb(video):
    """Thumbnail galeri Telegram = bingkai tajuk paling depan (bingkai pertama video, kad tajuk 0.1 saat). Jika bingkai itu gelap/kosong, cuba bingkai awal seterusnya yang paling terang."""
    best, best_l = None, -1.0
    for i, t in enumerate(("0", "0.04", "0.08", "0.3", "0.6", "1.0")):
        out = f"{video}.thumb{i}.jpg"
        try:
            subprocess.run([_ffmpeg(), "-y", "-v", "error", "-ss", t, "-i", video, "-frames:v", "1", "-vf", "scale=320:-2", "-q:v", "3", out], check=True, capture_output=True)
        except Exception:
            continue
        if not os.path.exists(out):
            continue
        try:
            from PIL import Image, ImageStat
            lum = ImageStat.Stat(Image.open(out).convert("L")).mean[0]
        except Exception:
            return out  # tiada PIL: terima bingkai pertama
        if lum > best_l:
            best, best_l = out, lum
        if lum >= 35:  # cukup terang: guna bingkai ini (yang paling depan)
            return out
    return best


def _enqueue(vid, caption, mid, tt=True, chat=None, jenis=None):
    """Masukkan ke giliran siaran (due = sekarang) dalam data/state.json, push dengan cuba semula jika bertembung dengan bot."""
    here = os.path.dirname(os.path.abspath(__file__))
    git = lambda *a: subprocess.run(["git", *a], cwd=here, capture_output=True, text=True)
    for _ in range(6):
        git("fetch", "-q", "origin", "main")
        git("reset", "-q", "--hard", "origin/main")
        p = os.path.join(here, "data", "state.json")
        st = json.load(open(p))
        rs = st.setdefault("relay", {"offset": 0})
        rs.setdefault("pending", {})[f"a{mid}"] = {"vid": vid, "text": caption, "due": relay._now().isoformat(), "tries": 0, "mid": mid, "tt": tt, "chat": chat, "auto": True, **({"jenis": jenis} if jenis else {})}
        json.dump(st, open(p, "w"), ensure_ascii=False, indent=2)
        git("add", "data/state.json")
        git("-c", "user.name=channel-bot", "-c", "user.email=bot@users.noreply.github.com", "commit", "-q", "-m", "auto-push video")
        if git("push", "-q", "origin", "HEAD:main").returncode == 0:
            return True
        time.sleep(5)
    return False


def _register(chat, mid, status="BelumPost", jenis=None, tema=False, ulang=True, skrip=None):
    """Daftar video baru dalam rekod laporan pusat (data/state.json), push dengan cuba semula."""
    here = os.path.dirname(os.path.abspath(__file__))
    git = lambda *a: subprocess.run(["git", *a], cwd=here, capture_output=True, text=True)
    for _ in range(6):
        git("fetch", "-q", "origin", "main")
        git("reset", "-q", "--hard", "origin/main")
        p = os.path.join(here, "data", "state.json")
        st = json.load(open(p))
        rs = st.setdefault("relay", {"offset": 0})
        rs.setdefault("vids", {})[str(mid)] = {"chat": chat, "mid": mid, "status": status, **({"jenis": jenis} if jenis else {}), **({"tema": True, "music": "ada"} if tema else {}), **({} if ulang else {"norecycle": True}), **({"skrip": skrip} if skrip else {})}
        json.dump(st, open(p, "w"), ensure_ascii=False, indent=2)
        git("add", "data/state.json")
        git("-c", "user.name=channel-bot", "-c", "user.email=bot@users.noreply.github.com", "commit", "-q", "-m", "daftar video kelulusan")
        if git("push", "-q", "origin", "HEAD:main").returncode == 0:
            return True
        time.sleep(5)
    return False


def _video_chat(default):
    """Chat khas video (didaftar dengan /video dalam kumpulan) daripada state.json di origin/main; jika tiada, guna lalai (DM)."""
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=here, capture_output=True)
        o = subprocess.run(["git", "show", "origin/main:data/state.json"], cwd=here, capture_output=True, text=True, check=True).stdout
        return str(json.loads(o).get("relay", {}).get("video_chat") or default)
    except Exception:
        return default


def _relay_state():
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        o = subprocess.run(["git", "show", "origin/main:data/state.json"], cwd=here, capture_output=True, text=True, check=True).stdout
        return json.loads(o).get("relay", {})
    except Exception:
        return None


def main():
    argv = sys.argv[1:]
    tt = True
    if "--tiktok" in argv:
        i = argv.index("--tiktok")
        if argv[i + 1] != "none":
            sys.exit("--tiktok hanya menerima: none")
        tt = False
        del argv[i:i + 2]
    jenis = "overlay" if "--overlay" in argv else None
    if "--jenis" in argv:  # jenis ditentukan Claude daripada frame; disimpan pada rekod supaya bot tak perlu tanya
        i = argv.index("--jenis")
        jenis = argv[i + 1].strip().lower()
        del argv[i:i + 2]
    skrip = None
    if "--skrip" in argv:  # tajuk skrip tema yang dirakam (untuk giliran siaran)
        i = argv.index("--skrip")
        skrip = argv[i + 1].strip()
        del argv[i:i + 2]
    msg = None
    if "--msg" in argv:  # pratonton yang sudah ada dalam kumpulan: tukar mesej itu, jangan hantar video kedua
        i = argv.index("--msg")
        msg = argv[i + 1].split(",")
        del argv[i:i + 2]
    args = [a for a in argv if a not in ("--auto", "--overlay", "--tema", "--no-ulang")]
    auto = "--auto" in argv
    if len(args) < 2:
        sys.exit(__doc__)
    video, caption = args[0], args[1]
    token, chat = os.environ["TELEGRAM_BOT_TOKEN"], _video_chat(os.environ["TELEGRAM_CHAT_ID"])
    size = os.path.getsize(video)
    if size > relay.MAX_VIDEO:
        sys.exit(f"Video {size / 1048576:.1f} MB melebihi 20 MB; kecilkan dahulu.")
    if len(caption) > 1024:
        sys.exit("Caption melebihi 1024 aksara.")
    markup = {"inline_keyboard": [[{"text": "⚡ Auto-push: 5 platform", "callback_data": "noop"}]] + (relay._plat_rows({}, True) if tt else [])} if auto else relay.approval_keyboard(rs=_relay_state())
    sid = None if auto else relay.send_status(f"https://api.telegram.org/bot{token}", chat)
    if auto and msg:
        pchat, mid, fid, fsize = msg[0], int(msg[1]), msg[2], int(msg[3])
        r = requests.post(f"https://api.telegram.org/bot{token}/editMessageCaption",
                          data={"chat_id": pchat, "message_id": mid, "caption": kapsyen_fb(caption), "reply_markup": json.dumps(markup)}, timeout=(10, 60))
        if r.ok:
            ok = _enqueue({"file_id": fid, "file_size": fsize}, caption, mid, tt, pchat, jenis)
            print("Giliran siaran (mesej pratonton diguna semula):", "OK" if ok else "GAGAL push state")
            if not ok:
                sys.exit(1)
            return
        print("mesej pratonton tak dapat diubah, hantar video baharu:", r.status_code)
    th = _thumb(video)
    for cubaan in range(3):
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendVideo",
                              data={"chat_id": chat, "caption": kapsyen_fb(caption), **({"reply_to_message_id": sid} if sid else {}), "supports_streaming": "true",
                                    "reply_markup": json.dumps(markup), **_probe(video)},
                              files={"video": open(video, "rb"), **({"thumbnail": open(th, "rb")} if th else {})}, timeout=(60, 600))
            break
        except requests.ConnectionError as e:
            # cuba semula HANYA jika muat naik tidak sampai (selamat, tiada video berganda)
            if cubaan == 2 or not (isinstance(e, requests.ConnectTimeout) or "write operation timed out" in str(e)):
                raise
            print("muat naik tersekat, cuba semula", cubaan + 2)
            time.sleep(15)
    print(r.status_code, r.text[:200])
    r.raise_for_status()
    if not auto:
        _register(chat, r.json()["result"]["message_id"], jenis=jenis, tema="--tema" in argv, ulang="--no-ulang" not in argv, skrip=skrip)
    if auto:
        m = r.json()["result"]
        ok = _enqueue({"file_id": m["video"]["file_id"], "file_size": m["video"]["file_size"]}, caption, m["message_id"], tt, chat, jenis)
        print("Giliran siaran:", "OK" if ok else "GAGAL push state")


if __name__ == "__main__":
    main()
