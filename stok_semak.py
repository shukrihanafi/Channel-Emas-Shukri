"""Semakan gambar stok video overlay oleh Shukri melalui BOT SHUKRI.
Peraturan Shukri: tak balas = gambar OK (dipakai selepas 24 jam); 'buang <nombor>' = dibuang; 'pulih <nombor>' = batal buang.
Fail di sini hanya menyimpan ID item album dan nombor (tiada gambar, pautan atau nama)."""
import base64, json, os, re, time, requests

F = "data/stok_semak.json"   # ditulis oleh larian analisis: {"item": {nombor: {"aid":.., "t": masa dihantar}}}
B = "data/stok_buang.json"   # ditulis oleh relay: [nombor]
TEMPOH = 24 * 3600
ARAHAN = re.compile(r"^\s*/?(buang|pulih)(?:@\w+)?[\s:,]+([\d\s,]+?)\s*$", re.I)


def _baca(f, lalai):
    try:
        return json.load(open(f))
    except Exception:
        return lalai


def lulus():
    buang = set(_baca(B, []))
    return {x["aid"] for n, x in _baca(F, {}).get("item", {}).items() if n not in buang and not x.get("tapis") and time.time() - x["t"] >= TEMPOH}


def dibuang():
    item = _baca(F, {}).get("item", {})
    return {item[n]["aid"] for n in _baca(B, []) if n in item}


def _tulis_buang(nombor, buang):
    repo, tok = os.getenv("GITHUB_REPOSITORY", ""), os.getenv("GITHUB_TOKEN", "")
    url = f"https://api.github.com/repos/{repo}/contents/{B}"
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    for i in range(4):
        r = requests.get(url, headers=H, params={"ref": "main"}, timeout=20)
        if r.status_code not in (200, 404):
            time.sleep(1 + i)
            continue
        ada, sha = set(), None
        if r.status_code == 200:
            sha, ada = r.json()["sha"], set(json.loads(base64.b64decode(r.json()["content"]) or b"[]"))
        ada = ada | set(nombor) if buang else ada - set(nombor)
        body = {"message": "stok: arahan semakan dari Telegram", "branch": "main",
                "content": base64.b64encode(json.dumps(sorted(ada, key=int)).encode()).decode()}
        if sha:
            body["sha"] = sha
        if requests.put(url, headers=H, json=body, timeout=20).status_code in (200, 201):
            return True
        time.sleep(1 + i)
    return False


def arahan(teks):
    """Balasan untuk 'buang 3 7' / 'pulih 3'; None jika mesej bukan arahan stok."""
    m = ARAHAN.match(teks or "")
    if not m:
        return None
    buang = m[1].lower() == "buang"
    item = _baca(F, {}).get("item", {})
    minta = [str(int(n)) for n in re.findall(r"\d+", m[2])]
    ada, tiada = [n for n in minta if n in item], [n for n in minta if n not in item]
    baris = []
    if ada:
        if not _tulis_buang(ada, buang):
            return "⚠️ Tak berjaya disimpan. Sila taip semula sekejap lagi."
        senarai = " ".join(ada)
        baris.append(f"🗑️ Dibuang: {senarai}. Tak akan dipakai dalam video baharu.\nNak batal: pulih {senarai}" if buang
                     else f"✅ Dipulihkan: {senarai}")
    if tiada:
        baris.append("Nombor tiada dalam senarai: " + " ".join(tiada))
    return "\n".join(baris)
