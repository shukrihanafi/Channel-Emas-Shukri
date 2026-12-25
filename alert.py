"""Alert komen baharu (FB, Instagram, Threads, TikTok, YouTube) dan mesej TikTok ke chat peribadi Shukri di Telegram.
Repo ini AWAM: jangan sekali-kali cetak kandungan, nama atau pautan dalam log; simpan cap (hash) dan kiraan sahaja."""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import datetime, hashlib, html, json, os
from urllib.parse import quote
import requests
import fb, instagram, threads, zernio

MYT = datetime.timezone(datetime.timedelta(hours=8))
SF = "data/alert_state.json"
F = "https://graph.facebook.com/v21.0"
TH = "https://graph.threads.net/v1.0"
ZN = "https://zernio.com/api/v1"
MILIK = ("shukrieepg",)  # balasan sendiri tidak dialertkan


def cap(*x):
    return hashlib.sha256("|".join(map(str, x)).encode()).hexdigest()[:16]


def get(url, params=None, headers=None):
    r = requests.get(url, params=params, headers=headers, timeout=40)
    if r.status_code >= 300:
        raise RuntimeError(f"status {r.status_code}")  # tanpa isi respons
    return r.json()


def blok(app, nama, teks, url):
    t = " ".join((teks or "").split())
    t = t[:200] + ("…" if len(t) > 200 else "")
    s = f"<b>{app}</b>"
    if nama:
        s += f"\n👤 {html.escape(str(nama))}"
    if t:
        s += f"\n💬 {html.escape(t)}"
    if url:
        s += f"\n👉 <a href=\"{html.escape(url)}\">Buka dan balas</a>"
    return s


# Setiap sumber pulangkan senarai (kunci, teks_alert). Kunci baharu = alert.
def s_fb():
    pid = os.environ["FB_PAGE_ID"]
    tok = fb.page_token(pid, os.environ["FB_PAGE_TOKEN"])
    j = get(f"{F}/{pid}/published_posts", {"access_token": tok, "limit": 30,
            "fields": "permalink_url,comments.filter(stream).order(reverse_chronological).limit(15){id,from,message,permalink_url}"})
    out = []
    for p in j.get("data", []):
        for c in (p.get("comments") or {}).get("data", []):
            dari = c.get("from") or {}
            if str(dari.get("id")) != str(pid):
                out.append((cap("fb", c["id"]), blok("Komen Facebook", dari.get("name"), c.get("message"), c.get("permalink_url") or p.get("permalink_url"))))
    return out


def s_ig():
    tok = os.environ["IG_TOKEN"].strip()
    saya = instagram.me()
    uid, milik = saya["id"], MILIK + (str(saya.get("username") or "").lower(),)
    j = get(f"{F}/{uid}/media", {"access_token": tok, "fields": "id,comments_count,permalink", "limit": 30})
    out = []
    for p in j.get("data", []):
        if not p.get("comments_count"):
            continue
        k = get(f"{F}/{p['id']}/comments", {"access_token": tok, "limit": 25, "fields": "id,username,text,replies{id,username,text}"})
        for c in k.get("data", []):
            for x in [c] + (c.get("replies") or {}).get("data", []):
                if (x.get("username") or "").lower() not in milik:
                    out.append((cap("ig", x["id"]), blok("Komen Instagram", x.get("username"), x.get("text"), p.get("permalink"))))
    return out


def s_threads():
    st = json.load(open("data/state.json")) if os.path.exists("data/state.json") else {}
    h = {"Authorization": "Bearer " + threads.token(st)}
    milik = MILIK + (str(get(f"{TH}/me", {"fields": "username"}, h).get("username") or "").lower(),)
    out = []
    for p in get(f"{TH}/me/threads", {"fields": "id,permalink", "limit": 15}, h).get("data", []):
        for c in get(f"{TH}/{p['id']}/replies", {"fields": "id,username,text,permalink"}, h).get("data", []):
            if (c.get("username") or "").lower() not in milik:
                out.append((cap("th", c["id"]), blok("Balasan Threads", c.get("username"), c.get("text"), c.get("permalink") or p.get("permalink"))))
    return out


def komen_zernio(p):
    """Semua komen dan balasan pada satu video (TikTok / YouTube)."""
    j = get(f"{ZN}/inbox/comments/{quote(str(p.get('id')), safe='')}", {"accountId": p.get("accountId"), "limit": 100}, zernio._h())
    semua, baki = [], list(j.get("comments") or [])
    while baki:
        c = baki.pop()
        semua.append(c)
        baki += c.get("replies") or []
    return sorted(semua, key=lambda c: str(c.get("createdTime") or ""))


def sendiri(c):
    dari = c.get("from") or {}
    return bool(dari.get("isOwner")) or str(dari.get("username") or "").lstrip("@").lower() in MILIK


