"""Token Instagram untuk BACA STATISTIK yang tidak luput.
Token pengguna Facebook hanya sah 60 hari, tetapi token Page yang diterbitkan daripadanya TIDAK luput.
`python ig_token.py cetak` menukar secret IG_INSIGHTS_TOKEN kepada token Page, menyemak ia kekal (tiada tarikh luput) lalu menyimpannya
dalam fail ig_page.enc dalam bentuk TERSULIT (repo awam tetap selamat). Modul lain guna get()."""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import base64, hashlib, os, sys
import requests

FB = "https://graph.facebook.com/v21.0"
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ig_page.enc")


def _fernet():
    from cryptography.fernet import Fernet
    seed = os.environ["IG_INSIGHTS_TOKEN"].strip() + "|igpage"
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(seed.encode()).digest()))


def _page_from_user(user_tok):
    pid = os.environ["FB_PAGE_ID"].strip()
    r = requests.get(f"{FB}/me/accounts", params={"fields": "id,name,access_token", "access_token": user_tok}, timeout=30)
    r.raise_for_status()
    for p in r.json().get("data", []):
        if p.get("id") == pid and p.get("access_token"):
            return p["access_token"]
    raise RuntimeError("Page tidak ditemui dalam akaun token (semak FB_PAGE_ID / kebenaran)")


def _info(tok):
    d = requests.get(f"{FB}/debug_token", params={"input_token": tok, "access_token": tok}, timeout=30).json().get("data", {})
    return d


def get():
    """Token Page tersimpan jika boleh dibaca dan masih sah; jika tidak, terbit semula daripada IG_INSIGHTS_TOKEN."""
    try:
        if os.path.exists(FILE):
            t = _fernet().decrypt(open(FILE, "rb").read()).decode()
            if _info(t).get("is_valid"):
                return t
    except Exception:
        pass
    return _page_from_user(os.environ["IG_INSIGHTS_TOKEN"].strip())


def cetak():
    t = _page_from_user(os.environ["IG_INSIGHTS_TOKEN"].strip())
    d = _info(t)
    exp = d.get("expires_at")
    sc = d.get("scopes") or []
    kekal = exp in (0, None)
    ins = "instagram_manage_insights" in sc
    ok = False
    try:
        uid = os.getenv("IG_USER_ID", "").strip() or "17841404089345637"
        r = requests.get(f"{FB}/{uid}/insights", params={"metric": "reach", "period": "day", "access_token": t}, timeout=30)
        ok = r.status_code < 300
    except Exception:
        pass
    if kekal and ins and ok:
        open(FILE, "wb").write(_fernet().encrypt(t.encode()))
    msg = ("🔑 Token Instagram (statistik): %s\n• Tiada tarikh luput: %s\n• Kebenaran insights: %s\n• Uji baca reach: %s\n%s" % (
        "DISIMPAN" if (kekal and ins and ok) else "TIDAK disimpan", "ya" if kekal else "tidak (luput %s)" % exp,
        "ya" if ins else "tiada", "berjaya" if ok else "gagal",
        "Laporan analitik kini guna token kekal ini." if (kekal and ins and ok) else "Sila beritahu Claude."))
    print(msg)
    try:
        requests.post(f"https://api.telegram.org/bot{os.getenv('TELEGRAM_BOT_TOKEN')}/sendMessage",
                      data={"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "text": msg}, timeout=30)
    except Exception as e:
        print("Telegram gagal:", e)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "cetak":
    cetak()
