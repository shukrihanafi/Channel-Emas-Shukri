"""Hantar senarai video TikTok yang belum ada jenis ke kumpulan MEDIA APPROVAL (nombor tetap, tertua dahulu, ada pautan).
python hantar_senarai.py bina   -> hanya bina data/senarai_tiktok.json (tiada hantaran)
python hantar_senarai.py hantar [N] -> hantar mesej ke kumpulan video (N terbaru sahaja, nombor kekal sama)"""
import html, json, os, sys
import requests

PETA = "data/senarai_tiktok.json"


def bina():
    st = json.load(open("laporan_state.json"))
    pool, tp = st["pool"], st["tpool"]
    rows = sorted((v[2], k) for k, v in tp.items() if k.startswith("TikTok|") and k not in pool)
    peta = {str(i): k for i, (_, k) in enumerate(rows, 1)}
    json.dump(peta, open(PETA, "w"), ensure_ascii=False, indent=0)
    return st, peta


def baris(n, v):
    url = (v[4] if len(v) > 4 else "").split("?")[0]
    cap = html.escape(" ".join((v[3] or "").split())[:55])
    pet = f"{v[2][8:10]}/{v[2][5:7]}"
    return f"<b>{n}.</b> {pet} · {v[1]} views · {cap}" + (f' · <a href="{html.escape(url)}">buka</a>' if url else "")


if __name__ == "__main__":
    mod = sys.argv[1] if len(sys.argv) > 1 else "bina"
    st, peta = bina() if mod == "bina" else (json.load(open("laporan_state.json")), json.load(open(PETA)))
    N = int(sys.argv[2]) if len(sys.argv) > 2 else len(peta)
    ls = [baris(n, st["tpool"][k]) for n, k in list(peta.items())[-N:] if k in st["tpool"]]
    print(len(ls), "video")
    if mod != "hantar":
        sys.exit()
    T = os.environ["TELEGRAM_BOT_TOKEN"]
    cid = json.load(open("data/state.json"))["relay"]["video_chat"]
    msgs, cur = [], ""
    for l in ls:
        if len(cur) + len(l) > 3600:
            msgs.append(cur)
            cur = ""
        cur += l + "\n\n"
    msgs.append(cur)
    kepala = ("🏷 <b>SEMAK JENIS VIDEO TIKTOK</b>\nLihat setiap video guna pautan, kemudian balas di chat Claude dengan nombor dan kod, "
              "contoh: <code>1 v</code>, <code>2 m</code>, <code>3 o</code>\n"
              "v = voice over · m = muka · o = overlay · 3 = 3D · k = kartun · c = carousel\n"
              f"Biar kosong kalau tak pasti. Cukup {len(ls)} video terbaru ini sahaja (nombor {list(peta)[-len(ls)]} hingga {list(peta)[-1]}). Senarai panjang tadi boleh diabaikan.")
    for i, m in enumerate([kepala] + msgs):
        r = requests.post(f"https://api.telegram.org/bot{T}/sendMessage",
                          data={"chat_id": cid, "text": m, "parse_mode": "HTML", "disable_web_page_preview": "true"}, timeout=60)
        print(i, r.status_code, r.text[:80] if r.status_code != 200 else "")