def s_komen_zernio(st):
    """TikTok dan YouTube. Kiraan komen Zernio termasuk balasan Shukri sendiri, jadi bila kiraan naik, baca komen
    itu satu per satu: alert hanya komen orang lain yang belum pernah dilihat."""
    lama = st.setdefault("kira", {})
    dilihat = st.setdefault("kid", {})   # video -> cap ID komen yang sudah dilihat
    gagal = st.setdefault("kgagal", {})
    out, semai = [], 0
    for p in get(f"{ZN}/inbox/comments", {"limit": 50}, zernio._h()).get("data", []):
        k = cap("z", p.get("platform"), p.get("id"))
        n = int(p.get("commentCount") or 0)
        naik = n - lama.get(k, 0)
        app = {"tiktok": "TikTok", "youtube": "YouTube"}.get(p.get("platform"), str(p.get("platform")))
        if naik <= 0:
            lama[k] = n
            if n and k not in dilihat and semai < 5:  # rekod komen sedia ada (tiada alert)
                semai += 1
                try:
                    semua = komen_zernio(p)
                    dilihat[k] = [cap(c.get("id")) for c in semua]
                    print("semai", app, "kiraan", n, "dibaca", len(semua), "sendiri", sum(map(sendiri, semua)))
                except Exception as e:
                    print("semai gagal", app, type(e).__name__, str(e)[:20] if isinstance(e, RuntimeError) else "")
            continue
        try:
            semua = komen_zernio(p)
            sudah = dilihat.get(k)
            baru = [c for c in semua if cap(c.get("id")) not in sudah] if sudah is not None else semua[-naik:]
            if not baru:
                raise ValueError("komen belum muncul")
        except Exception as e:  # cuba lagi pusingan depan; selepas 3 kali, beritahu juga supaya komen tidak hilang
            gagal[k] = gagal.get(k, 0) + 1
            print("komen", app, "belum dapat dibaca", type(e).__name__, str(e)[:20] if isinstance(e, RuntimeError) else "")
            if gagal[k] >= 3:
                if not isinstance(e, ValueError):
                    out.append((cap(k, n), blok(f"Komen {app} (+{naik})", None, "Video: " + str(p.get("content") or "")[:80], p.get("permalink"))))
                lama[k] = n
                gagal.pop(k)
            continue
        gagal.pop(k, None)
        lama[k] = n
        dilihat[k] = [cap(c.get("id")) for c in semua]
        print("komen", app, "baharu", len(baru), "sendiri", sum(map(sendiri, baru)))
        for c in baru:
            if not sendiri(c):
                dari = c.get("from") or {}
                out.append((cap("zc", c.get("id")), blok(f"Komen {app}", dari.get("name") or dari.get("username"), c.get("message"), p.get("permalink"))))
    return out


def s_mesej_zernio():
    out = []
    for c in get(f"{ZN}/inbox/conversations", {"limit": 30}, zernio._h()).get("data", []):
        if not c.get("unreadCount"):
            continue
        m = c.get("lastMessage")
        m = m.get("text") or m.get("message") if isinstance(m, dict) else m
        out.append((cap("dm", c.get("id"), c.get("updatedTime") or c.get("updatedAt")),
                    blok("Mesej TikTok", c.get("participantName") or c.get("participantUsername"), m, c.get("url"))))
    return out


def tg(method, **data):
    data["chat_id"] = kumpulan.chat()
    try:
        r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}", data=data, timeout=40)
        return r.json().get("result") if r.status_code < 300 else None
    except requests.RequestException:
        return None


def mesej_alert(senarai):
    """Teks mesej alert."""
    masa = datetime.datetime.now(MYT).strftime("%d/%m, %I:%M %p")
    L = [f"🔔 <b>ALERT KOMEN</b> · {masa}", "━━━━━━━━━━━━━━"]
    if not senarai:
        L.append("Belum ada komen baharu.")
    for i, t in enumerate(senarai[:10], 1):
        L += [f"{i}. {t}", ""]
    if len(senarai) > 10:
        L.append(f"…dan {len(senarai) - 10} lagi. Sila semak aplikasi.")
    return "\n".join(L).strip()


def hantar(teks):
    """Hantar alert komen baharu. Tidak dipin (Shukri: pin hanya jadual auto push dan laporan sosmed)."""
    return bool(tg("sendMessage", text=teks, parse_mode="HTML", disable_web_page_preview="true"))


def jalan():
    try:
        st = json.load(open(SF))
    except FileNotFoundError:
        st = {}
    grp = kumpulan.kumpulan()
    if grp and st.get("chat") != grp:  # alert dipindah ke kumpulan: guna ID salinan di situ
        st["pin"] = kumpulan._baca(kumpulan.SF).get("relay", {}).get("pindah", {}).get("alert"); st["chat"] = grp
    if st.get("pin") and tg("unpinChatMessage", message_id=st["pin"]):  # lepaskan pin alert lama
        st.pop("pin")
    lihat = st.setdefault("lihat", [])
    asas = st.setdefault("asas", [])
    ada = set(lihat)
    kira_lama = dict(st.get("kira", {}))
    semua = []  # (sumber, kunci, teks)
    sumber = {"fb": s_fb, "ig": s_ig, "threads": s_threads, "komen": lambda: s_komen_zernio(st), "mesej": s_mesej_zernio}
    for nama, f in sumber.items():
        try:
            item = f()
        except Exception as e:
            print(nama, "ralat", type(e).__name__, str(e)[:20] if isinstance(e, RuntimeError) else "")
            continue
        baru = [(k, t) for k, t in item if k not in ada]
        print(nama, "dibaca", len(item), "baharu", len(baru))
        if nama not in asas:  # kali pertama: rekod sahaja, jangan hantar yang lama
            asas.append(nama)
            lihat += [k for k, _ in baru]
            continue
        semua += [(nama, k, t) for k, t in baru]
    if semua:
        if hantar(mesej_alert([t for _, _, t in semua])):
            lihat += [k for _, k, _ in semua]
        else:
            st["kira"] = kira_lama  # cuba semula pusingan depan
            print("hantar gagal")
    del lihat[:-3000]
    json.dump(st, open(SF, "w"), separators=(",", ":"))


if __name__ == "__main__":
    jalan()
