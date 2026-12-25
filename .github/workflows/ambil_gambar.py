# Semak siaran terkini channel awam (hanya ringkasan: tarikh, tajuk, cap masa, domain link)
import re, html, requests
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (compatible; PGChannelBot/1.0)"
t = S.get("https://t.me/s/pengedaremas", timeout=30).text
for blk in t.split('tgme_widget_message_wrap')[1:]:
    d = re.search(r'datetime="([\d-]+T\d\d:\d\d)', blk)
    body = re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>', blk, re.S)
    txt = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", body.group(1) if body else "")))
    L = [x for x in txt.split("\n") if x.strip()]
    dom = sorted(set(re.findall(r'href="https?://([^/"?]+)', blk)) - {"t.me"})
    harga = [x for x in L if re.search(r"999|916|Dikemaskini|1 ?Dinar|100 ?g", x, re.I)][:5]
    print("P|", d.group(1) if d else "", "|", (L[0][:60] if L else "(gambar)"), "|", " ; ".join(harga)[:220], "|", ",".join(dom))
for u in ["https://www.fauzi.my/robots.txt", "https://www.fauzi.my/harga-emas-hari-ini"]:
    r = S.get(u, timeout=30); print("W|", u, r.status_code, len(r.text))
    if u.endswith("txt"): print("\n".join("W|   " + x for x in r.text.splitlines()[:15]))
    else: print("W|  ", "PG Jewel" in r.text, sorted(set(re.findall(r"Dikemaskini[^<]{0,40}|Updated[^<]{0,40}", r.text)))[:4])
