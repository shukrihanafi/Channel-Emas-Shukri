"""Klip/gambar emas dari broll-library (folder Drive yang sama dengan sync_gdrive.py) untuk video overlay. Gagal = guna album sahaja."""
import os, re, random
import cv2
import overlay_render as R

FOLDER = "https://drive.google.com/drive/folders/1vtoBFhizVA8tvO023Pvgtrk-LTdYVqoA"
NAMA = re.compile(r"^emas-goldbar-dinar-(img|vid)-\d+\.(jpe?g|png|mp4|mov)$", re.I)
# Hanya fail yang sudah disemak satu per satu (22 Dis 2026): tiada tulisan/poster/logo tambahan, tiada animasi AI.
# Fail baharu dalam library TIDAK dipakai sehingga disemak dan dimasukkan di sini.
LULUS = {f"img-{n:02d}" for n in (1, 2, 5, 6, 9, 10, 11, 13, 14, 16, 17)} | {f"vid-{n:02d}" for n in (*range(4, 17), 22, 23)}


def senarai():
    try:
        import gdown
        out = []
        for f in gdown.download_folder(url=FOLDER, skip_download=True, quiet=True) or []:
            n = os.path.basename(f.path.replace("\\", "/"))
            if NAMA.match(n) and n.rsplit(".", 1)[0][len("emas-goldbar-dinar-"):] in LULUS: out.append((n, f.id))
        return out
    except Exception as e:
        print("library tak dapat dibaca:", str(e)[:150]); return []


def ambil(items, seed, excl, want, out, norm):
    """Sediakan satu visual library (9:16) ke `out`. Pulang (aid, tempoh) atau None."""
    items = [x for x in items if "lib:" + x[0] not in excl]
    random.Random(seed).shuffle(items)
    det = None
    for name, fid in items[:8]:
        p = os.path.join("w", "lib_" + name)
        try:
            import gdown
            gdown.download(id=fid, output=p, quiet=True)
            photo = not name.lower().endswith((".mp4", ".mov"))
            if photo:
                im = cv2.imread(p); h, w = im.shape[:2]; dd = want - 0.5
            else:
                c = cv2.VideoCapture(p); fps = c.get(5) or 30; dur = c.get(7) / fps; ok, fr = c.read(); c.release()
                h, w = fr.shape[:2]; dd = min(want, dur)
            if w > h * 1.05 or dd < 2.5: continue  # melintang atau terlalu pendek
            norm(p, 0, dd, out, 0.5, photo)
            det = det or R.face_detector()
            if R.face_spans(out, 0, dd - 0.1, det, 0.5):  # library mesti tanpa muka (tiada keluarga/orang lain)
                print("library ditolak (ada muka):", name); continue
            return "lib:" + name, dd
        except Exception as e:
            print("library gagal:", name, str(e)[:100])
        finally:
            if os.path.exists(p): os.remove(p)
    return None
