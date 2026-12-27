"""Laporan stok selepas analisis album: ringkasan + gambar bernombor untuk Shukri semak (BOT SHUKRI).
Log GitHub terbuka: hanya kiraan dicetak; tiada nama fail, pautan atau gambar."""
import json, os, time, requests, cv2, numpy as np
import overlay_auto as OA, overlay_lib as LB, kumpulan, stok_semak as SS

LEBAR, TINGGI, LAJUR, BARIS, MAKS_HELAI = 270, 360, 4, 4, 10
MULA = 1797955200000  # 23 Dis 2026: item dimasukkan ke album sebelum ini sudah disemak Shukri


def tg(method, data, files=None):
    r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}",
                      data={"chat_id": kumpulan.chat(), **data}, files=files, timeout=120)
    print(method, r.status_code)
    return r.status_code == 200


def calon():
    """Item album yang layak dipakai dalam video (peraturan sama seperti compose)."""
    out = []
    buang = set(json.load(open("data/exclude.json"))) if os.path.exists("data/exclude.json") else set()
    for x in json.load(open("out/pool.json")):
        if x["aid"] in buang:
            continue
        if x["kind"] == "p":
            if x["ok"] and (x["shu"] or x["nf"] == 0):
                out.append(x)
        else:
            segs = [s for s in x["segs"] if s["b"] - s["a"] >= 3.5 and (x["nfaces"] == 0 or s["shu"] >= 0.6)]
            if segs:
                out.append(dict(x, segs=segs))
    return out


