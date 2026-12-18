"""Cuba semula automatik bila sambungan rangkaian putus SEBELUM data dihantar (Connection reset masa jabat tangan SSL / gagal sambung).
Selamat: tiada data sampai ke pelayan, jadi tiada hantaran berganda. Terpakai pada semua panggilan requests (Telegram, WhatsApp, FB, dll)."""
import time
import traceback

import requests
from requests import adapters

_orig = adapters.HTTPAdapter.send
_SAFE = ("do_handshake", "NewConnectionError", "ConnectTimeout", "Failed to establish a new connection")


def _send(self, request, **kw):
    for i in range(4):
        try:
            return _orig(self, request, **kw)
        except (requests.exceptions.ConnectionError, requests.exceptions.ConnectTimeout) as e:
            tb = "".join(traceback.format_exception(type(e), e, e.__traceback__)) + repr(e)
            if i == 3 or not any(s in tb for s in _SAFE):
                raise
            time.sleep(2 * (i + 1))


adapters.HTTPAdapter.send = _send
