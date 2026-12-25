import re, requests, html
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (compatible; PGChannelBot/1.0)"
t = S.get("https://t.me/s/kenaliemas", timeout=30).text
for blk in t.split('tgme_widget_message_wrap')[1:]:
    d = re.search(r'datetime="([\d-]+T\d\d:\d\d)', blk); i = re.search(r'data-post="kenaliemas/(\d+)"', blk)
    if not d or d.group(1) < "2026-12-25T03:00": continue
    b = re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>', blk, re.S)
    txt = html.unescape(re.sub(r"<[^>]+>", " ", b.group(1) if b else ""))
    print("P|", i.group(1), d.group(1)[11:], "video" if "message_video" in blk else "foto" if "photo_wrap" in blk else "teks", "|", txt[:60])
