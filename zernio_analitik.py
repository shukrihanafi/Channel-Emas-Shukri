"""Semakan BACA SAHAJA: adakah akaun Zernio (TikTok, YouTube) boleh tarik statistik? Hantar ringkasan ke Telegram."""
import os, requests, zernio

out = []


def say(m):
    try:
        requests.post(f"https://api.telegram.org/bot{os.getenv('TELEGRAM_BOT_TOKEN')}/sendMessage",
                      data={"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "text": m[:3900]}, timeout=30)
    except Exception as e:
        print("Telegram gagal:", e)


def g(path, **p):
    try:
        r = requests.get(f"{zernio.BASE}{path}", headers=zernio._h(), params=p, timeout=45)
        try:
            j = r.json()
        except Exception:
            j = r.text[:200]
        return r.status_code, j
    except Exception as e:
        return 0, str(e)[:150]


acc = zernio.accounts()
out.append("Akaun disambung: " + ", ".join(sorted(acc)))
s, j = g("/analytics", limit=5, sortBy="date", order="desc")
out.append(f"/analytics -> {s}")
if isinstance(j, dict):
    out.append("  has_analytics_access: %s" % j.get("hasAnalyticsAccess", j.get("has_analytics_access")))
    posts = j.get("posts") or j.get("data") or []
    out.append("  siaran dipulangkan: %d" % len(posts))
    for p in posts[:5]:
        a = p.get("analytics") or {}
        out.append("  - %s | %s | views=%s likes=%s komen=%s" % ((p.get("platform") or p.get("platforms") or "?"), (p.get("content") or "")[:30].replace("\n", " "),
                   a.get("views") or a.get("impressions"), a.get("likes"), a.get("comments")))
    if not posts:
        out.append("  jawapan: " + str(j)[:300])
else:
    out.append("  " + str(j)[:300])
for name, i in acc.items():
    s2, j2 = g("/accounts/follower-stats", accountIds=i)
    out.append(f"pengikut {name} -> {s2}: {str(j2)[:200]}")
msg = "📊 Semakan statistik Zernio (baca sahaja)\n\n" + "\n".join(out)
print(msg)
say(msg)
