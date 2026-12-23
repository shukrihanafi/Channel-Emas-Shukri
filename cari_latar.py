"""Kumpul calon latar STOK AWAM (Mixkit, lesen percuma komersial) untuk mesej bergambar. Tiada fail peribadi."""
import os, re, subprocess, requests
import overlay_render as R

TAG = ["gold", "money", "coins", "finance", "bank", "business", "savings", "shopping", "calculator", "clock", "time", "city", "house", "car", "office", "plant",
       "sky", "sunset", "sunrise", "nature", "mountain", "rain", "ocean", "road", "night", "coffee", "book", "writing", "keyboard", "phone", "market", "jewelry",
       "wallet", "education", "school", "travel", "airplane", "train", "kitchen", "garden", "forest", "river", "clouds", "light", "technology", "construction"]
TOLAK = re.compile(r"pig|woman|women|\bman\b|-man-|men-|girl|boy|people|person|couple|bikini|beach|swim|pool|wine|beer|drink|alcohol|bar-|casino|poker|bet|dice|card|church|cross|christmas|halloween|"
                   r"dog|cat-|model|dance|party|kiss|body|yoga|gym|pork|bacon|skull|blood|gun|smok|cigar|bitcoin|crypto|santa|easter|buddha|temple|statue")
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36", "Accept": "text/html,*/*", "Accept-Language": "en-US,en;q=0.9"}
os.makedirs("out/calon", exist_ok=True); os.makedirs("w", exist_ok=True)
ids = {}
for tag in TAG:
    for pg in (1, 2):
        try:
            r = requests.get(f"https://mixkit.co/free-stock-video/{tag}/" + (f"?page={pg}" if pg > 1 else ""), headers=H, timeout=40); t = r.text
        except Exception as e: print("halaman gagal", tag, str(e)[:100]); continue
        if tag == TAG[0]: print("halaman", r.status_code, len(t), re.findall(r'href="([^"]*free-stock-video/[^"]*)"', t)[:4])
        n = 0
        for slug, i in re.findall(r"/free-stock-video/([a-z0-9-]+)-(\d+)/", t):
            if i not in ids and not TOLAK.search(slug + "-") and n < 6: ids[i] = tag; n += 1
print("calon id", len(ids))
det = R.face_detector(); ok = 0
for i, tag in ids.items():
    p, j = "w/s.mp4", f"out/calon/{tag}_{i}.jpg"
    try:
        for q in (720, 1080, 360):
            r = requests.get(f"https://assets.mixkit.co/videos/{i}/{i}-{q}.mp4", headers=H, timeout=60)
            if r.status_code == 200: break
        if r.status_code != 200: continue
        open(p, "wb").write(r.content)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.2", "-i", p, "-frames:v", "1", "-vf", "scale=1080:1440:force_original_aspect_ratio=increase,crop=1080:1440", "-q:v", "4", j], check=True)
        if R.face_spans(p, 0, 3.0, det, 0.6) or R.has_text(p, 3.0): os.remove(j); continue
        ok += 1
    except Exception as e: print("gagal", i, str(e)[:60])
print("lulus", ok)
