import re


def tag(text, code):
    """Tukar 'shukriee.com' kosong (tanpa laluan) dalam teks kepada 'shukriee.com/<kod>' supaya laman tahu sumber platform.
    Pautan berlaluan seperti shukriee.com/beliemas dan yang sudah bertanda tidak diubah."""
    if not text or not code:
        return text
    return re.sub(r"(?<![\w.@-])((?:https?://(?:www\.)?)?shukriee\.com)(?![/\w.\-?@])", rf"\1/{code}", text, flags=re.I)
