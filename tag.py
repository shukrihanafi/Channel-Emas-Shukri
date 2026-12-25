import re


def tag(text, code):
    """Tukar 'shukriee.com' di hujung teks (baris terakhir sahaja) kepada 'shukriee.com/<kod>' supaya laman tahu sumber. Teks lain tidak diubah."""
    if not text or not code:
        return text
    return re.sub(r"(?<![/\w.])shukriee\.com(\s*)$", rf"shukriee.com/{code}\1", text)
