"""Pilih video Shukri dari album Google Photos (kongsi, auto-add), tapis muka keluarga, render overlay.
Mod: python overlay_auto.py sample  -> bina rujukan keluarga + satu video contoh ke out/"""
import time, re, json, os, sys, subprocess, random, datetime
import numpy as np, cv2, requests
import overlay_render as R

ALBUM = os.environ.get("ALBUM_URL", "")
if not ALBUM: raise SystemExit("ALBUM_URL tiada (rahsia GitHub)")
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
FAM = os.path.join("data", "family_faces.npy")
MODELS = "w"


MIN_TS = int(os.environ.get("MIN_YEAR", "2025")) and (__import__("datetime").datetime(int(os.environ.get("MIN_YEAR", "2025")), 1, 1, tzinfo=__import__("datetime").timezone.utc).timestamp() * 1000)


def album_items():
    """Semua item album (halaman pertama + halaman seterusnya, 300 setiap halaman)."""
    r = requests.get(ALBUM, headers=H, timeout=60); t = r.text; items = []
    def walk(x):
        if isinstance(x, list):
            if len(x) > 2 and isinstance(x[0], str) and x[0].startswith("AF1Qip") and isinstance(x[1], list) and x[1] and isinstance(x[1][0], str) and x[1][0].startswith("https://lh3"):
                items.append(dict(id=x[0], url=x[1][0], w=x[1][1], h=x[1][2], ts=x[2], add=(x[5] if len(x) > 5 and isinstance(x[5], int) and x[5] > 10**12 else 0), video="76647426" in json.dumps(x[-1])))
            for y in x: walk(y)
        elif isinstance(x, dict):
            for y in x.values(): walk(y)
    tok = None
    for b in re.findall(r"AF_initDataCallback\((\{.*?\})\);</script>", t, re.S):
        m = re.search(r"data:(.*?), sideChannel", b, re.S)
        if not m: continue
        d = json.loads(m.group(1)); walk(d)
        if json.dumps(d).count("AF1Qip") > 500 and isinstance(d[2], str): tok = d[2]
    try:
        import urllib.parse as U
        aid = re.search(r"/share/(AF1Qip[\w-]+)", r.url).group(1); key = U.parse_qs(U.urlparse(r.url).query)["key"][0]
        fsid = re.search(r'"FdrFJe":"(-?\d+)"', t).group(1); bl = re.search(r'"cfb2h":"([^"]+)"', t).group(1); pg = 0
        while tok and pg < 200:
            body = {"f.req": json.dumps([[["snAcKc", json.dumps([aid, tok, None, key]), None, "generic"]]])}
            u = f"https://photos.google.com/_/PhotosUi/data/batchexecute?rpcids=snAcKc&source-path=/share/{aid}&f.sid={fsid}&bl={bl}&hl=en&_reqid=100000&rt=c"
            x = requests.post(u, data=body, headers={**H, "content-type": "application/x-www-form-urlencoded;charset=UTF-8"}, timeout=90); p = None
            for ln in x.text.split("\n"):
                if ln.startswith('[["wrb.fr"'): p = json.loads(json.loads(ln)[0][2]); break
            if not p: break
            walk(p[1] or []); tok = p[2] if len(p) > 2 and isinstance(p[2], str) else None; pg += 1
    except Exception as e: print("halaman seterusnya gagal:", str(e)[:100], flush=True)
    seen = set(); out = []
    for i in items:
        if i["id"] not in seen and i["ts"] >= MIN_TS: seen.add(i["id"]); out.append(i)  # hanya 2025 dan ke atas
    return out


def album_videos():
    return [i for i in album_items() if i["video"]]


def models():
    os.makedirs(MODELS, exist_ok=True)
    for n, u in (("yunet.onnx", "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"),
                 ("sface.onnx", "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx")):
        if not os.path.exists(f"{MODELS}/{n}"): subprocess.run(["curl", "-sL", "-o", f"{MODELS}/{n}", u], check=True)
    return (cv2.FaceDetectorYN.create(f"{MODELS}/yunet.onnx", "", (320, 320), 0.8, 0.3, 5000), cv2.FaceRecognizerSF.create(f"{MODELS}/sface.onnx", ""))


def download(v, p):
    """Muat turun video; semak status, saiz penuh dan boleh dibuka. Cuba semula dengan jeda."""
    last = None
    saiz = ["=m37", "=m22", "=m18"]  # 1080p, 720p, 360p: ada video tiada 1080p atau terlalu besar
    k = i = 0
    while i < 5:
        try:
            with requests.get(v["url"] + saiz[k], headers=H, stream=True, timeout=180) as s:
                if s.status_code != 200: raise IOError(f"status {s.status_code}")
                cl = int(s.headers.get("content-length", 0))
                if cl > 120 << 20: raise RuntimeError("terlalu besar")
                n = 0
                with open(p, "wb") as f:
                    for c in s.iter_content(1 << 20): f.write(c); n += len(c)
            if cl and n != cl: raise IOError(f"tak lengkap {n}/{cl}")
            cap = cv2.VideoCapture(p); okv = cap.isOpened() and cap.get(7) > 0; cap.release()
            if not okv: raise IOError("fail video rosak")
            return
        except Exception as e:
            last = e
            if k < len(saiz) - 1 and (isinstance(e, RuntimeError) or str(e) == "status 404"):
                k += 1
                continue
            if isinstance(e, RuntimeError): raise
            i += 1; time.sleep(3 * i)
    raise last


