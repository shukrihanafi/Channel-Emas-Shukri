import re, requests, html
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (compatible; PGChannelBot/1.0)"
for u in ["https://pg2u.my/robots.txt", "https://pg2u.my/"]:
    try:
        r = S.get(u, timeout=30)
        t = re.sub(r"<(script|style).*?</\1>", " ", r.text, flags=re.S)
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
        t = re.sub(r"\S+@\S+|\+?6?01[\d\- ]{7,}", "[x]", t)
        print("W|", u, r.status_code, r.url, len(r.text))
        print("W|", t[:1500] if u.endswith("txt") else t[:2500])
        if not u.endswith("txt"):
            print("W| links", sorted(set(re.findall(r'href="(https?://pg2u\.my/[^"#?]*(?:harga|price|emas|jewel)[^"#?]*)"', r.text)))[:12])
    except Exception as e:
        print("W|", u, type(e).__name__)
