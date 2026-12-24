"""Ganti / tambah satu video di shukriee.com/videobio. Fail video disulitkan (kunci.py) kerana repo ini terbuka.
Guna (dalam GitHub Actions): python halaman_ganti.py <folder berisi video.enc dan job.json>.
Video yang diganti dikeluarkan dari senarai sahaja; failnya TIDAK dipadam."""
import json, os, sys, tempfile
import domain, kunci

folder = sys.argv[1]
job = json.load(open(os.path.join(folder, "job.json"), encoding="utf-8"))
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "v.mp4")
    with open(p, "wb") as f: f.write(kunci.buka(open(os.path.join(folder, "video.enc"), "rb").read()))
    domain.publish(p, job["title"], job["caption"], job["id"])
s3 = domain._s3()
items = [i for i in domain._load_feed(s3) if i.get("id") != job.get("ganti")]
s3.put_object(Bucket=domain.BUCKET, Key="feed.json", Body=json.dumps({"max": domain.MAX, "items": items}, ensure_ascii=False).encode("utf-8"),
              ContentType="application/json; charset=utf-8", CacheControl="public, max-age=60")
print("jumlah video:", len(items))
for n, i in enumerate(items[:4], 1): print(n, i.get("id"), i.get("title"))
