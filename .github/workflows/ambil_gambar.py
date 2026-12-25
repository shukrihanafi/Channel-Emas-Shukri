# Ambil semula item PG Jewel daripada siaran lama di channel sendiri
import re, html, io, json, os, requests
from PIL import Image
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (compatible; PGChannelBot/1.0)"
os.makedirs("pgj_img", exist_ok=True)
found, before = {}, None
for page in range(150):
    t = S.get("https://t.me/s/kenaliemas" + (f"?before={before}" if before else ""), timeout=30).text
    ids = [int(x) for x in re.findall(r'data-post="kenaliemas/(\d+)"', t)]
    if not ids:
        break
    for blk in reversed(t.split('tgme_widget_message_wrap')[1:]):
        pid = re.search(r"pgjewel\.my/product/product/(\d+)", blk)
        img = re.search(r"tgme_widget_message_photo_wrap[^>]*background-image:url\('([^']+)'\)", blk)
        if not (pid and img) or pid.group(1) in found:
            continue
        txt = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", blk)))
        nm = re.search(r"Produk\s*:\s*(.+)", txt)
        if not nm:
            continue
        w = re.search(r"Berat:\s*(.+)", txt); h = re.search(r"Harga:\s*(RM[^\n]+)", txt); d = re.search(r'datetime="(\d{4}-\d\d-\d\d)', blk)
        try:
            im = Image.open(io.BytesIO(S.get(img.group(1), timeout=30).content)).convert("RGB")
        except Exception:
            continue
        im.save(f"pgj_img/{pid.group(1)}.jpg", quality=90)
        found[pid.group(1)] = {"name": nm.group(1).strip(), "weight": w.group(1).strip() if w else None,
                               "price": h.group(1).strip() if h else None, "date": d.group(1) if d else None, "size": im.size}
    if before == min(ids) or min(ids) <= 1:
        break
    before = min(ids)
json.dump(found, open("pgj_img/index.json", "w"), indent=1)
print("jumpa", len(found))
