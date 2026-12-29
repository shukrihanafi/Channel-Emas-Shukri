"""Post info 8:09 malam daripada halaman shukriee.com/p (data/info_posts.json), link ikut platform."""
import json
import os
from io import BytesIO

import requests
from PIL import Image

DATA = "data/info_posts.json"
ASAS = "https://shukriee.com/p/i/"
KOD = {"wa": "wa", "tg": "tl", "salin": "fbs", "fb": "fbp", "threads": "tr"}


def caption(p, platform):
    if platform == "ig":  # link dalam caption IG tak boleh diklik
        return f"{p['ayat']}\n\n{p['cta'].replace('link di bawah', 'link di bio').replace('link bawah', 'link di bio')}"
    return f"{p['ayat']}\n\n{p['cta']}\n\nshukriee.com/{p.get('laluan') or p['topik']}/{KOD[platform]}"


def gambar(p, out="out"):
    """Muat turun gambar halaman; letak jalur putih jika terlalu tinggi/lebar untuk Instagram."""
    r = requests.get(ASAS + p["gambar"], timeout=60)
    r.raise_for_status()
    im = Image.open(BytesIO(r.content)).convert("RGB")
    w, h = im.size
    if w / h < 0.8:
        kanvas = (int(h * 0.8 + 0.999), h)
    elif w / h > 1.91:
        kanvas = (w, int(w / 1.91 + 0.999))
    else:
        kanvas = (w, h)
    if kanvas != (w, h):
        k = Image.new("RGB", kanvas, "white")
        k.paste(im, ((kanvas[0] - w) // 2, (kanvas[1] - h) // 2))
        im = k
    os.makedirs(out, exist_ok=True)
    path = f"{out}/info.jpg"
    im.save(path, quality=92)
    return path


def pilih(st, no=None):
    semua = json.load(open(DATA, encoding="utf-8"))
    if no:  # ujian nombor tertentu
        return next(p for p in semua if p["no"] == no)
    posts = [p for p in semua if not p.get("tahan")]  # posting ditahan disimpan tetapi tidak disiar
    return posts[st.get("info_n", 0) % len(posts)]
