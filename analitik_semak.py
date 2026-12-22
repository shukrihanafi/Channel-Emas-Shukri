"""Semakan BACA SAHAJA: adakah token FB Page, Instagram dan Threads dibenarkan baca statistik (insight)? Hantar ringkasan ke Telegram. Tiada token dipaparkan."""
import json, os, requests

FB = "https://graph.facebook.com/v21.0"
TH = "https://graph.threads.net/v1.0"
out = []


def say(msg):
    try:
        requests.post(f"https://api.telegram.org/bot{os.getenv('TELEGRAM_BOT_TOKEN')}/sendMessage",
                      data={"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "text": msg[:3900]}, timeout=30)
    except Exception as e:
        print("Telegram gagal:", e)


def get(url, tok, bearer=False, **p):
    try:
        if bearer:
            r = requests.get(url, params=p, headers={"Authorization": f"Bearer {tok}"}, timeout=30)
        else:
            p["access_token"] = tok
            r = requests.get(url, params=p, timeout=30)
        j = r.json()
        if r.status_code < 300:
            return True, j
        return False, (j.get("error", {}).get("message") or r.text)[:140]
    except Exception as e:
        return False, str(e)[:120]


def mark(ok, good, bad):
    return ("✅ " + good) if ok else ("❌ " + bad)


def scopes(tok):
    try:
        d = requests.get(f"{FB}/debug_token", params={"input_token": tok, "access_token": tok}, timeout=30).json().get("data", {})
        return d.get("scopes") or [], d.get("expires_at"), d.get("is_valid")
    except Exception:
        return [], None, None


# --- Facebook Page ---
try:
    import fb
    pid = os.environ["FB_PAGE_ID"]
    pt = fb.page_token(pid, os.environ["FB_PAGE_TOKEN"])
    sc, exp, valid = scopes(pt)
    ok1, j1 = get(f"{FB}/{pid}", pt, fields="fan_count,followers_count")
    ok2, j2 = get(f"{FB}/{pid}/posts", pt, fields="id,created_time", limit=1)
    ok3, j3 = get(f"{FB}/{pid}/insights", pt, metric="page_views_total", period="day")
    out.append("FACEBOOK PAGE")
    out.append("kebenaran: read_insights=%s, pages_read_engagement=%s" % ("read_insights" in sc, "pages_read_engagement" in sc))
    out.append(mark(ok1, "bilangan pengikut: %s" % (j1.get("followers_count") or j1.get("fan_count")) if ok1 else "", "pengikut: " + str(j1)))
    out.append(mark(ok2, "boleh baca senarai siaran", "siaran: " + str(j2)))
    out.append(mark(ok3, "boleh baca insight Page", "insight Page: " + str(j3)))
except Exception as e:
    out.append("FACEBOOK PAGE: semakan gagal " + str(e)[:150])

# --- Instagram ---
try:
    import instagram as ig
    try:
        import ig_token
        t = ig_token.get() if os.getenv("IG_INSIGHTS_TOKEN") else ig._tok()
    except Exception:
        t = ig._tok()
    uid = (ig.me() or {}).get("id") if hasattr(ig, "me") else os.getenv("IG_USER_ID", "")
    sc, exp, valid = scopes(t)
    out.append("\nINSTAGRAM")
    out.append("kebenaran: instagram_manage_insights=%s" % ("instagram_manage_insights" in sc or "instagram_business_manage_insights" in sc))
    for host in ("https://graph.facebook.com/v21.0", "https://graph.instagram.com/v21.0"):
        ok1, j1 = get(f"{host}/{uid}", t, fields="followers_count,media_count")
        if ok1:
            break
    ok2, j2 = get(f"{host}/{uid}/media", t, fields="id,like_count,comments_count", limit=1)
    ok3, j3 = get(f"{host}/{uid}/insights", t, metric="reach", period="day")
    out.append(mark(ok1, "pengikut: %s" % j1.get("followers_count") if ok1 else "", "pengikut: " + str(j1)))
    out.append(mark(ok2, "boleh baca siaran + like", "siaran: " + str(j2)))
    out.append(mark(ok3, "boleh baca insight (reach)", "insight: " + str(j3)))
except Exception as e:
    out.append("\nINSTAGRAM: semakan gagal " + str(e)[:150])

# --- Threads ---
try:
    import threads
    st = json.load(open("data/state.json")).get("relay", {}) if os.path.exists("data/state.json") else {}
    full = json.load(open("data/state.json")) if os.path.exists("data/state.json") else {}
    tok = threads.token(full)
    out.append("\nTHREADS")
    ok1, j1 = get(f"{TH}/me", tok, bearer=True, fields="id,username")
    out.append(mark(ok1, "akaun @%s" % j1.get("username") if ok1 else "", "akaun: " + str(j1)))
    if ok1:
        ok2, j2 = get(f"{TH}/me/threads_insights", tok, bearer=True, metric="views,followers_count")
        out.append(mark(ok2, "boleh baca insight (views, pengikut)", "insight: " + str(j2)))
        ok3, j3 = get(f"{TH}/me/threads", tok, bearer=True, fields="id", limit=1)
        out.append(mark(ok3, "boleh baca senarai siaran", "siaran: " + str(j3)))
except Exception as e:
    out.append("\nTHREADS: semakan gagal " + str(e)[:150])

msg = "📊 Semakan akses statistik (baca sahaja)\n\n" + "\n".join(out)
print(msg)
say(msg)
