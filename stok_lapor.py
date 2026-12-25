"""Laporan stok selepas analisis album: berapa gambar/video baharu masuk dan boleh dipakai dalam video overlay.
Hanya JUMLAH dihantar/dicetak (log GitHub terbuka): tiada nama fail, pautan atau gambar."""
import json, os, requests
import overlay_auto as OA, overlay_lib as LB, kumpulan


def boleh(r):
    """Ada babak muka pemilik tanpa orang lain dekat (video: sekurang-kurangnya 2.5 saat berterusan)."""
    n, shu = 0, False
    for f in r["tl"]:
        d = OA._rule(f)
        if d["bad"]:
            n, shu = 0, False
            continue
        n, shu = n + 1, shu or d["shu"]
        if shu and (r["kind"] == "p" or n >= 5):
            return True
    return False


def main():
    lama = set(json.load(open("/tmp/lama.json")))
    raw = json.load(open("out/poolraw.json")) if os.path.exists("out/poolraw.json") else {}
    baru = [r for k, r in raw.items() if k not in lama]
    try:
        sebelum = json.load(open("/tmp/stok.json"))["broll"]
    except Exception:
        sebelum = None
    broll = len(LB.fail_baru())
    if not broll and sebelum:  # folder tak dapat dibaca kali ini: kekalkan kiraan lama
        broll = sebelum
    json.dump({"broll": broll}, open("out/stok.json", "w"))
    manual = os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
    if not (baru or manual or (sebelum is not None and broll != sebelum)):
        return
    baris = ["📸 STOK VIDEO OVERLAY"]
    for kind, nama in (("p", "Gambar"), ("v", "Video")):
        b = [r for r in baru if r["kind"] == kind]
        ok = sum(boleh(r) for r in b)
        baris.append(f"{nama} baharu dari album: {len(b)} (boleh dipakai {ok}, ditapis {len(b) - ok})")
    tambah = f" (+{broll - sebelum})" if sebelum is not None and broll > sebelum else ""
    baris.append(f"Fail tambahan dalam folder B-roll: {broll}{tambah}")
    baris.append(f"Jumlah stok album yang boleh dipakai: {sum(boleh(r) for r in raw.values())}")
    baris.append("\nDitapis = muka anda tak jelas, ada orang lain dekat, gelap/kabur atau ada tulisan. Stok boleh dipakai akan digilirkan mulai pratonton seterusnya (sekitar 9:05 malam atau 11:45 malam).")
    r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
                      data={"chat_id": kumpulan.chat(), "text": "\n".join(baris)}, timeout=60)
    print("laporan stok dihantar:", r.status_code)


main()
