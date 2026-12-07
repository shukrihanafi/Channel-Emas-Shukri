"""Sementara: bingkai pertama setiap video dalam MEDIA APPROVAL (baca sahaja, tidak simpan state)."""
import os, json, re, subprocess
from PIL import Image, ImageDraw
import imageio_ffmpeg
import relay
os.makedirs("debug", exist_ok=True)
FF = imageio_ffmpeg.get_ffmpeg_exe()
tok = os.getenv("TELEGRAM_BOT_TOKEN"); owner = str(os.getenv("TELEGRAM_CHAT_ID", ""))
base = f"https://api.telegram.org/bot{tok}"
rs = json.load(open("data/state.json"))["relay"]
tiles, info = [], []
for rec in sorted((v for v in rs["vids"].values() if v.get("type", "Video") == "Video"), key=lambda v: int(v["mid"])):
    mid = rec["mid"]
    try:
        media = relay._msg_media(rs, base, owner, rec)
        if not media:
            info.append({"mid": mid, "err": "tiada media"}); continue
        path = relay._fetch_file(base, tok, media[0])
        jpg = f"/tmp/f{mid}.jpg"
        subprocess.run([FF, "-y", "-loglevel", "error", "-ss", "0", "-i", path, "-frames:v", "1", "-vf", "scale=180:-1", jpg], check=True)
        d = subprocess.run([FF, "-i", path], capture_output=True, text=True).stderr
        dur = re.search(r"Duration: (\S+),", d)
        info.append({"mid": mid, "title": rec.get("title"), "dur": dur.group(1) if dur else None, "size": os.path.getsize(path)})
        tiles.append((mid, jpg))
    except Exception as e:
        info.append({"mid": mid, "err": str(e)[:100]})
cols = 7; w, h = 180, 330
rows = (len(tiles) + cols - 1) // cols
sheet = Image.new("RGB", (cols * w, rows * (h + 18)), "white")
dr = ImageDraw.Draw(sheet)
for i, (mid, jpg) in enumerate(tiles):
    im = Image.open(jpg).convert("RGB"); im = im.resize((w, min(h, int(im.height * w / im.width))))
    x, y = (i % cols) * w, (i // cols) * (h + 18)
    sheet.paste(im, (x, y + 18)); dr.text((x + 4, y + 2), str(mid), fill="black")
sheet.save("debug/sheet.jpg", quality=80)
json.dump(info, open("debug/sheet.json", "w"), ensure_ascii=False, indent=1)
print(len(tiles), "video")
