"""Ujian jam siar video ulangan malam (slot rc8). Satu sumber jadual untuk relay.py dan laporan.py.
Mula 23 Dis 2026, 28 hari; jam berpusing setiap hari. Selepas tamat, kembali ke 19:39 sehingga Shukri luluskan jam baru."""
from datetime import date, timedelta

START = date(2026, 12, 23)
DAYS = 28
BASE = (19, 39)
SLOTS = [(10, 39), (15, 39), (17, 39), (19, 39), (21, 39)]


def active(d):
    return START <= d < START + timedelta(days=DAYS)


def slot_for(d):
    return SLOTS[(d - START).days % len(SLOTS)] if active(d) else BASE


def hhmm(s):
    return f"{s[0]:02d}:{s[1]:02d}"


def pretty(s):
    h, m = s
    return f"{(h % 12) or 12}:{m:02d} {'pagi' if h < 12 else ('petang' if h < 19 else 'malam')}"