def bingkai(x):
    """Gambar: satu bingkai. Video: sehingga 3 bingkai daripada bahagian yang akan dipakai."""
    if x["kind"] == "p":
        r = requests.get(x["url"] + "=w540", headers=OA.H, timeout=60)
        return [cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)]
    os.makedirs("w", exist_ok=True)
    OA.download(x, "w/s.mp4")
    masa = [s["a"] + (s["b"] - s["a"]) * f for s in x.get("segs", []) for f in (0.15, 0.5, 0.85)]
    masa = [masa[i] for i in sorted({0, len(masa) // 2, len(masa) - 1})] if masa else []
    cap = cv2.VideoCapture("w/s.mp4")
    if x.get("tapis"):  # video ditapis: tunjuk 4 saat pertama sahaja (itu yang dipakai jika 'guna')
        masa = [0.3, 2.0, 3.8]
    out = []
    for t in masa:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        if ok:
            out.append(fr)
    cap.release()
    os.remove("w/s.mp4")
    return out


def petak(img, label):
    s = min(LEBAR / img.shape[1], TINGGI / img.shape[0])
    t = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    can = np.full((TINGGI, LEBAR, 3), 24, np.uint8)
    y, x = (TINGGI - t.shape[0]) // 2, (LEBAR - t.shape[1]) // 2
    can[y:y + t.shape[0], x:x + t.shape[1]] = t
    (w, _), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 1.1, 3)
    cv2.rectangle(can, (0, 0), (w + 14, 44), (0, 0, 0), -1)
    cv2.putText(can, label, (7, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 255, 255), 3, cv2.LINE_AA)
    cv2.rectangle(can, (0, 0), (LEBAR - 1, TINGGI - 1), (0, 200, 255), 2)
    return can


def helaian(belum, nombor):
    """Bina helaian bernombor. Pulang [(jpg, [(nombor, aid, ditapis)])]; item tidak dipotong antara dua helaian."""
    muat, hasil, tiles, ahli = LAJUR * BARIS, [], [], []

    def tutup():
        while len(tiles) % LAJUR:
            tiles.append(np.full((TINGGI, LEBAR, 3), 24, np.uint8))
        img = np.vstack([np.hstack(tiles[i:i + LAJUR]) for i in range(0, len(tiles), LAJUR)])
        hasil.append((cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes(), list(ahli)))
        tiles.clear()
        ahli.clear()

    for x in belum:
        try:
            try:
                fr = [f for f in bingkai(x) if f is not None]
                if not fr:
                    raise ValueError
            except Exception:
                if x["kind"] != "v":
                    raise
                x = dict(x, gagal=True)  # video tak dapat dibuka: tunjuk gambar kecil sahaja
                fr = [f for f in bingkai(dict(x, kind="p")) if f is not None]
            if not fr:
                raise ValueError
        except Exception as e:
            print("bingkai gagal", type(e).__name__)
            continue
        if len(tiles) + len(fr) > muat:
            tutup()
            if len(hasil) >= MAKS_HELAI:
                return hasil
        no = x.get("no") or nombor
        label = str(no) + (" video" if x["kind"] == "v" else "") + (" X" if x.get("tapis") else "")
        tiles += [petak(f, label) for f in fr]
        ahli.append((str(no), x["aid"], {k: 1 for k in ("tapis", "gagal") if x.get(k)}))
        nombor += not x.get("no")
    if tiles:
        tutup()
    return hasil


def main():
    lama = set(json.load(open("/tmp/lama.json")))
    raw = json.load(open("out/poolraw.json")) if os.path.exists("out/poolraw.json") else {}
    baru = [k for k in raw if k not in lama]
    try:
        sebelum = json.load(open("/tmp/stok.json"))["broll"]
    except Exception:
        sebelum = None
    broll = len(LB.fail_baru())
    if not broll and sebelum:  # folder tak dapat dibaca kali ini: kekalkan kiraan lama
        broll = sebelum
    json.dump({"broll": broll}, open("out/stok.json", "w"))

    rekod = json.load(open(SS.F)) if os.path.exists(SS.F) else {"item": {}}
    # entri lama tanpa "v2" (dihantar sebelum arahan 'guna' wujud) dipapar semula sekali dengan nombor yang sama
    nombor_lama = {x["aid"]: n for n, x in rekod["item"].items() if not x.get("v2")}
    dipapar = {x["aid"] for x in rekod["item"].values() if x.get("v2")}
    dianalisis = {k for k, r in raw.items() if r["kind"] == "p" or r.get("dur", 0) >= 3.5}
    layak = calon()
    ikut = {x["aid"]: x for x in layak}
    belum = []  # hanya yang dimasukkan ke album selepas semakan terakhir Shukri; yang lama sudah disahkan
    for i in sorted(OA.album_items(), key=lambda i: -i["add"]):
        if i["add"] < MULA or i["id"] in dipapar:
            continue
        x = ikut.get(i["id"]) or {"aid": i["id"], "url": i["url"], "kind": "v" if i["video"] else "p", "tapis": True,
                                  **({} if i["id"] in dianalisis else {"gagal": True})}
        belum.append(dict(x, no=int(nombor_lama[i["id"]])) if i["id"] in nombor_lama else x)
    belum.sort(key=lambda x: bool(x.get("tapis")))  # yang boleh guna dahulu

    manual = os.getenv("SEMAKAN_AUTO") != "1"
    if not (belum or manual or (sebelum is not None and broll != sebelum)):
        return
    lembar = helaian(belum, max([int(n) for n in rekod["item"]] + [100]) + 1)
    papar = [a for _, ahli in lembar for a in ahli]
    n_tapis = sum("tapis" in a[2] for a in papar)
    baris = ["📸 STOK VIDEO OVERLAY",
             f"Baharu dari album: {len(papar)} (boleh guna {len(papar) - n_tapis}, ditapis {n_tapis})"]
    if len(belum) > len(papar):
        baris.append(f"Tak dapat dipapar kali ini: {len(belum) - len(papar)}")
    baris.append(f"Folder B-roll (fail tambahan): {broll}")
    if papar:
        baris.append("\nTanpa X = lulus tapisan. Tak perlu balas jika OK (dipakai selepas 24 jam). Nak buang: buang 101 105"
                     "\nX = ditapis, tak dipakai. Nak masukkan semula: guna 103 107"
                     "\nVideo X: hanya 4 saat pertama (bingkai yang ditunjukkan) akan dipakai.")
    else:
        baris.append("Tiada gambar baharu untuk disemak.")
    tg("sendMessage", {"text": "\n".join(baris)})
    for i, (jpg, ahli) in enumerate(lembar, 1):
        cap = f"Semakan {i}/{len(lembar)} · nombor {ahli[0][0]}–{ahli[-1][0]}"
        if tg("sendPhoto", {"caption": cap}, {"photo": ("stok.jpg", jpg, "image/jpeg")}):
            for n, aid, tanda in ahli:
                rekod["item"][n] = {"aid": aid, "t": int(time.time()), "v2": 1, **tanda}
        time.sleep(3)
    json.dump(rekod, open(SS.F, "w"), separators=(",", ":"))
    print("dipapar", len(papar), "ditapis", n_tapis, "belum", len(belum))


try:
    main()
except Exception as e:  # jangan cetak butiran: ralat boleh mengandungi pautan gambar
    import traceback
    print("laporan stok gagal:", type(e).__name__, "baris", traceback.extract_tb(e.__traceback__)[-1].lineno)
    raise SystemExit(1)
