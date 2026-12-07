"""Sementara: semak setiap video dalam MEDIA APPROVAL sama ada bingkai pertama ialah thumbnail Shukri (papan merah)."""
import os, json, subprocess
import imageio_ffmpeg
from PIL import Image, ImageDraw
import relay
os.makedirs("debug", exist_ok=True)
tok = os.getenv("TELEGRAM_BOT_TOKEN"); base = f"https://api.telegram.org/bot{tok}"; owner = str(os.getenv("TELEGRAM_CHAT_ID", ""))
rs = json.load(open("data/state.json"))["relay"]
FF = imageio_ffmpeg.get_ffmpeg_exe()
res, tiles = {}, []
for mid, rec in sorted(rs["vids"].items(), key=lambda x: int(x[0])):
    if rec.get("type", "Video") != "Video" or not rec.get("chat"):
        continue
    try:
        med = relay._msg_media(rs, base, owner, rec)
        if not med:
            res[mid] = {"err": "tiada media"}; continue
        path = relay._fetch_file(base, tok, med[0])
        jpg = path + ".f0.jpg"
        subprocess.run([FF, "-y", "-loglevel", "error", "-ss", "0", "-i", path, "-frames:v", "1", "-vf", "scale=216:-1", "-q:v", "4", jpg], check=True)
        im = Image.open(jpg).convert("RGB")
        px = list(im.resize((24, 40)).getdata())
        r = sum(p[0] for p in px) / len(px); g = sum(p[1] for p in px) / len(px); b = sum(p[2] for p in px) / len(px)
        red = r > 70 and r > 1.7 * g and r > 1.7 * b
        res[mid] = {"title": rec.get("title"), "rgb": [round(r), round(g), round(b)], "papan_merah": red, "size": med[2]}
        d = ImageDraw.Draw(im); d.rectangle([0, 0, 70, 16], fill=(0, 0, 0)); d.text((3, 2), f"{mid} {'OK' if red else '??'}", fill=(255, 255, 0))
        tiles.append(im)
    except Exception as e:
        res[mid] = {"err": str(e)[:120]}
json.dump(res, open("debug/thumb.json", "w"), ensure_ascii=False, indent=1)
if tiles:
    cols = 9; w, h = tiles[0].size; rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * h))
    for i, t in enumerate(tiles):
        sheet.paste(t.resize((w, h)), ((i % cols) * w, (i // cols) * h))
    sheet.save("debug/thumb_sheet.jpg", quality=70)
print(len(res))
