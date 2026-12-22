"""Klip/gambar emas dari broll-library (folder Drive yang sama dengan sync_gdrive.py) untuk video overlay. Gagal = guna album sahaja."""
import os, re, random
import cv2
import overlay_render as R

FOLDER = "https://drive.google.com/drive/folders/1vtoBFhizVA8tvO023Pvgtrk-LTdYVqoA"
NAMA = re.compile(r"^emas-goldbar-dinar-(img|vid)-\d+\.(jpe?g|png|mp4|mov)$", re.I)
# Hanya fail yang sudah disemak satu per satu (22 Dis 2026): tiada tulisan/poster/logo tambahan, tiada animasi AI.
# Fail baharu dalam library TIDAK dipakai sehingga disemak dan dimasukkan di sini.
LULUS = {f"img-{n:02d}" for n in (1, 2, 5, 6, 9, 10, 11, 13, 14, 16, 17, 18, 21)} | {f"vid-{n:02d}" for n in (*range(4, 17), 22, 23, 25, 26)}


# Klip stok Mixkit (emas/duit/syiling). Disemak 22 Dis 2026: tiada muka/tulisan, dan halaman setiap klip menyatakan
# "Stock Video Free License" (boleh untuk niaga). Jangan tambah klip tanpa semak lesen: sebahagian "Restricted" (peribadi sahaja).
MIXKIT = (2861, 2862, 5023, 18261, 18263, 18296, 18297, 18302, 18304, 241, 1781, 4915, 18248, 18264, 18299, 18307)


# Klip Pixabay (Pixabay Content License: boleh guna untuk niaga, tak perlu kredit). Sudah disemak: tiada muka, sopan, tiada babi.
PIXABAY = {p.split("/")[-1].split("-")[0]: p for p in (
    "2023/07/23/172891-848187884", "2023/10/11/184536-873554738", "2023/07/31/174007-850361313", "2020/12/14/59137-491926084",
    "2020/12/14/59138-491926088", "2023/07/23/172889-848187877", "2022/11/09/138315-769163810", "2025/05/06/277099",
    "2023/05/24/164394-830743978", "2021/03/29/69279-533801217", "2023/06/17/167631-837244724", "2023/07/08/170582-843531156")}


def peribadi():
    """Fail tambahan yang sudah disemak, dibaca dari ruang rahsia BROLL_PERIBADI (satu fail satu baris: nama id [lebar]).
    Nama dan ID fail TIDAK ditulis dalam kod. Fail ini boleh ada muka pemilik; gambar bertulisan besar tetap ditolak."""
    out = {}
    for line in os.environ.get("BROLL_PERIBADI", "").splitlines():
        x = line.split()
        if len(x) >= 2: out[x[0]] = (x[1], "lebar" in x[2:])
    return out


# Fail yang SUDAH ada dalam broll-library pada 22 Dis 2026 (nombor terakhir setiap jenis). Yang lulus sudah disenaraikan di atas/dalam rahsia;
# yang lain sengaja ditolak. Apa-apa fail selepas nombor ini ialah fail BAHARU: Shukri tapis sendiri sebelum masukkan, jadi terus dipakai.
LAMA = {"emas-goldbar-dinar-img": 22, "emas-goldbar-dinar-vid": 26, "emas-gap-img": 2, "emas-gap-vid": 2, "general-video-vid": 8,
        "orang-other-img": 8, "orang-shukri-img": 18, "orang-shukri-pose": 25, "orang-shukri-vid": 1,
        "emas-10g-shukri-anis-depan": 1, "emas-10g-shukri-anis-belakang": 1}


def fail_baru():
    """Fail baharu dalam seluruh broll-library. Pautan folder datang dari ruang rahsia BROLL_FOLDER.
    Nama sebenar dan ID TIDAK dicetak atau disimpan (log dan rekod GitHub terbuka): guna nama samaran."""
    url = os.environ.get("BROLL_FOLDER", "").strip()
    if not url: return {}
    import io, contextlib, hashlib, gdown
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            files = gdown.download_folder(url=url, skip_download=True, quiet=True) or []
    except Exception:
        files = []
    if not files: print("library baharu tak dapat dibaca")
    out = {}
    for f in files:
        n = os.path.basename(f.path.replace("\\", "/")).lower()
        stem, ext = os.path.splitext(n)
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov") or stem.startswith("logo"): continue
        m = re.match(r"^(.*)-(\d+)b?$", stem)
        if m and int(m[2]) <= LAMA.get(m[1], 0): continue
        out["baru-" + hashlib.sha256(f.id.encode()).hexdigest()[:10] + ext] = f.id
    return out


