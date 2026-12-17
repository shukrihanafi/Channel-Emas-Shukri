"""Ujian: isi halaman videobio dengan video terkini yang sudah diposting (baca rekod bot sahaja, tidak ubah apa-apa)."""
import json, os, sys, time, requests
import domain

N = int(sys.argv[1]) if len(sys.argv) > 1 else 30
t = os.environ["TELEGRAM_BOT_TOKEN"]


def G(u, **k):
    for i in range(5):
        try:
            return requests.get(u, timeout=(10, 120), **k)
        except Exception as e:
            print("retry", i, type(e).__name__); time.sleep(4)
    raise SystemExit("gagal")


vids = json.load(open("data/state.json"))["relay"]["vids"]
RC = {336, 340, 341, 345, 348, 354, 365}  # kapsyen ringkas (video guna semula), tambah untuk cukup 20
c = [(int(k), v) for k, v in vids.items() if v.get("fid") and v.get("delivered") and v.get("title")
     and (fs := (v.get("fsize") or 0)) <= 20_000_000
     and ((not v.get("rc_only") and len(v.get("capf") or "") > 200) or int(k) in RC)]
c.sort(reverse=True)
c = c[:N]
print(len(c), "video dipilih")
for k, v in reversed(c):  # paling lama dahulu supaya yang terbaru di atas
    r = G(f"https://api.telegram.org/bot{t}/getFile", params={"file_id": v["fid"]}).json()
    if not r.get("ok"):
        print(k, "gagal getFile", r.get("description")); continue
    d = G(f"https://api.telegram.org/file/bot{t}/{r['result']['file_path']}")
    p = f"/tmp/v{k}.mp4"; open(p, "wb").write(d.content)
    n = domain.publish(p, v["title"], v["capf"], f"v{k}", ts=v.get("done_at"))
    print(k, v["title"], "->", n, "dalam senarai")
