import re


LALUAN = "beliemas|pgjewel|channel|buyback|incomedealer"  # link post yang juga diberi hujung platform


def bare(text):
    """'shukriee.com/fbs' atau '/fbp' (juga '/fb' lama) kembali jadi 'shukriee.com' supaya platform lain dapat kod sendiri."""
    if not text:
        return text
    text = re.sub(rf"(?i)(shukriee\.com/(?:{LALUAN}))/(?:fb[sp]?|tl|wa|tr|yt)(?![/\w\-?])", r"\1", text)
    return re.sub(r"(?i)(shukriee\.com)/(?:fb[sp]?|tl)(?![/\w\-?])", r"\1", text)


def kapsyen_fb(text, had=1024):
    """Caption untuk MEDIA APPROVAL: hujung 'shukriee.com/fbs'. Kekal asal jika melebihi had Telegram."""
    baru = tag(text, "fbs")
    return baru if not baru or len(baru) <= had else text


def tag(text, code):
    """Tukar 'shukriee.com' kosong (tanpa laluan) dalam teks kepada 'shukriee.com/<kod>' supaya laman tahu sumber platform.
    /beliemas, /pgjewel, /channel dan /buyback turut ditanda; laluan lain dan yang sudah bertanda tidak diubah."""
    if not text or not code:
        return text
    text = bare(text)
    text = re.sub(rf"(?<![\w.@-])((?:https?://(?:www\.)?)?shukriee\.com/(?:{LALUAN}))(?![/\w\-?@]|\.\w)", rf"\1/{code}", text, flags=re.I)
    return re.sub(r"(?<![\w.@-])((?:https?://(?:www\.)?)?shukriee\.com)(?![/\w.\-?@])", rf"\1/{code}", text, flags=re.I)
