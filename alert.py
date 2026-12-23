"""Alert komen baharu (FB, Instagram, Threads, TikTok, YouTube) dan mesej TikTok ke chat peribadi Shukri di Telegram.
Repo ini AWAM: jangan sekali-kali cetak kandungan, nama atau pautan dalam log; simpan cap (hash) dan kiraan sahaja."""
import datetime, hashlib, html, json, os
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
    uid = instagram.me()["id"]
    j = get(f"{F}/{uid}/media", {"access_token": tok, "fields": "id,comments_count,permalink", "limit": 30})
    out = []
    for p in j.get("data", []):
        if not p.get("comments_count"):
            continue
        k = get(f"{F}/{p['id']}/comments", {"access_token": tok, "limit": 25, "fields": "id,username,text,replies{id,username,text}"})
        for c in k.get("data", []):
            for x in [c] + (c.get("replies") or {}).get("data", []):
                if (x.get("username") or "").lower() not in MILIK:
                    out.append((cap("ig", x["id"]), blok("Komen Instagram", x.get("username"), x.get("text"), p.get("permalink"))))
    return out


def s_threads():
    st = json.load(open("data/state.json")) if os.path.exists("data/state.json") else {}
    h = {"Authorization": "Bearer " + threads.token(st)}
    out = []
    for p in get(f"{TH}/me/threads", {"fields": "id,permalink", "limit": 15}, h).get("data", []):
        for c in get(f"{TH}/{p['id']}/replies", {"fields": "id,username,text,permalink"}, h).get("data", []):
            if (c.get("username") or "").lower() not in MILIK:
                out.append((cap("th", c["id"]), blok("Balasan Threads", c.get("username"), c.get("text"), c.get("permalink") or p.get("permalink"))))
    return out


def s_komen_zernio(st):
    """TikTok dan YouTube: Zernio beri kiraan komen setiap video; alert bila kiraan naik."""
    lama = st.setdefault("kira", {})
    out = []
    for p in get(f"{ZN}/inbox/comments", {"limit": 50}, zernio._h()).get("data", []):
        k = cap("z", p.get("platform"), p.get("id"))
        n = int(p.get("commentCount") or 0)
        if n > lama.get(k, 0):
            app = {"tiktok": "TikTok", "youtube": "YouTube"}.get(p.get("platform"), str(p.get("platform")))
            out.append((cap(k, n), blok(f"Komen {app} (+{n - lama.get(k, 0)})", None, "Video: " + str(p.get("content") or "")[:80], p.get("permalink"))))
        lama[k] = n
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
    data["chat_id"] = os.environ["TELEGRAM_CHAT_ID"]
    try:
        r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}", data=data, timeout=40)
        return r.json().get("result") if r.status_code < 300 else None
    except requests.RequestException:
        return None


def mesej_alert(senarai):
    """Teks mesej alert yang dipin."""
    masa = datetime.datetime.now(MYT).strftime("%d/%m, %I:%M %p")
    L = [f"🔔 <b>ALERT KOMEN</b> · {masa}", "━━━━━━━━━━━━━━"]
    if not senarai:
        L.append("Belum ada komen baharu.")
    for i, t in enumerate(senarai[:10], 1):
        L += [f"{i}. {t}", ""]
    if len(senarai) > 10:
        L.append(f"…dan {len(senarai) - 10} lagi. Sila semak aplikasi.")
    return "\n".join(L).strip()


def pin_baru(st, teks):
    """Hantar alert baharu dan pin; pin lama dilepaskan (mesejnya kekal dalam chat)."""
    r = tg("sendMessage", text=teks, parse_mode="HTML", disable_web_page_preview="true")
    if not r:
        return False
    tg("pinChatMessage", message_id=r["message_id"], disable_notification="true")
    if st.get("pin"):
        tg("unpinChatMessage", message_id=st["pin"])
    st["pin"] = r["message_id"]
    return True


def susun_pin(st):
    """Telegram menyusun pin ikut masa dihantar. Alert mesti paling bawah: jadual, laporan, alert."""
    lain = []
    for fail, kunci in (("laporan_state.json", ("msg_id",)), ("data/state.json", ("pin_jadual", "mid"))):
        try:
            d = json.load(open(fail))
            for k in kunci:
                d = d[k]
            lain.append(int(d))
        except Exception:
            pass
    lama = st.get("pin")
    if not lama or not lain or max(lain) < lama:
        return
    r = tg("copyMessage", from_chat_id=os.environ["TELEGRAM_CHAT_ID"], message_id=lama, disable_notification="true")
    if not r:
        return
    tg("pinChatMessage", message_id=r["message_id"], disable_notification="true")
    if not tg("deleteMessage", message_id=lama):
        tg("unpinChatMessage", message_id=lama)
    st["pin"] = r["message_id"]
    print("pin disusun semula")


def jalan():
    try:
        st = json.load(open(SF))
    except FileNotFoundError:
        st = {}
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
        if pin_baru(st, mesej_alert([t for _, _, t in semua])):
            lihat += [k for _, k, _ in semua]
        else:
            st["kira"] = kira_lama  # cuba semula pusingan depan
            print("hantar gagal")
    elif not st.get("pin"):
        print("pin pertama", pin_baru(st, mesej_alert([])))
    susun_pin(st)
    del lihat[:-3000]
    json.dump(st, open(SF, "w"), separators=(",", ":"))


if __name__ == "__main__":
    jalan()
