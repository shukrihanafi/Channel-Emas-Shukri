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
    if not (ctype.startswith("video/") or ctype.startswith("image/")):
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


def tiktok_schedule(account_id, url, caption, when_iso, cover_url=None):
    """Jadual video TikTok awam pada when_iso (ISO 8601 dengan zon waktu, cth 2027-01-05T13:00:00+08:00)."""
    ts = {"privacy_level": "PUBLIC_TO_EVERYONE", "content_preview_confirmed": True,
          "express_consent_given": True, "allow_comment": True, "allow_duet": True, "allow_stitch": True,
          "video_cover_timestamp_ms": 10}  # kulit = bingkai pertama video (thumbnail Shukri ialah bingkai 0)
    if cover_url:
        ts["video_cover_image_url"] = cover_url  # gambar bingkai pertama yang sama; gambar menang atas masa
    return _post({
        "content": caption[:2200],
        "mediaItems": [{"type": "video", "url": url}],
        "platforms": [{"platform": "tiktok", "accountId": account_id}],
        "tiktokSettings": ts,
        "scheduledFor": when_iso,
    })


def _yt_tag(t):
    from tag import tag
    return tag(t, "yt")


def youtube_schedule(account_id, url, title, description, when_iso, cover_url=None):
    """Jadual YouTube Shorts (awam) pada when_iso (ISO 8601 dengan zon waktu)."""
    return _post({
        "content": _yt_tag(description)[:5000],
        "mediaItems": [dict({"type": "video", "url": url}, **({"thumbnail": cover_url} if cover_url else {}))],
        "platforms": [{"platform": "youtube", "accountId": account_id,
                       "platformSpecificData": {"title": title[:100], "visibility": "public", "madeForKids": False}}],
        "scheduledFor": when_iso,
    })


def update_time(post_id, when_iso):
    """Tukar masa jadual satu post Zernio yang belum siar."""
    r = requests.put(f"{BASE}/posts/{post_id}", headers=_h(), json={"scheduledFor": when_iso}, timeout=(15, 60))
    if r.status_code >= 400:
        raise RuntimeError(f"Zernio tukar masa {r.status_code}: {_err(r)}")
    return r.json()


def find_post_id(platform, old_iso):
    """Cari id post Zernio ikut platform dan masa jadual lama (untuk post lama yang id tidak disimpan)."""
    from datetime import datetime, timezone
    want = datetime.fromisoformat(old_iso).astimezone(timezone.utc)
    r = requests.get(f"{BASE}/posts", headers=_h(), params={"status": "scheduled", "limit": 100}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Zernio senarai {r.status_code}: {_err(r)}")
    j = r.json()
    items = j if isinstance(j, list) else (j.get("posts") or j.get("data") or [])
    for p in items:
        try:
            t = datetime.fromisoformat(str(p.get("scheduledFor")).replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        plats = [(x.get("platform") or "").lower() for x in (p.get("platforms") or [])]
        if platform in plats and abs((t - want).total_seconds()) < 60:
            return p.get("_id") or p.get("id")
    return None


def cover_from_video(path):
    """Ambil bingkai pertama video (thumbnail Shukri ada pada bingkai 0), muat naik, pulangkan URL gambar. Gagal -> None."""
    import subprocess
    try:
        import imageio_ffmpeg
        jpg = path + ".cover.jpg"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", "0", "-i", path,
                        "-frames:v", "1", "-q:v", "2", jpg], check=True, timeout=60)
        if os.path.getsize(jpg) > 15 * 1024 * 1024:
            return None
        return upload(jpg)
    except Exception as e:
        print("Kulit gagal dibuat, guna masa sahaja:", e)
        return None


def get_post(post_id):
    """Keadaan satu post Zernio (status keseluruhan dan setiap platform)."""
    r = requests.get(f"{BASE}/posts/{post_id}", headers=_h(), timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Zernio baca post {r.status_code}: {_err(r)}")
    return r.json().get("post") or r.json()


def delete_post(post_id):
    """Padam satu post Zernio yang belum siar."""
    r = requests.delete(f"{BASE}/posts/{post_id}", headers=_h(), timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Zernio padam {r.status_code}: {_err(r)}")
    return True


def set_youtube_thumbnail(post_id, thumb_url):
    """Tukar thumbnail video YouTube yang sudah siar melalui Zernio."""
    r = requests.post(f"{BASE}/posts/{post_id}/update-metadata", headers=_h(),
                      json={"platform": "youtube", "thumbnailUrl": thumb_url}, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"Zernio thumbnail {r.status_code}: {_err(r)}")
    return r.json()


def cover_retry(path, n=3):
    """cover_from_video dengan beberapa percubaan (rangkaian / ffmpeg kadang-kadang gagal sekali)."""
    import time
    for i in range(n):
        c = cover_from_video(path)
        if c:
            return c
        time.sleep(3)
    return None


def has_thumbnail(path):
    """Bingkai pertama video ialah papan thumbnail merah Shukri? True / False; None jika tak dapat semak (jangan sekat video)."""
    import subprocess
    try:
        import imageio_ffmpeg
        from PIL import Image
        jpg = path + ".f0.jpg"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", "0", "-i", path, "-frames:v", "1",
                        "-vf", "scale=216:-1", "-q:v", "4", jpg], check=True, timeout=60)
        px = list(Image.open(jpg).convert("RGB").resize((24, 40)).getdata())
        r, g, b = (sum(p[i] for p in px) / len(px) for i in range(3))
        return bool(r > 70 and r > 1.7 * g and r > 1.7 * b)
    except Exception as e:
        print("Semak thumbnail gagal:", e)
        return None


def video_fp(path):
    """Cap jari visual video: dHash 3 bingkai (2s, 5s, 9s). Senarai integer; kosong jika gagal."""
    import subprocess
    out = []
    try:
        import imageio_ffmpeg
        from PIL import Image
        for t in ("2", "5", "9"):
            jpg = f"{path}.fp{t}.jpg"
            try:
                subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", t, "-i", path, "-frames:v", "1", "-q:v", "5", jpg],
                               check=True, timeout=60)
                px = list(Image.open(jpg).convert("L").resize((9, 8)).getdata())
            except Exception:
                continue
            h = 0
            for y in range(8):
                for x in range(8):
                    h = (h << 1) | (1 if px[y * 9 + x] > px[y * 9 + x + 1] else 0)
            out.append(h)
    except Exception as e:
        print("Cap jari video gagal:", e)
    return out


def fp_same(a, b):
    """Dua cap jari sama video? Sekurang-kurangnya 2 bingkai hampir serupa (atau semua bingkai jika kurang)."""
    n = min(len(a), len(b))
    if n == 0:
        return False
    close = sum(1 for i in range(n) if bin(a[i] ^ b[i]).count("1") <= 6)
    return close >= min(2, n)


def frame0_jpg(path):
    """Simpan bingkai pertama video sebagai JPEG dan pulangkan laluannya (None jika gagal)."""
    import subprocess
    try:
        import imageio_ffmpeg
        jpg = path + ".t0.jpg"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", "0", "-i", path, "-frames:v", "1", "-q:v", "3", jpg],
                       check=True, timeout=60)
        return jpg
    except Exception as e:
        print("Bingkai pertama gagal:", e)
        return None
