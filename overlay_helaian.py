"""Helaian semakan pakaian untuk video overlay.
hantar : bina helaian calon dan hantar ke DM peribadi Shukri sahaja.
guna   : baca nombor yang Shukri mahu buang (data/helaian_job.json), selebihnya diluluskan, simpan ke data/approved.json dan data/exclude.json di main.
"""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import os, sys, json, time, subprocess, requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", ""); CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")


def tg(method, files=None, **kw):
    """Cuba sehingga 5 kali: muat naik gambar besar kadang-kadang terputus."""
    data = {k: (v.read() if hasattr(v, "read") else v) for k, v in (files or {}).items()}
    for c in range(5):
        try:
            r = requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", data={"chat_id": CHAT, **kw},
                              files={k: (k + ".jpg", v) for k, v in data.items()} or None, timeout=180)
            if r.status_code == 200 or c == 4: return r
            print("cuba semula", method, r.status_code, flush=True)
        except requests.RequestException as e:
            if c == 4: raise
            print("cuba semula", method, type(e).__name__, flush=True)
        time.sleep(5 * (c + 1))


def nums(s):
    out = set()
    for p in str(s).replace(" ", "").replace("p", "").split(","):
        if not p: continue
        if "-" in p:
            a, b = p.split("-", 1); out.update(range(int(a), int(b) + 1))
        else: out.add(int(p))
    return out


def hantar():
    import overlay_auto as OA
    os.environ["EVENT_MIN"] = "0"  # 22 Dis: tapisan masa dilonggarkan; muka keluarga tetap ditapis, selebihnya disemak Shukri
    OA.prep_pool(); OA.sheet2(N=200); info = json.load(open("out/cand_info.json")); n = len(info["pages"])
    if not n: tg("sendMessage", text="Helaian semakan: tiada calon ditemui."); raise SystemExit("tiada calon")
    tg("sendMessage", text=f"Helaian semakan pakaian: {info['shown']} calon daripada {info['total']} yang layak ({info['photos']} gambar, {info['clips']} klip), dalam {n} halaman. Balas nombor yang TAK BOLEH dipakai (baju tanpa kolar, tak kemas, NAMPAK KELUARGA walaupun dari jauh atau belakang). Batch ni gambar yang dulu ditolak kerana diambil hampir masa dengan gambar keluarga, jadi semak teliti. Yang tak disebut dianggap lulus.")
    for i, f in enumerate(info["pages"], 1):
        r = tg("sendPhoto", files={"photo": open(f, "rb")}, caption=f"Halaman {i}/{n}"); print("halaman", i, r.status_code, flush=True); assert r.status_code == 200, r.text[:200]; time.sleep(1)


def push_main(files, msg):
    for _ in range(6):
        subprocess.run(["git", "add", *files]); subprocess.run(["git", "-c", "user.name=channel-bot", "-c", "user.email=bot@users.noreply.github.com", "commit", "-q", "-m", msg])
        subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"])
        if subprocess.run(["git", "push", "-q", "origin", "HEAD:main"]).returncode == 0: return True
        time.sleep(5)
    return False


def guna():
    job = json.load(open("data/helaian_job.json")); bad = nums(job.get("buang", "")); meta = json.load(open("out/cand.json"))
    unk = [b for b in bad if str(b) not in meta]
    if unk: tg("sendMessage", text=f"Nombor ini tiada dalam helaian: {sorted(unk)}. Tiada apa diubah."); raise SystemExit("nombor tak sah")
    rm = {meta[str(b)] for b in bad}; ok = {a for k, a in meta.items() if int(k) not in bad}
    apr = set(json.load(open("data/approved.json"))) if os.path.exists("data/approved.json") else set(); exa = set(json.load(open("data/exclude.json"))) if os.path.exists("data/exclude.json") else set()
    apr = (apr | ok) - rm; exa |= rm
    json.dump(sorted(apr), open("data/approved.json", "w")); json.dump(sorted(exa), open("data/exclude.json", "w"))
    if not push_main(["data/approved.json", "data/exclude.json"], "overlay: hasil semakan pakaian"): tg("sendMessage", text="Gagal simpan hasil semakan. Sila beritahu Claude."); raise SystemExit("push gagal")
    tg("sendMessage", text=f"Hasil semakan disimpan: {len(ok)} diluluskan, {len(rm)} dibuang. Jumlah visual lulus sekarang: {len(apr)}.")


if __name__ == "__main__":
    {"hantar": hantar, "guna": guna}[sys.argv[1]]()
