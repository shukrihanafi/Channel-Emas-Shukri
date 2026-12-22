"""Semakan BACA SAHAJA: platform mana yang beri data jam pengikut aktif? Hantar ringkasan ke Telegram."""
import os, json, requests, zernio

out = []
FB = "https://graph.facebook.com/v21.0"


def say(m):
    try:
        requests.post(f"https://api.telegram.org/bot{os.getenv('TELEGRAM_BOT_TOKEN')}/sendMessage",
                      data={"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "text": m[:3900]}, timeout=30)
    except Exception as e:
        print("Telegram gagal:", e)


def ring(j, n=160):
    return str(j)[:n].replace(os.getenv("IG_INSIGHTS_TOKEN", "#x#"), "***")


import ig_token
tok = ig_token.get()
iguid = os.getenv("IG_USER_ID", "").strip() or "17841404089345637"
pid = os.environ["FB_PAGE_ID"]
for metric, period in (("online_followers", "lifetime"),):
    r = requests.get(f"{FB}/{iguid}/insights", params={"metric": metric, "period": period, "access_token": tok}, timeout=30)
    j = r.json()
    vals = (j.get("data") or [{}])[0].get("values") if isinstance(j, dict) else None
    out.append(f"Instagram {metric}: {r.status_code} " + ("ADA data (%d hari)" % len(vals) if vals else "tiada · " + ring(j.get("error", j))))
    if vals:
        out.append("   bentuk: " + ring([{k: (str(x)[:150]) for k, x in vv.items()} for vv in vals], 400))
        v = next((vv.get("value") for vv in reversed(vals) if vv.get("value")), {})
        top = sorted(v.items(), key=lambda kv: -kv[1])[:3]
        out.append("   jam teratas (UTC) contoh: " + ", ".join(f"{k}j={x}" for k, x in top))
for metric in ("page_fans_online", "page_fans_online_per_day"):
    r = requests.get(f"{FB}/{pid}/insights", params={"metric": metric, "period": "day", "access_token": tok}, timeout=30)
    j = r.json()
    ok = isinstance(j, dict) and j.get("data")
    out.append(f"Facebook Page {metric}: {r.status_code} " + ("ADA data" if ok else "tiada · " + ring(j.get("error", j) if isinstance(j, dict) else j)))
acc = zernio.accounts()
ids = []
for name, a in (acc.items() if isinstance(acc, dict) else []):
    ids.append((name, a.get("_id") if isinstance(a, dict) else a))
out.append("Zernio akaun: " + ", ".join(n for n, _ in ids))
for path in ("/analytics/best-time", "/analytics/best-time-to-post", "/analytics/posting-times", "/analytics/best-times", "/analytics/audience-activity"):
    try:
        r = requests.get(f"{zernio.BASE}{path}", headers=zernio._h(), timeout=30)
        out.append(f"Zernio {path}: {r.status_code} " + ring(r.text, 120))
    except Exception as e:
        out.append(f"Zernio {path}: ralat {str(e)[:60]}")
say("Semakan jam pengikut aktif\n" + "\n".join(out))
print("\n".join(out))