def analyze(p, det, rec, n=10):
    cap = cv2.VideoCapture(p); fps = cap.get(5) or 30; N = int(cap.get(7)); out = []; early = False
    for k in range(n):
        pos = 0.3 * fps if k == 0 else (1.2 * fps if k == 1 else (2.2 * fps if k == 2 else N * (k - 2.5) / (n - 2)))
        cap.set(1, int(min(N - 1, pos))); ok, fr = cap.read()
        if not ok: continue
        sc = 640 / max(fr.shape[:2]); sm = cv2.resize(fr, None, fx=sc, fy=sc) if sc < 1 else fr
        det.setInputSize((sm.shape[1], sm.shape[0])); _, fs = det.detect(sm)
        for f in (fs if fs is not None else []):
            if f[2] < 40 or f[3] < 40: continue
            x, y, w_, h_ = [int(z) for z in f[:4]]
            crop = cv2.resize(sm[max(0, y):y + h_, max(0, x):x + w_], (96, 96)) if w_ > 0 and h_ > 0 else np.zeros((96, 96, 3), np.uint8)
            out.append((k, rec.feature(rec.alignCrop(sm, f)), f[2] * (1 / sc), crop))
            if k < 3 and f[2] / sc >= 90: early = True
    dur = N / fps; w, h = cap.get(3), cap.get(4); cap.release()
    return out, dict(dur=dur, portrait=h > w, early=early)


def family_match(emb_list, fam, rec, thr=0.42):
    for _, e, _, _ in emb_list:
        for fe in fam:
            if rec.match(e, fe.reshape(1, -1), cv2.FaceRecognizerSF_FR_COSINE) > thr: return True
    return False


