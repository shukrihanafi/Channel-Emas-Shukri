"""Hantar salinan video ke halaman shukriee.com/videobio (ruang simpanan Cloudflare R2).
Maksimum MAX video; video terlama dibuang bila lebih. Tidak boleh sekat platform lain: panggil dalam try/except."""
import json, os, subprocess, tempfile, datetime


def _ff():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"

ACCOUNT = "61707fb4c4c59c16f8acee45ec621a54"
BUCKET = "video-shukriee"
MAX = 100
PINNED = ["v179", "v365", "v345"]  # 3 video teratas tetap; SAMA dengan senarai dalam kod halaman shukriee.com/videobio
# "v179" kini tempat video "Kenapa Pilih Saya Jadi Dealer?" (ganti "Dealer Bukan Sekadar Penjual", 24 Dis 2026)
DIGANTI = {"v179"}  # video lama ini jika disiar semula tidak boleh menimpa penggantinya


def enabled():
    return bool(os.environ.get("R2_ACCESS_KEY_ID") and os.environ.get("R2_SECRET_ACCESS_KEY"))


def _s3():
    import boto3
    return boto3.client("s3", endpoint_url=f"https://{ACCOUNT}.r2.cloudflarestorage.com",
                        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")


def _load_feed(s3):
    try:
        o = s3.get_object(Bucket=BUCKET, Key="feed.json")
        return json.loads(o["Body"].read().decode("utf-8")).get("items", [])
    except Exception as e:
        if "NoSuchKey" in str(e) or "404" in str(e):
            return []
        raise


def _compress(src, out_mp4, out_jpg):
    subprocess.run([_ff(), "-v", "error", "-y", "-i", src, "-vf", "scale=540:-2", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "28", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out_mp4], check=True, timeout=240)
    subprocess.run([_ff(), "-v", "error", "-y", "-ss", "0.05", "-i", src, "-frames:v", "1", "-vf", "scale=540:-2",
                    "-q:v", "4", out_jpg], check=True, timeout=60)


def _has_thumb(jpg):
    """Bingkai pertama mesti thumbnail papan merah-emas (tepi bingkai dominan merah). Tiada Pillow = tidak disemak."""
    try:
        from PIL import Image
    except Exception:
        return True
    im = Image.open(jpg).convert("RGB").resize((54, 96))
    px, w, h = im.load(), 54, 96
    cnt = tot = 0
    for y in range(h):
        for x in range(w):
            if y < 10 or y > h - 8 or x < 4 or x > w - 5:
                r, g, b = px[x, y]
                tot += 1
                cnt += (r > 70 and r > 1.6 * g and r > 1.6 * b)
    return cnt / tot >= 0.6


def publish(video_path, title, caption, vid_id, ts=None):
    """Muat naik satu video + senarai terkini. Pulangkan bilangan video dalam senarai."""
    if vid_id in DIGANTI: return len(_load_feed(_s3()))
    s3 = _s3()
    with tempfile.TemporaryDirectory() as d:
        mp4, jpg = os.path.join(d, "v.mp4"), os.path.join(d, "v.jpg")
        _compress(video_path, mp4, jpg)
        if not _has_thumb(jpg):
            raise ValueError("bingkai pertama video bukan thumbnail kemas (papan merah-emas); tidak dimasukkan ke halaman")
        s3.upload_file(mp4, BUCKET, f"videos/{vid_id}.mp4", ExtraArgs={"ContentType": "video/mp4", "CacheControl": "public, max-age=31536000"})
        s3.upload_file(jpg, BUCKET, f"videos/{vid_id}.jpg", ExtraArgs={"ContentType": "image/jpeg", "CacheControl": "public, max-age=31536000"})
    items = [i for i in _load_feed(s3) if i.get("id") != vid_id]
    items.insert(0, {"id": vid_id, "title": title, "caption": caption, "video": f"videos/{vid_id}.mp4",
                     "poster": f"videos/{vid_id}.jpg", "ts": ts or datetime.datetime.utcnow().isoformat() + "Z"})
    pin = [i for p in PINNED for i in items if i.get("id") == p]
    rest = [i for i in items if i.get("id") not in PINNED]
    keep = rest[:max(MAX - len(pin), 0)]
    old = rest[len(keep):]  # video yang dikunci tidak pernah dibuang
    items = pin + keep
    s3.put_object(Bucket=BUCKET, Key="feed.json", Body=json.dumps({"max": MAX, "items": items}, ensure_ascii=False).encode("utf-8"),
                  ContentType="application/json; charset=utf-8", CacheControl="public, max-age=60")
    for o in old:  # buang yang paling lama selepas senarai dikemas kini
        for k in (o.get("video"), o.get("poster")):
            if k:
                s3.delete_object(Bucket=BUCKET, Key=k)
    return len(items)