def _peribadi(fid, p):
    import io, contextlib, gdown
    try:  # log GitHub terbuka: jangan biar ID atau pautan fail tercetak
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            ok = gdown.download(id=fid, output=p, quiet=True)
    except Exception:
        ok = None
    if not ok or not os.path.exists(p): raise RuntimeError("tak dapat dimuat turun")


def _pixabay(nama, p):
    import requests
    i = nama.split("-")[1].split(".")[0]
    r = requests.get(f"https://cdn.pixabay.com/video/{PIXABAY[i]}_large.mp4", headers={"User-Agent": "Mozilla/5.0", "Referer": "https://pixabay.com/"}, timeout=120)
    r.raise_for_status()
    open(p, "wb").write(r.content)


def _mixkit(nama, p):
    import requests
    i = nama.split("-")[1].split(".")[0]
    for q in (1080, 2160, 720):
        r = requests.get(f"https://assets.mixkit.co/videos/{i}/{i}-{q}.mp4", headers={"User-Agent": "Mozilla/5.0"}, timeout=90)
        if r.status_code == 200:
            open(p, "wb").write(r.content); return
    raise RuntimeError("klip stok tak dapat dimuat turun")


def senarai():
    stok = [(f"mixkit-{i}.mp4", None) for i in MIXKIT] + [(f"pixabay-{i}.mp4", None) for i in PIXABAY]
    stok += [(n, v[0]) for n, v in peribadi().items()] + list(fail_baru().items())
    try:
        import gdown
        out = []
        for f in gdown.download_folder(url=FOLDER, skip_download=True, quiet=True) or []:
            n = os.path.basename(f.path.replace("\\", "/"))
            if NAMA.match(n) and n.rsplit(".", 1)[0][len("emas-goldbar-dinar-"):] in LULUS: out.append((n, f.id))
        return out + stok
    except Exception as e:
        print("library tak dapat dibaca:", str(e)[:150]); return stok


def aid_lib(name, sulit):
    """Nama samaran untuk rekod/log terbuka: nama fail peribadi tidak didedahkan."""
    if name in sulit:
        import hashlib
        return "lib:p-" + hashlib.sha256(name.encode()).hexdigest()[:10]
    return "lib:" + name


def stok(name): return name.startswith(("mixkit-", "pixabay-"))


def muka_dia(name): return name.startswith("orang-shukri")


def ambil(items, seed, excl, want, out, norm):
    """Sediakan satu visual library (9:16) ke `out`. Pulang (aid, tempoh) atau None."""
    sulit = peribadi()
    items = [x for x in items if aid_lib(x[0], sulit) not in excl and "lib:" + x[0] not in excl]
    random.Random(seed).shuffle(items)
    det = None
    for name, fid in items[:24]:
        p = os.path.join("w", "lib_" + name)
        try:
            if fid is None:
                (_pixabay if name.startswith("pixabay-") else _mixkit)(name, p)
            elif name in sulit or name.startswith("baru-"):
                _peribadi(fid, p)
            else:
                import gdown
                gdown.download(id=fid, output=p, quiet=True)
            photo = not name.lower().endswith((".mp4", ".mov"))
            if photo:
                im = cv2.imread(p); h, w = im.shape[:2]; dd = want - 0.5
            else:
                c = cv2.VideoCapture(p); fps = c.get(5) or 30; dur = c.get(7) / fps; ok, fr = c.read(); c.release()
                h, w = fr.shape[:2]; dd = min(want, dur)
            if (fid is not None and w > h * 1.05 and not sulit.get(name, ("", False))[1]) or dd < 2.5: continue  # klip stok melintang dipotong tengah  # melintang atau terlalu pendek
            norm(p, 0, dd, out, 0.5, photo)
            if name in sulit or name.startswith("baru-"):  # sudah disemak (oleh Claude atau Shukri): muka dibenarkan
                if (photo or name.startswith("baru-")) and R.has_text(out, dd): print("library ditolak (ada tulisan):", name); continue
                if name.startswith("baru-"):  # fail baharu tak diketahui siapa: yang ada muka tak dipakai di babak bukan gambar dia
                    det = det or R.face_detector()
                    if R.face_spans(out, 0, dd - 0.1, det, 0.5): continue
                return aid_lib(name, sulit), dd
            det = det or R.face_detector()
            if R.face_spans(out, 0, dd - 0.1, det, 0.5):  # library mesti tanpa muka (tiada keluarga/orang lain)
                print("library ditolak (ada muka):", name); continue
            return aid_lib(name, sulit), dd
        except Exception as e:
            print("library gagal:", name, str(e)[:100])
        finally:
            if os.path.exists(p): os.remove(p)
    return None