def clusters():
    """Langkah A: kluster semua muka dalam album, simpan montaj + cache supaya calon dan keluarga boleh dipilih tanpa muat turun semula."""
    det, rec = models(); vids = album_videos(); print("video album:", len(vids)); os.makedirs("w", exist_ok=True); os.makedirs("out", exist_ok=True)
    data = []
    for i, v in enumerate(vids):
        p = f"w/v{i}.mp4"
        try: download(v, p)
        except Exception as e: print("dl fail", i, e); continue
        fl, info = analyze(p, det, rec); data.append((i, v, fl, info)); os.remove(p)
    cl = []
    for i, v, fl, info in data:
        for _, e, _, c in fl:
            best, bs = None, 0.45
            for k in cl:
                s_ = rec.match(e, k["c"], cv2.FaceRecognizerSF_FR_COSINE)
                if s_ > bs: best, bs = k, s_
            if best is None: cl.append(dict(c=e, m=[(i, e, c)]))
            else: best["m"].append((i, e, c))
    cl.sort(key=lambda k: -len(k["m"]))
    rows = []
    for ci, k in enumerate(cl[:16]):
        ims = [c for _, _, c in k["m"][:: max(1, len(k["m"]) // 12)][:12]]; ims += [np.zeros((96, 96, 3), np.uint8)] * (12 - len(ims))
        row = np.hstack(ims); cv2.putText(row, f"C{ci} f={len(k['m'])} v={len({m[0] for m in k['m']})}", (3, 14), 0, 0.5, (0, 255, 255), 1); rows.append(row)
    cv2.imwrite("out/clusters.jpg", np.vstack(rows))
    np.savez_compressed("out/cache.npz", **{f"c{ci}": np.array([m[1].reshape(-1) for m in k["m"]], np.float32) for ci, k in enumerate(cl)})
    meta = [dict(i=i, id=v["id"], url=v["url"], ts=v["ts"], info={k: (bool(v) if isinstance(v, (bool, np.bool_)) else float(v)) for k, v in info.items()}, emb=[(int(k_), [float(z) for z in e.reshape(-1)], float(w_)) for k_, e, w_, _ in fl]) for i, v, fl, info in data]
    json.dump(meta, open("out/videos.json", "w"))
    print("kluster:", [len(k["m"]) for k in cl[:16]])


def _famlist(famidx):
    cache = np.load("data/cache_clusters.npz"); fam = []
    for ci in famidx:
        x = cache[f"c{ci}"]; fam += [r for r in x[:: max(1, len(x) // 40)]]
    return fam


def _okmeta(fam, rec, need_portrait=False):
    meta = json.load(open("out/videos.json")); ok = []
    for m in meta:
        info = m["info"]; embs = [(k, np.array(e, np.float32).reshape(1, -1), w, None) for k, e, w in m["emb"]]
        if embs and not family_match(embs, fam, rec) and info["dur"] >= 2 and (info["portrait"] or not need_portrait): ok.append(m)
    return ok


def review(famidx):
    """Helaian semakan: satu bingkai setiap calon (tiada muka keluarga) supaya Shukri boleh buang yang tidak kemas / tidak sesuai."""
    det, rec = models(); fam = _famlist(famidx); ok = _okmeta(fam, rec); os.makedirs("w", exist_ok=True); os.makedirs("out", exist_ok=True)
    tiles = []; info = []
    for m in ok:
        p = "w/r.mp4"
        try: download(dict(url=m["url"]), p)
        except Exception as e: print("dl", m["i"], e); continue
        cap = cv2.VideoCapture(p); fps = cap.get(5) or 30; n = int(cap.get(7)); cap.set(1, int(min(n - 1, 1.0 * fps))); okf, fr = cap.read(); cap.release()
        if not okf: continue
        s = min(220 / fr.shape[1], 390 / fr.shape[0]); t = cv2.resize(fr, None, fx=s, fy=s); can = np.zeros((390, 220, 3), np.uint8); can[:t.shape[0], :t.shape[1]] = t
        cv2.rectangle(can, (0, 0), (92, 22), (0, 0, 0), -1); cv2.putText(can, f"#{m['i']} {m['info']['dur']:.0f}s", (3, 16), 0, 0.5, (0, 255, 255), 1)
        tiles.append(can); info.append(dict(i=m["i"], dur=m["info"]["dur"], portrait=m["info"]["portrait"], early=m["info"]["early"], ts=m["ts"]))
    cols = 7
    while len(tiles) % cols: tiles.append(np.zeros((390, 220, 3), np.uint8))
    cv2.imwrite("out/review.jpg", np.vstack([np.hstack(tiles[r * cols:(r + 1) * cols]) for r in range(len(tiles) // cols)]), [cv2.IMWRITE_JPEG_QUALITY, 82])
    json.dump(info, open("out/review.json", "w")); print("semakan:", len(info))


def _fmat(famidx, k=80):
    cache = np.load("data/cache_clusters.npz"); fam = np.vstack([cache[f"c{c}"] for c in famidx]); fam = fam[:: max(1, len(fam) // k)]
    return fam / np.linalg.norm(fam, axis=1, keepdims=True)


def _faces(fr, det, rec, fam, shu):
    h0, w0 = fr.shape[:2]; sc = min(1.0, 640 / max(h0, w0)); sm = cv2.resize(fr, None, fx=sc, fy=sc) if sc < 1 else fr; res = []; lying = False
    det.setInputSize((sm.shape[1], sm.shape[0])); _, fs = det.detect(sm)
    if fs is None or len(fs) == 0:  # muka mungkin terbaring: cuba putar
        for rot in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
            r = cv2.rotate(sm, rot); det.setInputSize((r.shape[1], r.shape[0])); _, f2 = det.detect(r)
            if f2 is not None and any(f[2] / sc >= 60 for f in f2): lying = True
    for f in (fs if fs is not None else []):
        wpx = f[2] / sc
        if wpx < 30: continue
        e = rec.feature(rec.alignCrop(sm, f)).reshape(-1); e = e / np.linalg.norm(e)
        lm = np.array(f[4:14]).reshape(5, 2); roll = float(np.degrees(np.arctan2(lm[1][1] - lm[0][1], lm[1][0] - lm[0][0])))
        res.append(dict(w=float(wpx), roll=roll, fs=float((fam @ e).max()), ss=float((shu @ e).max()), cx=float((f[0] + f[2] / 2) / sm.shape[1])))
        if abs(roll) > 50 and wpx >= 60: lying = True
    return res, lying


def _raw(fr, det, rec, fam, shu):
    """Data mentah satu bingkai (tanpa keputusan): senarai muka (lebar relatif, condong, skor keluarga, skor Shukri, kedudukan), terbaring, gelap, kabur, grafik."""
    faces, lying = _faces(fr, det, rec, fam, shu); g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY); mn = min(fr.shape[:2])
    q = (fr[::8, ::8] // 32).reshape(-1, 3); key = q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2]; top = np.sort(np.bincount(key, minlength=512))[-6:].sum() / len(key)
    return dict(f=[[round(x["w"] / mn, 4), round(x["roll"], 1), round(x["fs"], 3), round(x["ss"], 3), round(x["cx"], 3)] for x in faces], lying=bool(lying),
                dark=bool(float(g.mean()) < 55), blur=bool(float(cv2.Laplacian(g, cv2.CV_64F).var()) < 35), gfx=bool(top > 0.55))


def _rule(r):
    """Keputusan daripada data mentah. Boleh diubah tanpa analisis semula."""
    F = r["f"]; famhit = any(((x[2] > 0.30) or (x[0] < 0.06 and x[2] > 0.26)) and x[2] > x[3] and x[0] >= 0.03 for x in F)
    shuhit = [x for x in F if x[3] > 0.40 and x[0] >= 0.065 and abs(x[1]) < 28 and not (x[2] > x[3])]
    sw = max([x[0] for x in F if x[3] > 0.40] or [0])
    other = any((x[0] >= 0.08 or (sw and x[0] >= 0.6 * sw and x[0] >= 0.03)) and not (x[3] > 0.40) for x in F)  # orang lain yang dekat/jelas (budak, bayi, pasangan)
    bad = famhit or other or r["lying"] or r["dark"] or r["blur"] or r["gfx"]
    return dict(bad=bool(bad), shu=bool(shuhit), cx=(float(np.median([x[4] for x in shuhit])) if shuhit else 0.5), nf=len(F))


def _save_raw(raw):
    json.dump({k: {a: b for a, b in v.items() if a != "url"} for k, v in raw.items()}, open("out/poolraw.json", "w"))


_W = {}


def _winit(famidx, shuidx):
    det, rec = models(); det.setScoreThreshold(0.6); _W.update(det=det, rec=rec, fam=_fmat(famidx), shu=_fmat(shuidx)); cv2.setNumThreads(1)
    os.makedirs("w", exist_ok=True)


def _work(it):
    """Analisis satu item. Pulang (id, rekod) atau (id, None) bila gagal."""
    det, rec, fam, shu = _W["det"], _W["rec"], _W["fam"], _W["shu"]
    try:
        if it["video"]:
            p = f"w/a{os.getpid()}.mp4"; download(it, p); cap = cv2.VideoCapture(p); fps = cap.get(5) or 30; N = int(cap.get(7)); dur = N / fps; W_, H_ = cap.get(3), cap.get(4); tl = []; step = 0.5
            for k in range(min(120, int(dur / step))):
                cap.set(1, int(k * step * fps)); okf, fr = cap.read()
                if not okf: break
                d = _raw(fr, det, rec, fam, shu); d["t"] = k * step; tl.append(d)
            cap.release(); os.remove(p)
            if not tl: return it["id"], None
            return it["id"], dict(kind="v", url=it["url"], ts=it["ts"], dur=dur, portrait=bool(H_ > W_), tl=tl)
        r = requests.get(it["url"] + "=w1080", headers=H, timeout=60); fr = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
        if fr is None: return it["id"], None
        return it["id"], dict(kind="p", url=it["url"], ts=it["ts"], portrait=bool(fr.shape[0] > fr.shape[1]), tl=[dict(_raw(fr, det, rec, fam, shu), t=0)])
    except Exception as e:
        print("gagal", it["id"][:10], str(e)[:80], flush=True); return it["id"], None


def pool_raw(famidx, shuidx=(0, 3, 4, 5, 10, 13, 14, 15)):
    """Analisis item album yang belum pernah dianalisis (tambahan baru sahaja). Simpan data mentah ke out/poolraw.json; tiada gambar muka disimpan."""
    items = album_items(); os.makedirs("w", exist_ok=True)
    raw = json.load(open("out/poolraw.json")) if os.path.exists("out/poolraw.json") else {}
    _u = {i["id"]: i["url"] for i in items}
    for k in list(raw):
        if k in _u and not (raw[k].get("kind") == "v" and not raw[k].get("tl")): raw[k]["url"] = _u[k]
        else: del raw[k]  # tiada dalam album, atau video kosong (gagal dahulu): analisis semula
    todo = [it for it in items if it["id"] not in raw]; todo.sort(key=lambda i: (i["video"], -i["ts"])); print("item album:", len(items), "baharu:", len(todo), flush=True)
    import time; t0 = time.time(); budget = float(os.environ.get("BUDGET_MIN", "320")) * 60
    import multiprocessing as mp
    nw = int(os.environ.get("WORKERS", "4")); done = 0
    if nw <= 1:
        _winit(famidx, shuidx)
        for n, it in enumerate(todo):
            if time.time() - t0 > budget: break
            k, rec_ = _work(it)
            if rec_: raw[k] = rec_
    else:
        _winit(famidx, shuidx)  # muat turun/semak model SEKALI dahulu (elak pekerja berebut menulis fail model)
        ctx = mp.get_context("fork")
        with ctx.Pool(nw, initializer=_winit, initargs=(famidx, shuidx)) as pool:
            for k, rec_ in pool.imap_unordered(_work, todo, chunksize=1):
                done += 1
                if rec_: raw[k] = rec_
                if done % 100 == 0: _save_raw(raw); print("disimpan", done, "masa", int(time.time() - t0), flush=True)
                if time.time() - t0 > budget: print("had masa, sambung larian seterusnya", flush=True); pool.terminate(); break
    _save_raw(raw); build_pool(raw)


def prep_pool():
    """Untuk larian harian: muat poolraw (tanpa pautan), sambung pautan daripada album semasa, bina out/pool.json."""
    raw = json.load(open("out/poolraw.json")); u = {i["id"]: i["url"] for i in album_items()}
    for k in list(raw):
        if k in u: raw[k]["url"] = u[k]
        else: del raw[k]
    build_pool(raw); return len(raw)


def build_pool(raw=None):
    raw = raw or json.load(open("out/poolraw.json")); out = []; vi = pk = 0
    for iid, r in raw.items():
        if r["kind"] == "v":
            idn = f"v{vi}"; vi += 1; step = 0.5; segs = []; cur = None; tl = r["tl"]
            for fl in tl:
                d = _rule(fl)
                if d["bad"]:
                    if cur: segs.append(cur); cur = None
                else:
                    if cur is None: cur = dict(a=fl["t"], b=fl["t"] + step, shu=0, n=0, cx=[], first=d["shu"])
                    cur["b"] = fl["t"] + step; cur["n"] += 1; cur["shu"] += 1 if d["shu"] else 0
                    if d["shu"]: cur["cx"].append(d["cx"])
            if cur: segs.append(cur)
            segs = [dict(a=s["a"], b=min(s["b"], r["dur"]), shu=s["shu"] / s["n"], first=bool(s["first"]), cx=(float(np.median(s["cx"])) if s["cx"] else 0.5)) for s in segs if s["b"] - s["a"] >= 2.5]
            out.append(dict(id=idn, kind="v", aid=iid, url=r["url"], ts=r["ts"], dur=r["dur"], portrait=r["portrait"], segs=segs, nfaces=sum(1 for f in tl if f["f"])))
        else:
            idn = f"p{pk}"; pk += 1; d = _rule(r["tl"][0])
            out.append(dict(id=idn, kind="p", aid=iid, url=r["url"], ts=r["ts"], portrait=r["portrait"], ok=not d["bad"], shu=d["shu"], cx=d["cx"], nf=d["nf"]))
    # "Peristiwa" berisiko: item yang dirakam dalam masa 20 minit daripada mana-mana item yang ada muka keluarga jelas (atau yang Shukri buang) turut ditolak
    exa = set(json.load(open("data/exclude.json"))) if os.path.exists("data/exclude.json") else set(); bad_ts = []
    for iid, r in raw.items():
        if iid in exa or any(any(x[2] > 0.40 and x[2] > x[3] + 0.05 and x[0] >= 0.05 for x in fl["f"]) for fl in r["tl"]): bad_ts.append(r["ts"])
    n0 = 0; lulus = set(json.load(open("data/approved.json"))) if os.path.exists("data/approved.json") else set()
    for x in out:
        if x["aid"] not in lulus and any(abs(x["ts"] - t) < float(os.environ.get("EVENT_MIN", "10")) * 60 * 1000 for t in bad_ts):
            n0 += 1
            if x["kind"] == "p": x["ok"] = False
            else: x["segs"] = []
    print("ditolak kerana berdekatan masa dengan keluarga:", n0, "daripada peristiwa:", len(bad_ts), flush=True)
    json.dump(out, open("out/pool.json", "w")); v = [x for x in out if x["kind"] == "v"]; ph = [x for x in out if x["kind"] == "p"]
    print("video:", len(v), "ada segmen selamat:", sum(1 for x in v if x["segs"]), "| gambar:", len(ph), "selamat:", sum(1 for x in ph if x["ok"]), "ada Shukri:", sum(1 for x in ph if x["ok"] and x["shu"]), flush=True)


def sheet():
    """Helaian calon (hanya muka Shukri / pemandangan yang lulus peraturan) untuk semakan pakaian."""
    P = json.load(open("out/pool.json")); exa = set(json.load(open("data/exclude.json"))) if os.path.exists("data/exclude.json") else set(); tiles = []; meta = {}
    def tile(img, label):
        s = min(200 / img.shape[1], 356 / img.shape[0]); t = cv2.resize(img, None, fx=s, fy=s); can = np.zeros((356, 200, 3), np.uint8); can[:t.shape[0], :t.shape[1]] = t
        cv2.rectangle(can, (0, 0), (74, 20), (0, 0, 0), -1); cv2.putText(can, label, (3, 15), 0, 0.5, (0, 255, 255), 1); return can
    for x in P:
        if x["aid"] in exa: continue
        try:
            if x["kind"] == "p" and x["ok"] and (x["shu"] or x["nf"] == 0):
                r = requests.get(x["url"] + "=w400", headers=H, timeout=60); im = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR); tiles.append(tile(im, x["id"])); meta[x["id"]] = x["aid"]
            elif x["kind"] == "v":
                ss = [(k, s) for k, s in enumerate(x["segs"]) if s["b"] - s["a"] >= 3.5 and (s["shu"] >= 0.4 or x["nfaces"] == 0)]
                if not ss: continue
                p = "w/s.mp4"; download(x, p); cap = cv2.VideoCapture(p); fps = cap.get(5) or 30
                for k, s in ss:
                    cap.set(1, int((s["a"] + s["b"]) / 2 * fps)); okf, fr = cap.read()
                    if okf: tiles.append(tile(fr, f'{x["id"]}.{k}')); meta[f'{x["id"]}.{k}'] = x["aid"]
                cap.release(); os.remove(p)
        except Exception as e: print("sheet gagal", x["id"], str(e)[:60])
    cols = 7
    while len(tiles) % cols: tiles.append(np.zeros((356, 200, 3), np.uint8))
    cv2.imwrite("out/cand.jpg", np.vstack([np.hstack(tiles[r * cols:(r + 1) * cols]) for r in range(len(tiles) // cols)]), [cv2.IMWRITE_JPEG_QUALITY, 80]); json.dump(meta, open("out/cand.json", "w")); print("calon:", len(meta))


def sheet2(N=160, cols=4, rows=5):
    """Helaian semakan pakaian: calon muka Shukri jelas (belum diluluskan), dipilih sekata merentas masa. Keluar halaman out/cand_N.jpg dan out/cand.json (nombor -> id album)."""
    P = json.load(open("out/pool.json")); exa = set(json.load(open("data/exclude.json"))) if os.path.exists("data/exclude.json") else set(); apr = set(json.load(open("data/approved.json"))) if os.path.exists("data/approved.json") else set(); c = []
    for x in P:
        if x["aid"] in exa or x["aid"] in apr: continue
        if x["kind"] == "p" and x["ok"] and x["shu"]: c.append((x["ts"], x, None))
        elif x["kind"] == "v":
            ss = [s for s in x["segs"] if s["b"] - s["a"] >= 3.5 and s["shu"] >= 0.6]
            if ss: c.append((x["ts"], x, max(ss, key=lambda s: s["b"] - s["a"])))
    disemak = [x["ts"] for x in P if x["aid"] in exa or x["aid"] in apr]  # syot hampir sama dengan yang sudah disemak tidak ditanya lagi
    c = [t for t in c if not any(abs(t[0] - z) < 90000 for z in disemak)]
    c.sort(key=lambda t: t[0]); d = []
    for t in c:
        if d and t[0] - d[-1][0] < 90000: continue
        d.append(t)
    def ev(L, k): return L if len(L) <= k else [L[int(i * len(L) / k)] for i in range(k)]
    vids = [t for t in d if t[1]["kind"] == "v"]; phs = [t for t in d if t[1]["kind"] == "p"]; nv = min(len(vids), N * 3 // 10)
    sel = ev(vids, nv) + ev(phs, N - nv); sel.sort(key=lambda t: t[0]); print("calon layak (selepas buang yang berdekatan):", len(d), "gambar", len(phs), "klip", len(vids), "| dipilih:", len(sel), flush=True)
    W, Hh = 240, 427; tiles = []; meta = {}
    def tile(img, label):
        s = min(W / img.shape[1], Hh / img.shape[0]); t = cv2.resize(img, None, fx=s, fy=s); can = np.zeros((Hh, W, 3), np.uint8); can[:t.shape[0], :t.shape[1]] = t
        cv2.rectangle(can, (0, 0), (62, 26), (0, 0, 0), -1); cv2.putText(can, label, (4, 20), 0, 0.7, (0, 255, 255), 2); return can
    for ts, x, s in sel:
        try:
            if x["kind"] == "p":
                r = requests.get(x["url"] + "=w500", headers=H, timeout=60); im = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
            else:
                p = "w/s.mp4"; download(x, p); cap = cv2.VideoCapture(p); fps = cap.get(5) or 30; cap.set(1, int((s["a"] + s["b"]) / 2 * fps)); okf, im = cap.read(); cap.release(); os.remove(p)
                if not okf: continue
            if im is None: continue
            n = len(tiles) + 1; tiles.append(tile(im, str(n))); meta[str(n)] = x["aid"]
        except Exception as e: print("sheet2 gagal", x["id"], str(e)[:60], flush=True)
    per = cols * rows; pages = []
    for pg in range(0, len(tiles), per):
        part = tiles[pg:pg + per]
        while len(part) < per: part.append(np.zeros((Hh, W, 3), np.uint8))
        im = np.vstack([np.hstack(part[r * cols:(r + 1) * cols]) for r in range(rows)]); f = f"out/cand_{pg // per + 1}.jpg"; cv2.imwrite(f, im, [cv2.IMWRITE_JPEG_QUALITY, 85]); pages.append(f)
    json.dump(meta, open("out/cand.json", "w")); json.dump(dict(pages=pages, total=len(d), photos=len(phs), clips=len(vids), shown=len(tiles)), open("out/cand_info.json", "w")); print("halaman:", len(pages), "tile:", len(tiles), flush=True)


def _norm_clip(src, a, dur, out, cx=0.5, photo=False):
    vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,format=yuv420p"
    if photo:
        im = cv2.imread(src); h, w = im.shape[:2]; tw = int(h * 9 / 16) if w / h > 9 / 16 else w; th = h if w / h > 9 / 16 else int(w * 16 / 9)
        x0 = int(max(0, min(w - tw, cx * w - tw / 2))); y0 = max(0, (h - th) // 2); cv2.imwrite(src + ".c.jpg", im[y0:y0 + th, x0:x0 + tw])
        im = cv2.imread(src + ".c.jpg"); im = cv2.resize(im, (1188, 2112), interpolation=cv2.INTER_AREA); nfr = int(dur * 30)
        pr = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1080x1920", "-r", "30", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
        for k in range(nfr):
            z = 1 + 0.10 * k / max(1, nfr); cw, ch = 1188 / z, 2112 / z; x0 = (1188 - cw) / 2; y0 = (2112 - ch) / 2
            M = np.float32([[1080 / cw, 0, -x0 * 1080 / cw], [0, 1920 / ch, -y0 * 1920 / ch]]); pr.stdin.write(cv2.warpAffine(im, M, (1080, 1920), flags=cv2.INTER_LINEAR).tobytes())
        pr.stdin.close(); pr.wait()
        return
    pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:stream_side_data=rotation", "-of", "json", src], capture_output=True, text=True); sj = json.loads(pr.stdout)["streams"][0]
    w, h = float(sj["width"]), float(sj["height"])
    for sd in sj.get("side_data_list", []):
        if abs(int(sd.get("rotation", 0))) in (90, 270): w, h = h, w
    if w / h > 9 / 16 + 0.05:
        cw = h * 9 / 16; x0 = int(max(0, min(w - cw, cx * w - cw / 2))); vf = f"crop={int(cw)}:{int(h)}:{x0}:0,scale=1080:1920,setsar=1,format=yuv420p"
    R.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.2f}", "-i", src, "-t", f"{dur:.2f}", "-an", "-vf", "fps=30," + vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out])


import zlib


# caption umum untuk video yang ayatnya ditulis Shukri (dia boleh ubah di Telegram)
CAPTION_AM = [
    ["Amboi... jom tengok sampai habis ya 😊", "Mana tahu ada yang berguna untuk anda.", "Semoga urusan anda dipermudahkan."],
    ["Amboi... simpanan anda apa khabar? 🤍", "Sesibuk mana pun, jangan lupa jaga diri dan simpanan ya.", "Mula sikit-sikit pun sudah cantik."],
    ["Amboi... yang ini anda setuju tak? 😊", "Luangkan masa sekejap untuk fikirkan.", "Semoga anda sentiasa diberi kemudahan."],
    ["Amboi... masih tunggu masa sesuai? 🤍", "Tak perlu tergesa-gesa, cukup mula dengan selesa.", "Saya doakan yang terbaik untuk anda."],
    ["Amboi... singgah sekejap ya 😊", "Ada perkongsian kecil yang manis untuk anda.", "Kongsikan juga dengan orang tersayang."],
    ["Amboi... kalau bukan sekarang, bila lagi ya? 🌷", "Langkah kecil hari ini sangat bermakna.", "Semoga rezeki anda terus bertambah."],
]


def compose(date_seed, theme_i, style, excl=(), outdir="out/c2", excl_aid=(), cta_i=0, teks=None):
    """Satu mata teks = satu visual (klip video atau gambar). Bila mata berubah, visual pun berubah. Visual pertama mesti ada muka Shukri."""
    if str(date_seed) == "2026-12-23-pagi":  # Shukri: video 23/12 pagi KEKAL seperti pratonton 22:40 (aturan lama), sekali sahaja
        import overlay_auto_2312 as lama
        return lama.compose(date_seed, theme_i, style, excl, outdir, excl_aid, cta_i, teks)
    import time; T0 = time.time()
    import stok_semak as SS
    exa = (set(json.load(open("data/exclude.json"))) if os.path.exists("data/exclude.json") else set()) | SS.dibuang(); P = [x for x in json.load(open("out/pool.json")) if x["id"] not in excl and x["aid"] not in exa and x["aid"] not in excl_aid]
    disahkan = SS.guna_dalam_pool(P)
    rnd = random.Random(date_seed); lines = json.load(open("overlay_lines.json")); th = dict(lines[theme_i]); ctas = json.load(open("data/cta.json")); th["pts"] = th["pts"] + [ctas[cta_i % len(ctas)]]; texts = [th["hook"]] + th["pts"]; os.makedirs("w", exist_ok=True)
    for k, v in (teks or {}).items():  # ayat yang Shukri ubah melalui Telegram
        if 0 < int(k) <= len(texts): texts[int(k) - 1] = v
    if teks: th["cap"] = random.Random("cap" + str(date_seed)).choice(CAPTION_AM)  # Shukri: caption TAK BOLEH salin ayat dalam video
    th["hook"], th["pts"] = texts[0], texts[1:]; os.makedirs(outdir, exist_ok=True)
    json.dump(texts, open(f"{outdir}/teks.json", "w"), ensure_ascii=False)
    segs = [(x, s) for x in P if x["kind"] == "v" for s in x["segs"] if s["b"] - s["a"] >= 3.5]
    apr = set(json.load(open("data/approved.json"))) if os.path.exists("data/approved.json") else set()
    apr |= disahkan  # disemak Shukri dalam BOT SHUKRI
    STRICT = len(apr) >= 40  # bila cukup visual yang Shukri dah lulus, visual ada muka dia HANYA daripada senarai lulus (pakaian dijamin); pemandangan tanpa orang bebas
    V1 = [(x, s) for x, s in segs if s["shu"] >= 0.6 and (x["aid"] in apr or not STRICT)]; V2 = [(x, s) for x, s in segs if x["aid"] in apr or x["nfaces"] == 0 or (s["shu"] >= 0.6 and not STRICT)]; P1 = [x for x in P if x["kind"] == "p" and x["ok"] and x["shu"] and (x["aid"] in apr or not STRICT)]; P2 = [x for x in P if x["kind"] == "p" and x["ok"] and x["nf"] == 0]
    F1 = [(x, s) for x, s in V1 if s["first"]]
    for L in (V1, V2, P1, P2, F1): rnd.shuffle(L)
    V1.sort(key=lambda t: t[0]["aid"] not in apr); V2.sort(key=lambda t: t[0]["aid"] not in apr); F1.sort(key=lambda t: t[0]["aid"] not in apr); P1.sort(key=lambda t: t["aid"] not in apr)
    print("pilihan: klip Shukri", len(V1), "klip semua", len(V2), "gambar Shukri", len(P1), "gambar pemandangan", len(P2), flush=True)
    used = set(); last = [None]; plan = []
    def take_v(L):
        for x, s in L:
            if x["id"] not in used and x["id"] != last[0]: return ("v", x, s)
    def take_p(L):
        for x in L:
            if x["id"] not in used and x["id"] != last[0]: return ("p", x, None)
    # Shukri (22 Dis): babak album SEMUA mesti muka dia (3 babak); 2 babak library ditukar di bawah
    order = [lambda: take_v(F1) or take_p([p for p in P1 if p.get("nf", 1)]) or take_v([t for t in V1 if t[0].get("nfaces", 1)]), lambda: take_p(P1) or take_v(V1), lambda: take_v(V1) or take_p(P1), lambda: take_p(P1) or take_v(V1), lambda: take_v(V1) or take_p(P1)]
    for i in range(len(texts)):
        if i in (2, 4): plan.append(("lib", None, None)); continue  # babak library, bukan gambar album
        pick = order[i]()
        if not pick: raise SystemExit("tiada visual muka Shukri cukup")
        used.add(pick[1]["id"]); last[0] = pick[1]["id"]; plan.append(pick)
    import overlay_lib as LB
    lib = LB.senarai(); libdone = []
    # Shukri (22 Dis): setiap video WAJIB ada tiga sumber: album (muka dia), broll-library dan stok Mixkit/Pixabay
    kump = {"broll": [x for x in lib if not LB.stok(x[0]) and not LB.muka_dia(x[0])], "stok": [x for x in lib if LB.stok(x[0])]}
    libslots = {2: "broll", 4: "stok"} if theme_i % 2 == 0 else {2: "stok", 4: "broll"}
    print("library: broll", len(kump["broll"]), "stok", len(kump["stok"]), flush=True)
    parts = []; bounds = []; t = 0.0; okplan = []
    for i, (k, x, s) in enumerate(plan):
        want = 4.2 if i == 0 else 3.9; q = f"w/n{i}.mp4"  # Shukri: video 18-25 saat
        got = None
        if i in libslots:
            L = kump[libslots[i]]
            got = LB.ambil(L, f"{date_seed}-{i}", set(excl_aid) | set(libdone), want, q, _norm_clip) or LB.ambil(L, f"{date_seed}-{i}", set(libdone), want, q, _norm_clip)  # habis yang baharu: ulang
            if not got: raise SystemExit("tiada visual " + libslots[i])
        if got:
            k, x, dd = "lib", dict(id=got[0], aid=got[0]), got[1]; plan[i] = (k, x, None); libdone.append(got[0])
        else:
            for cuba in range(12):  # visual album yang ada tulisan besar diganti dengan yang lain
                if k == "v":
                    p = f"w/c{i}.mp4"; download(x, p); dd = min(want, s["b"] - s["a"]); _norm_clip(p, s["a"], dd, q, s["cx"]); os.remove(p)
                else:
                    dd = want - 0.5; p = f"w/c{i}.jpg"; open(p, "wb").write(requests.get(x["url"] + "=w1600", headers=H, timeout=60).content); _norm_clip(p, 0, dd, q, x["cx"], True)
                if not R.has_text(q, dd): break
                print("ditolak (ada tulisan):", x["id"], flush=True)
                pick = order[i]() or take_p(P1) or take_v(V1)
                if not pick: raise SystemExit("tiada visual cukup")
                used.add(pick[1]["id"]); k, x, s = plan[i] = pick
            else:
                raise SystemExit("tiada visual tanpa tulisan")
        parts.append(q); bounds.append((t + (0.3 if i == 0 else 0.0), t + dd - 0.1)); t += dd; okplan.append((k, x["id"], round(dd, 1))); print("visual", i, k, x["id"], round(time.time() - T0), "s", flush=True)
    k0, x0, s0 = plan[0]
    if not ((k0 == "v" and s0["shu"] >= 0.6) or (k0 == "p" and x0["shu"])): raise SystemExit("tiada visual muka Shukri")
    open("w/list.txt", "w").write("".join(f"file '{q.split('/')[-1]}'\n" for q in parts))
    R.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "w/list.txt", "-vf", R.SERAGAM, "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "w/combo.mp4"])
    out, cov, cap, meta2 = R.render("w/combo.mp4", th, outdir, seed=zlib.crc32(str(date_seed).encode()) % 100000, style=style, bounds=bounds, pagi=str(date_seed).endswith("-pagi"))
    json.dump(okplan, open(f"{outdir}/plan.json", "w")); print("pelan:", okplan, "bounds", [(round(a, 1), round(b, 1)) for a, b in bounds], flush=True)
    # bingkai semakan: satu bingkai pertengahan setiap mata + kad akhir
    mids = [(a + b) / 2 for a, b in bounds] + [meta2["T"] - 1.0]
    for n, m in enumerate(mids): R.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{m + 0.1:.2f}", "-i", out, "-frames:v", "1", "-vf", "scale=270:-1", f"{outdir}/f{n}.jpg"])
    print("siap", out, meta2, os.path.getsize(out) / 1e6, "MB")
    return [x["aid"] for k, x, s in plan]


def combo(famidx, ids, theme_i, style):
    """Satukan beberapa klip pendek (ikut nombor video) menjadi satu footage, kemudian render overlay."""
    lines = json.load(open("overlay_lines.json")); os.makedirs("w", exist_ok=True); meta = {m["i"]: m for m in json.load(open("out/videos.json"))}; parts = []
    for n, i in enumerate(ids):
        p = f"w/c{n}.mp4"; download(dict(url=meta[i]["url"]), p); q = f"w/n{n}.mp4"
        dur = min(meta[i]["info"]["dur"], 9.0)
        R.run(["ffmpeg", "-v", "error", "-y", "-i", p, "-t", f"{dur:.2f}", "-an", "-vf", "fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", q]); parts.append(q)
    open("w/list.txt", "w").write("".join(f"file '{q.split('/')[-1]}'\n" for q in parts))
    R.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "w/list.txt", "-vf", R.SERAGAM, "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "w/combo.mp4"])
    out, cov, cap, meta2 = R.render("w/combo.mp4", lines[theme_i], "out/c1", style=style)
    print("siap", out, meta2, os.path.getsize(out) / 1e6, "MB")


def render_one(famidx, shukri_idx=None, pick=0, theme_i=0):
    """Langkah B: guna cache. famidx = senarai kluster keluarga (dipilih sekali, disahkan manusia) -> data/family_faces.npy."""
    det, rec = models(); cache = np.load("data/cache_clusters.npz")  # kluster yang disahkan manusia (21 Dis 2026)
    fam = []
    for ci in famidx:
        a = cache[f"c{ci}"]; fam += [r for r in a[:: max(1, len(a) // 40)]]
    np.save(FAM, np.array(fam, np.float32)); print("rujukan keluarga:", len(fam))
    meta = json.load(open("out/videos.json")); ok = []
    for m in meta:
        info = m["info"]; embs = [(k, np.array(e, np.float32).reshape(1, -1), w, None) for k, e, w in m["emb"]]
        fm = family_match(embs, fam, rec)
        if not fm and info["portrait"] and embs and 3 <= info["dur"] <= 180: ok.append((len(embs) + (30 if info["early"] else 0), m))
    print("calon:", len(ok)); ok.sort(key=lambda x: -x[0])
    lines = json.load(open("overlay_lines.json")); res = []
    for n_, (pk, ti) in enumerate(zip(str(pick).split("+"), str(theme_i).split("+")), 1):
        n, m = ok[int(pk)]
        os.makedirs("w", exist_ok=True); p = "w/pick.mp4"; download(dict(url=m["url"]), p)
        out, cov, cap, meta2 = R.render(p, lines[int(ti)], f"out/v{n_}", style=int(ti) + n_)
        print("siap", out, meta2, "ts", m["ts"], "dur", m["info"]["dur"], os.path.getsize(out) / 1e6, "MB"); res.append(dict(v=n_, i=m["i"], theme=lines[int(ti)]["id"], meta=meta2))
    json.dump(dict(res=res, calon=[(x[1]["i"], x[0]) for x in ok]), open("out/info.json", "w"))


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "clusters": clusters()
    elif mode == "review": review([int(x) for x in sys.argv[2].split(",")])
    elif mode == "poolraw": pool_raw([int(x) for x in sys.argv[2].split(",")])
    elif mode == "build": build_pool()
    elif mode == "sheet": sheet()
    elif mode == "sheet2": sheet2()
    elif mode == "pool": pool([int(x) for x in sys.argv[2].split(",")])
    elif mode == "compose": compose(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), set(), sys.argv[5] if len(sys.argv) > 5 else "out/c2")
    elif mode == "combo": combo([int(x) for x in sys.argv[2].split(",")], [int(x) for x in sys.argv[3].split(",")], int(sys.argv[4]), int(sys.argv[5]))
    elif mode == "render": render_one([int(x) for x in sys.argv[2].split(",")], pick=sys.argv[3], theme_i=sys.argv[4])
