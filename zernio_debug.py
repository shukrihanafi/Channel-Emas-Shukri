"""Semakan sementara: apa Zernio simpan untuk post TikTok dan bingkai video pada 0 / 0.1 / 0.5 saat."""
import os, json, subprocess, requests, zernio, relay

os.makedirs("debug", exist_ok=True)
st = json.load(open("data/state.json"))["relay"]
out = {}
for mid in ("136", "134"):
    sc = st["zn_sched"].get("a" + mid) or {}
    zid = sc.get("zid")
    entry = {"zid": zid, "at": sc.get("at")}
    if zid:
        r = requests.get(f"{zernio.BASE}/posts/{zid}", headers=zernio._h(), timeout=30)
        entry["http"] = r.status_code
        try:
            entry["post"] = r.json()
        except Exception:
            entry["post"] = r.text[:500]
    out[mid] = entry
r = requests.get(f"{zernio.BASE}/accounts", headers=zernio._h(), timeout=30)
try:
    acc = r.json()
    items = acc if isinstance(acc, list) else (acc.get("accounts") or acc.get("data") or [])
    out["accounts"] = [{k: v for k, v in a.items() if k not in ("accessToken", "refreshToken", "token")} for a in items if (a.get("platform") == "tiktok")]
except Exception as e:
    out["accounts"] = str(e)
json.dump(out, open("debug/zernio.json", "w"), ensure_ascii=False, indent=1, default=str)

tok = os.getenv("TELEGRAM_BOT_TOKEN")
base = f"https://api.telegram.org/bot{tok}"
fid = st["vids"]["136"]["fid"]
path = relay._fetch_file(base, tok, fid)
info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                       "stream=codec_name,width,height,r_frame_rate,start_time,duration:format=start_time,duration",
                       "-of", "json", path], capture_output=True, text=True).stdout
open("debug/probe.json", "w").write(info)
for t in ("0", "0.1", "0.5"):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", t, "-i", path, "-frames:v", "1", "-vf", "scale=360:-1",
                    "-q:v", "5", f"debug/f_{t}.jpg"])
print("klar")
