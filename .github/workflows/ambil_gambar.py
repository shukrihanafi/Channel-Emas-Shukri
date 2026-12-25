import re, requests, html
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (compatible; PGChannelBot/1.0)"
r = S.get("https://pg2u.my/syarifjamil", timeout=30)
raw = r.text
t = re.sub(r"<(script|style).*?</\1>", " ", raw, flags=re.S)
t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
t = re.sub(r"\S+@\S+|\+?6?01[\d\- ]{7,}", "[x]", t)
print("W|", r.status_code, len(raw))
i = t.find("Harga Emas"); print("W|", t[i if i>0 else 0:][:2500])
print("W| RM:", re.findall(r"RM\s*[\d,]{3,}", t)[:30])
print("W| frame:", re.findall(r'<i?frame[^>]*src="([^"]+)"', raw)[:5])
print("W| url:", sorted(set(u.split("?")[0] for u in re.findall(r'(?:fetch|axios\.get|url\s*:)\s*\(?\s*[\'"]([^\'"]+)', raw)))[:10])
