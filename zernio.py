"""Zernio: hantar video ke TikTok (jadual) dan YouTube Shorts (terus) melalui API Zernio.
Dokumen: docs.zernio.com. Kunci API dalam rahsia GitHub ZERNIO_API_KEY (tidak pernah ditulis dalam kod)."""
import os, mimetypes
import requests

BASE = "https://zernio.com/api/v1"


def enabled():
    return bool(os.getenv("ZERNIO_API_KEY"))


def _h():
    return {"Authorization": f"Bearer {os.getenv('ZERNIO_API_KEY', '')}", "Content-Type": "application/json"}


def _err(r):
    try:
        j = r.json()
        return str(j.get("error") or j.get("message") or j)[:300]
    except Exception:
        return (r.text or "")[:300]


def accounts():
    """Pulangkan {platform: accountId} untuk akaun yang disambung."""
    r = requests.get(f"{BASE}/accounts", headers=_h(), timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Zernio akaun {r.status_code}: {_err(r)}")
    j = r.json()
    items = j if isinstance(j, list) else (j.get("accounts") or j.get("data") or [])
    out = {}
    for a in items:
        p = (a.get("platform") or "").lower()
        i = a.get("_id") or a.get("id") or a.get("accountId")
        if p and i and p not in out:
            out[p] = i
    return out


def upload(path):
    """Muat naik fail video ke simpanan Zernio, pulangkan publicUrl."""
    name = os.path.basename(path)
    ctype = mimetypes.guess_type(name)[0] or "video/mp4"
    if not ctype.startswith("video/"):
        ctype = "video/mp4"
    size = os.path.getsize(path)
    r = requests.post(f"{BASE}/media/presign", headers=_h(), timeout=30,
                      json={"filename": name, "contentType": ctype, "size": size})
    if r.status_code >= 400:
        raise RuntimeError(f"Zernio presign {r.status_code}: {_err(r)}")
    j = r.json()
    with open(path, "rb") as f:
        pr = requests.put(j["uploadUrl"], data=f, headers={"Content-Type": ctype}, timeout=(15, 300))
    if pr.status_code >= 400:
        raise RuntimeError(f"Zernio muat naik {pr.status_code}")
    return j["publicUrl"]


def _post(body):
    r = requests.post(f"{BASE}/posts", headers=_h(), json=body, timeout=(15, 120))
    if r.status_code >= 400:
        raise RuntimeError(f"Zernio post {r.status_code}: {_err(r)}")
    j = r.json()
    results = j.get("platformResults") or (j.get("post") or {}).get("platforms") or []
    for x in results:
        if (x.get("status") or "").lower() == "failed":
            raise RuntimeError(f"Zernio gagal: {str(x.get('error') or x)[:300]}")
    return j


def tiktok_schedule(account_id, url, caption, when_iso):
    """Jadual video TikTok awam pada when_iso (ISO 8601 dengan zon waktu, cth 2027-01-05T13:00:00+08:00)."""
    return _post({
        "content": caption[:2200],
        "mediaItems": [{"type": "video", "url": url}],
        "platforms": [{"platform": "tiktok", "accountId": account_id}],
        "tiktokSettings": {"privacy_level": "PUBLIC_TO_EVERYONE", "content_preview_confirmed": True,
                           "express_consent_given": True, "allow_comment": True, "allow_duet": True, "allow_stitch": True},
        "scheduledFor": when_iso,
    })


def youtube_schedule(account_id, url, title, description, when_iso):
    """Jadual YouTube Shorts (awam) pada when_iso (ISO 8601 dengan zon waktu)."""
    return _post({
        "content": description[:5000],
        "mediaItems": [{"type": "video", "url": url}],
        "platforms": [{"platform": "youtube", "accountId": account_id,
                       "platformSpecificData": {"title": title[:100], "visibility": "public", "madeForKids": False}}],
        "scheduledFor": when_iso,
    })
