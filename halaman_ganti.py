"""Ganti / tambah satu video di shukriee.com/videobio. Fail video disulitkan (kunci.py) kerana repo ini terbuka.
Guna (dalam GitHub Actions): python halaman_ganti.py <folder berisi video.enc dan job.json>.
Video yang diganti dikeluarkan dari senarai sahaja; failnya TIDAK dipadam."""
import json, os, sys, tempfile
import domain, kunci

def simpan(s3, items):
    s3.put_object(Bucket=domain.BUCKET, Key="feed.json", Body=json.dumps({"max": domain.MAX, "items": items}, ensure_ascii=False).encode("utf-8"),
                  ContentType="application/json; charset=utf-8", CacheControl="public, max-age=60")


def papar(tajuk, items):
    print(tajuk, len(items))
    for n, i in enumerate(items[:5], 1): print(n, i.get("id"), i.get("title"))


folder = sys.argv[1]
if folder == "susun":  # susun semula ikut video yang dikunci (domain.PINNED), tiada muat naik
    s3 = domain._s3(); items = domain._load_feed(s3); papar("SEBELUM", items)
    atas = [i for p in domain.PINNED for i in items if i.get("id") == p]
    if len(atas) != len(domain.PINNED): raise SystemExit("video yang dikunci tidak lengkap dalam senarai; tidak diubah")
    simpan(s3, atas + [i for i in items if i.get("id") not in domain.PINNED])
    papar("SELEPAS", domain._load_feed(s3)); raise SystemExit
job = json.load(open(os.path.join(folder, "job.json"), encoding="utf-8"))
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "v.mp4")
    with open(p, "wb") as f: f.write(kunci.buka(open(os.path.join(folder, "video.enc"), "rb").read()))
    domain.publish(p, job["title"], job["caption"], job["id"])
s3 = domain._s3()
items = [i for i in domain._load_feed(s3) if i.get("id") != job.get("ganti")]
simpan(s3, items); papar("SELEPAS", items)
