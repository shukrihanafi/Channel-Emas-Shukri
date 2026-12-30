"""Ambil 6 frame setiap video dalam jadual yang belum ada jenis, untuk dinilai. Hasil: frames/<mid>.jpg dan frames/index.json.
Hanya baca video daripada Telegram (had 20 MB); tiada perubahan pada data siaran."""
import json, os, re, subprocess, time
import requests

T = os.environ["TELEGRAM_BOT_TOKEN"]
st = json.load(open("data/state.json"))["relay"]
log = json.load(open("data/jenis_log.json"))
key = lambda c: re.sub(r"\W+", "", (c or "").lower())[:28]
ada = {key(r["caption"]) for r in log}
os.makedirs("frames", exist_ok=True)
idx = {}
for mid, v in st["vids"].items():
    if v.get("status") != "Schedule" or not v.get("fid"):
        continue
    if key(v.get("capf") or v.get("cap")) in ada:
        continue
    if (v.get("fsize") or 0) > 20_900_000:
        idx[mid] = {"title": v.get("title"), "capf": (v.get("capf") or "")[:60], "ralat": "terlalu besar"}
        continue
    try:
        for _ in range(4):  # Telegram kadang putus sambungan
            try:
                r = requests.get(f"https://api.telegram.org/bot{T}/getFile", params={"file_id": v["fid"]}, timeout=60).json()
                path = r["result"]["file_path"]
                data = requests.get(f"https://api.telegram.org/file/bot{T}/{path}", timeout=180).content
                break
            except Exception as e:
                err = e
                time.sleep(3)
        else:
            raise err
        open("v.mp4", "wb").write(data)
        dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "v.mp4"]).decode().strip() or 10)
        fps = 6 / max(dur, 1)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "v.mp4", "-vf", f"fps={fps:.4f},scale=150:267,tile=6x1", "-frames:v", "1", "-q:v", "4", f"frames/{mid}.jpg"], check=True)
        idx[mid] = {"title": v.get("title"), "capf": (v.get("capf") or "")[:60], "dur": round(dur, 1)}
        print(mid, "ok", round(dur))
    except Exception as e:
        idx[mid] = {"title": v.get("title"), "capf": (v.get("capf") or "")[:60], "ralat": str(e)[:80]}
        print(mid, "ralat", str(e)[:80])
json.dump(idx, open("frames/index.json", "w"), ensure_ascii=False, indent=1)
print(len(idx), "video")
