# Ambil semula gambar produk daripada kad item yang pernah disiarkan di channel sendiri
import re, html, io, json, os, requests
from PIL import Image
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (compatible; PGChannelBot/1.0)"
os.makedirs("pg_img", exist_ok=True)
found, before = {}, None
for page in range(120):
    t = S.get("https://t.me/s/kenaliemas" + (f"?before={before}" if before else ""), timeout=30).text
    ids = [int(x) for x in re.findall(r'data-post="kenaliemas/(\d+)"', t)]
    if not ids:
        break
    for blk in t.split('tgme_widget_message_wrap')[1:]:
        pid = re.search(r"product_id=(\d+)", blk)
        img = re.search(r"tgme_widget_message_photo_wrap[^>]*background-image:url\('([^']+)'\)", blk)
        if not (pid and img):
            continue
        txt = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", blk)))
        nm = re.search(r"Produk\s*:\s*(.+)", txt)
        if not nm or pid.group(1) in found:
            continue
        kind = "dinar" if "DINAR EMAS" in txt else "silver" if "PERAK" in txt else "bar"
        if kind == "silver":
            continue
        w = re.search(r"Berat:\s*(\S+)", txt)
        im = Image.open(io.BytesIO(S.get(img.group(1), timeout=30).content)).convert("RGB")
        if abs(im.width - im.height) > 4:
            continue
        im = im.resize((1080, 1080)).crop((110, 134, 970, 696))
        im.save(f"pg_img/{pid.group(1)}.jpg", quality=92)
        found[pid.group(1)] = {"name": nm.group(1).strip(), "kind": kind, "weight": w.group(1) if w else None}
    if before == min(ids) or min(ids) <= 1:
        break
    before = min(ids)
json.dump(found, open("pg_img/index.json", "w"), indent=1)
print("jumpa", len(found))
