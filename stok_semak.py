"""Semakan gambar stok video overlay oleh Shukri melalui BOT SHUKRI.
Peraturan Shukri: tak balas = gambar OK (dipakai selepas 24 jam); 'buang <nombor>' = dibuang; 'pulih <nombor>' = batal buang;
'guna <nombor>' = pakai juga gambar yang bot tapis (bertanda X).
Fail di sini hanya menyimpan ID item album dan nombor (tiada gambar, pautan atau nama)."""
import base64, json, os, re, time, requests

F = "data/stok_semak.json"   # ditulis oleh larian analisis: {"item": {nombor: {"aid":.., "t": masa dihantar}}}
B = "data/stok_buang.json"   # ditulis oleh relay: [nombor]
G = "data/stok_guna.json"    # ditulis oleh relay: [nombor] yang Shukri mahu pakai walaupun ditapis
TEMPOH = 24 * 3600
ARAHAN = re.compile(r"^\s*/?(buang|pulih|guna)(?:@\w+)?[\s:,]+([\d\s,\-–]+?)\s*$", re.I)


def _baca(f, lalai):
    try:
        return json.load(open(f))
    except Exception:
        return lalai


def _item():
    return _baca(F, {}).get("item", {})


def lulus():
    """Gambar lulus tapisan yang tidak dibuang dalam 24 jam."""
    buang = set(_baca(B, []))
    return {x["aid"] for n, x in _item().items() if n not in buang and not x.get("tapis") and time.time() - x["t"] >= TEMPOH}


def guna():
    """Gambar ditapis yang Shukri sendiri sahkan."""
    item, buang = _item(), set(_baca(B, []))
    return {item[n]["aid"] for n in _baca(G, []) if n in item and n not in buang and not item[n].get("gagal")}


def dibuang():
    item = _item()
    return {item[n]["aid"] for n in _baca(B, []) if n in item}


def guna_dalam_pool(P):
    """Gambar yang Shukri sahkan dianggap sah dipakai, mengatasi tapisan bot. Video ditapis: hanya 4 saat pertama
    (bahagian yang ditunjukkan kepadanya). Pulang ID yang disahkan."""
    disahkan, paksa = lulus(), guna()
    for x in P:
        if x["aid"] not in disahkan | paksa:
            continue
        if x["kind"] == "p":
            x["ok"] = x["shu"] = True
            continue
        if x["aid"] in paksa:
            x["segs"] = [dict(a=0.0, b=min(4.2, x["dur"]), shu=1.0, first=x["nfaces"] > 0, cx=0.5)]
        elif x["nfaces"] == 0:
            for s in x["segs"]:
                s["shu"] = 1.0
    return disahkan | paksa


def _tulis(fail, nombor, tambah):
    repo, tok = os.getenv("GITHUB_REPOSITORY", ""), os.getenv("GITHUB_TOKEN", "")
    url = f"https://api.github.com/repos/{repo}/contents/{fail}"
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    for i in range(4):
        r = requests.get(url, headers=H, params={"ref": "main"}, timeout=20)
        if r.status_code not in (200, 404):
            time.sleep(1 + i)
            continue
        lama, sha = set(), None
        if r.status_code == 200:
            sha, lama = r.json()["sha"], set(json.loads(base64.b64decode(r.json()["content"]) or b"[]"))
        baru = lama | set(nombor) if tambah else lama - set(nombor)
        if baru == lama:
            return True
        body = {"message": "stok: arahan semakan dari Telegram", "branch": "main",
                "content": base64.b64encode(json.dumps(sorted(baru, key=int)).encode()).decode()}
        if sha:
            body["sha"] = sha
        if requests.put(url, headers=H, json=body, timeout=20).status_code in (200, 201):
            return True
        time.sleep(1 + i)
    return False


def arahan(teks):
    """Satu mesej boleh ada beberapa baris arahan ('buang 19-22' baris baru 'guna 128 129'). None jika bukan arahan stok."""
    baris = [b for b in (teks or "").splitlines() if b.strip()]
    if not baris or not all(ARAHAN.match(b) for b in baris):
        return None
    return "\n".join(_satu_arahan(b) for b in baris)


def _satu_arahan(teks):
    """Balasan untuk 'buang 101 105' / 'pulih 101' / 'guna 103'; None jika mesej bukan arahan stok."""
    m = ARAHAN.match(teks or "")
    if not m:
        return None
    apa = m[1].lower()
    item = _item()
    minta = []
    for a, z in re.findall(r"(\d+)(?:\s*[-–]\s*(\d+))?", m[2]):
        minta += [str(n) for n in range(int(a), min(int(z or a), int(a) + 100) + 1)]
    ada, tiada = [n for n in minta if n in item], [n for n in minta if n not in item]
    gagal = [n for n in ada if apa == "guna" and item[n].get("gagal")]
    ada = [n for n in ada if n not in gagal]
    baris = []
    if ada:
        kerja = {"buang": [(B, True), (G, False)], "pulih": [(B, False)], "guna": [(G, True), (B, False)]}[apa]
        if not all(_tulis(f, ada, t) for f, t in kerja):
            return "⚠️ Tak berjaya disimpan. Sila taip semula sekejap lagi."
        senarai = " ".join(ada)
        baris.append({"buang": f"🗑️ Dibuang: {senarai}. Tak akan dipakai dalam video baharu.\nNak batal: pulih {senarai}",
                      "pulih": f"✅ Dipulihkan: {senarai}",
                      "guna": f"✅ Dimasukkan semula: {senarai}. Masuk giliran video overlay seterusnya.\nNak batal: buang {senarai}"}[apa])
    if gagal:
        baris.append("Tak boleh dipakai (video terlalu besar, terlalu pendek atau tak dapat dibuka): " + " ".join(gagal))
    if tiada:
        baris.append("Nombor tiada dalam senarai: " + " ".join(tiada))
    return "\n".join(baris)
